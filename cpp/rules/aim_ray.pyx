# cython: language_level=3, binding=True
"""One visual shot, one ray. All fitted distances are in Source units.
The query path integrates this same conditional distribution without drawing
from the match, shot or tracking RNGs. See docs/aim-research.md.
"""
from libc.math cimport sin, cos, atan2, hypot, log, log1p, exp, tan, tanh, sqrt, round as round_near
import json
import random
import cover
import tracking_state
from cs2_map import SCALE
from game import TICK_MS
import target_clock
from loadout import weapon_side

include "aim_fit.pxi"

cdef dict gunids = {name:i for i,name in enumerate(fit_data["guns"])}
cdef list profiles = fit_data["profiles"]
cdef list awp = fit_data["awp"]
cdef list centers = fit_data["centers"]
cdef double factor=SCALE
cdef double RAD=0.017453292519943295
cdef struct Capsule:
    double x,y,z,u,v,w,length,rr
    int part
cdef struct Pose:
    Capsule regions[19]
    double broad
cdef Pose bank[10]
cdef int N=19

cdef void make(Pose *pose,object caps):
    cdef int j
    cdef Capsule *s
    cdef double k,b=0.
    for j in range(N):
        s=&pose.regions[j]
        s.x=caps[j][0]
        s.y=caps[j][1]
        s.z=caps[j][2]
        s.u=caps[j][3]-s.x
        s.v=caps[j][4]-s.y
        s.w=caps[j][5]-s.z
        k=sqrt(s.u*s.u+s.v*s.v+s.w*s.w)
        if k<1e-8:
            raise ValueError("degenerate segment")
        s.length=k
        s.u/=k
        s.v/=k
        s.w/=k
        s.rr=caps[j][6]*caps[j][6]
        s.part=<int>caps[j][7]
        b=max(b,sqrt(s.x*s.x+s.y*s.y)+caps[j][6],sqrt(caps[j][3]*caps[j][3]+caps[j][4]*caps[j][4])+caps[j][6])
    pose.broad=b*b+1.e-8

def _init_poses():
    for i, caps in enumerate(fit_data["poses"]):
        if i>=10 or len(caps)!=N or any(len(row)!=8 for row in caps):
            raise ValueError("invalid capsule bank")
        make(&bank[i],caps)
_init_poses()

cdef inline double cap_entry(Capsule *s,double x,double y,double z,
                              double dx,double dy,double dz,double best) noexcept nogil:
    cdef double a=x-s.x,b=y-s.y,c=z-s.z
    cdef double along=a*s.u+b*s.v+c*s.w
    cdef double d=dx*s.u+dy*s.v+dz*s.w
    cdef double proj=a*dx+b*dy+c*dz
    cdef double cc=a*a+b*b+c*c-s.rr
    cdef double side=1.-d*d,m=proj-d*along,h=cc-along*along
    cdef double det,t,u
    if cc<=0. or (0.<along<s.length and h<=0.):return 0.
    if side>1.e-14:
        det=m*m-side*h
        if det>0.:
            t=(-m-sqrt(det))/side
            if 0.<=t<best:
                u=along+t*d
                if 0.<=u<=s.length:return t
    # End spheres, including parallel and inside-start rays
    det=proj*proj-cc
    if proj<0. and det>0.:
        t=-proj-sqrt(det)
        if t<best:best=t
    cc+=s.length*(s.length-2.*along)
    if cc<=0.:return 0.
    proj-=s.length*d
    det=proj*proj-cc
    if proj<0. and det>0.:
        t=-proj-sqrt(det)
        if t<best:best=t
    return best

cdef struct Stack:
    double outer,core,preferred
    int limb,center,group

cdef inline void trace(Pose *p,double x,double y,double z,double dx,double dy,double dz,Stack *h) noexcept nogil:
    cdef int j,part
    cdef double t,head=1.e30,belly=1.e30
    h.outer=h.core=1.e30
    h.limb=h.center=0
    # Model order verified when reading the client data. Head, neck and trunk first.
    for j in range(7):
        t=cap_entry(&p.regions[j],x,y,z,dx,dy,dz,1.e30)
        if t>=1.e30:continue
        part=p.regions[j].part
        if t<h.core:
            h.core=t
            h.center=part
        if part==1:head=t
        if part==3 and t<belly:belly=t
    h.outer=h.core
    h.limb=h.center
    for j in range(7,N):
        t=cap_entry(&p.regions[j],x,y,z,dx,dy,dz,h.outer)
        if t<h.outer:
            h.outer=t
            h.limb=p.regions[j].part
    h.group=h.center
    h.preferred=h.core
    if not h.center:
        h.group=h.limb
        h.preferred=h.outer
    elif h.center==8 and head<1.e30:
        h.group=1
        h.preferred=head
    elif h.center==2 and belly<1.e30:
        h.group=3
        h.preferred=belly

mapping={'pistol':0,'smg':2,'rifle':4,'awp':6,'deagle':7}

cdef int index_for(body) except -1:
    cdef int v=mapping.get(body['gun'],8)
    if v<6:return v+weapon_side(body)
    if v>=8:return 8+body['side']
    return v

cdef double W[2][4][33]
cdef double SC=SCALE
cdef double TWOPI=6.283185307179586
for g in range(2):
    for i in range(4):
        for j in range(33):
            W[g][i][j]=fit_data['track']['weights'][g][i][j]

cdef tuple anchor(body,double dx,double dy,double dz,bint scoped):
    cdef double d=max(1.,hypot(dx,dy))
    cdef int k=mapping.get(body['gun'],8)
    if k<6:k+=weapon_side(body)
    elif k==8:k+=body['side']
    cdef double x,y,z,c,s,lateral,along
    x,y,z=centers[k][int(scoped)]
    cdef double th=-body['yaw']*(TWOPI/360.)-atan2(-dy,dx)
    c=cos(th)
    s=sin(th)
    along=x*c-y*s
    lateral=x*s+y*c
    cdef double q=d/max(1.,d+along)
    return lateral*q,(z+dz)*q-dz

cdef double clip(double x, double lo, double hi) noexcept:
    return max(lo,min(x,hi))
cdef tuple features_for_points(object pts,object feet,double dx,double dy):
    cdef int head=0,abd=0,side=0
    cdef double z
    for p in pts:
        z=(p[2]-feet[2])*SC
        if z>55:head=1
        elif z>35:side+=1 if (p[0]-feet[0])*dy>(p[1]-feet[1])*dx else -1
        else:abd=1
    return (1 if head and len(pts)==1 else 0 if head else 2),side,abd

cdef tuple moments(double d,double ss,double age,double gap,double motion,int phase,int cl,int orient,int abd,int gid,double tx,double xprev,double hprev,double prev_m,bint linked):
    cdef double x[33]
    cdef double a[4]
    cdef int i,j
    x[0]=1.
    x[1]=log(clip(d,80.,3000.)/748.)
    x[2]=min(ss,250.)/200.
    x[3]=clip(age,0.,1000.)*.001
    x[4]=log1p(clip(gap,0.,54.))
    x[5]=x[4]*x[3]
    x[6]=min(40.,abs(motion))/20.
    x[7]=clip(motion,-40.,40.)/20.
    x[8]=phase==0
    x[9]=phase==1
    x[10]=phase==3
    x[11]=4<=gid<7
    x[12]=gid==6
    x[13]=x[11]*x[8]
    x[14]=x[11]*x[9]
    x[15]=x[11]*x[10]
    x[16]=x[4]*x[8]
    x[17]=x[7]*x[8]
    x[18]=tx/6.
    x[19]=cl==1
    x[20]=cl==2
    x[21]=orient
    x[22]=abs(orient)
    x[23]=x[20]*orient
    x[24]=abd
    x[25]=x[19]*x[8]
    x[26]=x[19]*x[11]
    x[27]=x[20]*x[11]
    x[28]=x[19]*x[10]
    x[29]=linked
    x[30]=clip(xprev,-36.,36.)/20. if linked else 0.
    x[31]=clip(hprev,-32.,32.)/20. if linked else 0.
    x[32]=clip(prev_m,-40.,40.)/20. if linked else 0.
    for i in range(4):
        a[i]=0.
        for j in range(33):
            a[i]+=x[j]*W[1 if gid==7 else 0][i][j]
    return a[0],exp(a[1]),a[2],exp(a[3])

# Signed correction in the current reference plane, before the cone is sampled.
corr=fit_data['correction']
cdef double C[2][4][23]
cdef double rad=corr['radius'], half=corr['half'], torso=corr['chest'],low=corr['low'],high=corr['high']
for stateid in range(2):
    for ri in range(4):
        for rj in range(23):
            C[stateid][ri][rj]=corr['weights'][stateid][ri][rj]

# Retain paired direction noise and use the same visible shoulder test for both rifles.
tuned=fit_data['gains']
cdef double retention=tuned['retention'], pull=tuned['blend']
cdef double side_x=abs(cover.SAMPLES[1][0])*0.5
cdef double side_z=(cover.SAMPLES[1][1]+cover.SAMPLES[0][1])*0.5
cdef tuple correction(double d,double ss,double age,double motion,int phase,int cl,int orient,int abd,
                       double tx,double tz,double px,double pz,double pm,double dt,double height_factor=1):
    cdef double ox=0,oz=0,x,y,z,cx
    cdef double X[23]
    cdef double p[4]
    cdef int i,j,held
    if cl==2:
        ox=12.*orient-tx
        oz=(45. if orient!=0 or not abd else 27.)*height_factor-tz
    x=px-ox
    y=pz-oz
    if cl==2:
        held=x*x+y*y<=torso*torso
    else:
        z=max(0.,abs(y)-half)
        held=x*x+z*z<=rad*rad
        if not held and cl==0:
            cx=x+tx-12.*orient
            z=max(0.,max(low-y,y-high))
            held=cx*cx+z*z<=torso*torso
    X[0]=1.
    X[1]=clip(x,-36.,36.)/20.
    X[2]=clip(y,-32.,32.)/20.
    X[3]=abs(X[1])
    X[4]=abs(X[2])
    X[5]=clip(motion,-40.,40.)/20.
    X[6]=clip(pm,-40.,40.)/20.
    X[7]=abs(X[5])
    X[8]=abs(X[5]-X[6])
    X[9]=log(clip(d,80.,3000.)/748.)
    X[10]=min(ss,250.)/200.
    X[11]=clip(age,0.,1000.)*.001
    X[12]=phase==1
    X[13]=phase==3
    X[14]=cl==1
    X[15]=cl==2
    X[16]=orient
    X[17]=abs(orient)
    X[18]=tx/6.
    X[19]=abd
    X[20]=X[1]*(dt/100.-1.)
    X[21]=X[2]*(dt/100.-1.)
    X[22]=X[5]*(phase==1)
    for i in range(4):
        p[i]=0.
        for j in range(23):
            p[i]+=X[j]*C[held][i][j]
    return held,ox+p[0],exp(p[1]),oz+p[2],exp(p[3])


# The SMG fit predicts absolute offsets from the feet, not from a head anchor.
cdef double SW[4][27]
for i in range(4):
    for j in range(27):
        SW[i][j]=fit_data["smg"][i][j]

cdef tuple smg_moments(double d,double ss,double age,double gap,double motion,int phase,int cl,int orient,int gid,double xprev,double hprev,double prev_m,bint linked):
    cdef double x[27]
    cdef double a[4]
    cdef int i,j
    x[0]=1.
    x[1]=log(clip(d,80.,3000.)/748.)
    x[2]=min(ss,250.)/200.
    x[3]=clip(age,0.,1000.)*.001
    x[4]=log1p(min(54.,gap))
    x[5]=x[4]*x[3]
    x[6]=min(40.,abs(motion))/20.
    x[7]=clip(motion,-40.,40.)/20.
    x[8]=phase==0
    x[9]=phase==1
    x[10]=cl==1
    x[11]=cl==2
    x[12]=orient
    x[13]=abs(orient)
    x[14]=2<=gid<4
    x[15]=4<=gid<6
    x[16]=gid==6
    x[17]=linked
    x[18]=clip(xprev,-36.,36.)/20.
    x[19]=clip(hprev-56.,-32.,32.)/20. if linked else 0.
    x[20]=clip(prev_m,-40.,40.)/20.
    x[21]=x[8]*x[3]
    x[22]=x[8]*x[4]
    x[23]=x[8]*x[7]
    x[24]=x[10]*x[8]
    x[25]=x[10]*x[19]
    x[26]=phase==3
    for i in range(4):
        a[i]=0.
        for j in range(27):
            a[i]+=x[j]*SW[i][j]
    return a[0],exp(a[1]),a[2],exp(a[3])


cdef double elevation[2][4]
for g in range(2):
    for i in range(2):
        elevation[g][i] = fit_data["follow"][fit_data["guns"][g]]["height"][i]
        elevation[g][i+2] = fit_data["follow"][fit_data["guns"][g]]["slope"][i]
    if not (0 < elevation[g][0] < elevation[g][1] and 0 < elevation[g][2] < elevation[g][3]):
        raise ValueError("Invalid rifle elevation quantiles")

cdef struct Aim:
    double x, z, mx, mz, sx, sz, yaw, dz, d, motion, r1, r2
    double soft, width
    int gun, now

cdef inline double height(Aim *a, double z) noexcept:
    # Ease only the upper tail on the target plane, prior to weapon scatter.
    if a.width > 0. and z > a.soft:
        return a.soft + a.width*tanh((z-a.soft)/a.width)
    return z

# First / later for rifles, SMGs, pistols and Deagle, then AWP and
# the two linked rifle states (correcting / holding).
DEF GROUPS = 11
cdef struct Gaussian:
    double mx, mz, lxx, lzx, lzz
cdef Gaussian noise[GROUPS]

cdef void init_noise() except *:
    cdef int i
    cdef double xx, xz, zz
    if len(fit_data["gaussian"]) != GROUPS:
        raise ValueError("Missing aim distributions")
    for i, row in enumerate(fit_data["gaussian"]):
        xx, xz, zz = row["cov"]
        if not (xx > 0. and xx*zz > xz*xz):
            raise ValueError("Invalid aim covariance")
        noise[i].mx, noise[i].mz = row["mean"]
        noise[i].lxx = sqrt(xx)
        noise[i].lzx = xz/noise[i].lxx
        noise[i].lzz = sqrt(zz-noise[i].lzx*noise[i].lzx)
init_noise()

cdef inline void gaussian(int group, double u, double v, double *x, double *z) noexcept:
    # Box-Muller on [0,1), then the fitted Cholesky factor. Keep both axes
    # on the same draw, including the signed cross term.
    cdef double radius = sqrt(-2.*log1p(-u))
    cdef double theta = TWOPI*v
    cdef double a = radius*cos(theta), b = radius*sin(theta)
    x[0] = noise[group].mx + noise[group].lxx*a
    z[0] = noise[group].mz + noise[group].lzx*a + noise[group].lzz*b

cdef int prepare(game, u, v, origin, feet, Aim *a, bint preview=False) except -1:
    """Conditional mean and scale, projected anchor and two weapon cone radii."""
    cdef int uid=u["id"], vid=v["id"], gid=gunids[game.model_name(u)]
    cdef int now=max(game.turn*TICK_MS,game.shot_clock)
    cdef double age=0, gap=0, px=0, ph=0, pm=0
    cdef double dx=feet[0]-origin[0], dy=feet[1]-origin[1]
    cdef double d=max(1.,hypot(dx,dy)*SC), ss=u['speed_ups']
    cdef double motion=tracking_state.displacement(game.view_samples,now,uid,vid,d) or 0.
    cdef double xx=0., zz=0., mx,sx,mh,sh
    cdef int cl,orient,abd,phase,held=0,idx,group
    cdef bint linked
    state=game.aim_clock.focus.get(uid)
    if state and state.other==vid and (not preview or now-state.last<=25):
        age=now-state.start
        gap=state.gap
    elif preview:
        # No lock yet. Read the same contiguous visible history as Clock.request,
        # without acquiring a target, adding a future delay or mutating focus.
        gap=abs((game.point_heading(u,feet)-u["yaw"]+180.)%360.-180.)
        start=max(u["blind_until"]*TICK_MS,now-game.aim_clock.config["horizon"])
        for frame in reversed(game.view_samples):
            if frame[0]>=now:
                continue
            if frame[0]<start or (state and frame[0]<=state.last):
                break
            old=target_clock.sight(frame,uid,vid)
            if old is None:
                break
            age=now-old[0]
            gap=old[1]
    number,depth=game.shot_state(u,v)
    phase=0 if number==1 else 1 if number==2 else 2 if number<=5 else 3
    prev=game._aim_last.get(uid)
    linked=bool(gid!=7 and prev and prev[0]==vid and prev[1]==gid and 0<now-prev[2]<=250 and depth>1)
    a.soft=a.width=0.
    if linked and gid<2:
        a.soft=min(elevation[gid][0],d*elevation[gid][2])
        a.width=min(elevation[gid][1],d*elevation[gid][3])-a.soft
    if linked:
        px,ph,pm=prev[3:]
    a.dz=(feet[2]-origin[2])*SC
    cl,orient,abd=features_for_points(game.player_points(u,v),feet,dx,dy)
    if gid!=2 and gid!=3:
        xx,zz=anchor(v,dx*SC,dy*SC,a.dz,gid==7)
    if linked and gid<2 and phase>0 and now-prev[2]<=125:
        held,mx,sx,mh,sh=correction(d,ss,age,motion,phase,cl,orient,abd,xx,zz,px,ph,pm,now-prev[2])
        group=9+held
    else:
        if gid==2 or gid==3:
            mx,sx,mh,sh=smg_moments(d,ss,age,gap,motion,phase,cl,orient,gid,px,ph,pm,linked)
        else:
            mx,sx,mh,sh=moments(d,ss,age,gap,motion,phase,cl,orient,abd,gid,xx,px,ph,pm,linked)
        group=8 if gid==7 else gid//2*2+int(phase>0)
    if held:
        sx*=retention
        sh*=retention
    if gid<2 and cl==2 and orient!=0:
        mx+=pull*(orient*side_x-xx-mx)
        mh+=pull*(side_z-zz-mh)
        sx*=1.-pull
        sh*=1.-pull
    idx=0 if ss<5 else 1 if ss<80 else 2 if ss<160 else 3
    cone=awp[idx] if gid==7 else profiles[gid][min(15,<int>round_near(game.recovery_state(u)[0]))][idx]
    a.r1=cone[0]
    a.r2=cone[1]
    a.x=xx
    a.z=zz
    a.mx=mx
    a.mz=mh
    a.sx=sx
    a.sz=sh
    a.yaw=atan2(-dy,dx)
    a.d=d
    a.motion=motion
    a.gun=gid
    a.now=now
    return group

cdef inline tuple endpoint(Aim *a, origin, double x,double z,double yaw_error,double pitch_error):
    x+=a.x
    z+=a.z
    cdef double yaw=a.yaw+atan2(x,a.d)+yaw_error
    cdef double pitch=atan2(a.dz+z,hypot(a.d,x))+pitch_error
    return (origin[0]+a.d/SC*cos(yaw), origin[1]-a.d/SC*sin(yaw),
            origin[2]+a.d/SC*tan(clip(pitch,-1.5707,1.5707)))

cdef tuple sample_shot(game,u,v,bint native):
    """Both paths draw the same pair and advance the same per-shooter stream."""
    cdef Aim a
    cdef double ex,ez,x,z,raw,t,r,yaw=0.,pitch=0.,u0,u1
    uid=u["id"]
    rng=game._aim_stream.get(uid)
    if rng is None:
        rng=game._aim_stream[uid]=random.Random(f"aim-ray:{game.tracker.seed}:{uid}")
    origin=cover.eye(game.coordinate(u))
    cdef int group=prepare(game,u,v,origin,game.coordinate(v),&a)
    u0=rng.random()
    u1=rng.random()
    gaussian(group,u0,u1,&ex,&ez)
    x=a.mx+a.sx*ex
    raw=a.mz+a.sz*ez
    z=height(&a,raw)
    game._aim_last[uid]=(v["id"],a.gun,a.now,x,z,a.motion)
    for radius in (a.r1,a.r2):
        t=rng.random()*TWOPI
        r=radius*rng.random()
        yaw+=cos(t)*r
        pitch+=sin(t)*r
    if native:
        # The dedicated server applies its own punch and spread. Preserve the
        # four disk draws above so the next tracking pair is the same.
        return endpoint(&a, origin, x, z, 0., 0.), raw
    return endpoint(&a, origin, x, z, yaw, pitch)

def fire(game,u,v):
    """Commit the pre-spread residual only once. Recoil is compensated."""
    return sample_shot(game,u,v,False)

def native_aim(game,u,v):
    """Return the pre-spread endpoint and original elevation for native replay."""
    return sample_shot(game,u,v,True)

cdef struct Target:
    Pose *pose
    double x,y,z,c,s

cdef inline void locate(Target *target, body, feet, origin) except *:
    cdef double a=body['yaw']*RAD
    target.c=cos(a)
    target.s=sin(a)
    target.pose=&bank[index_for(body)]
    target.x=(<double>origin[0]-<double>feet[0])*factor
    target.y=(<double>origin[1]-<double>feet[1])*factor
    target.z=(<double>origin[2]-<double>feet[2])*factor

cdef inline int intersect(Target *p, start, double dx,double dy,double dz,double *entry) except -1:
    # Radar reflects y. Choose the preferred, then closest unblocked region.
    cdef double ox=start[0],oy=start[1],oz=start[2]
    cdef double x=p.x,y=p.y,c=p.c,s=p.s,k=x*dy-y*dx,t
    cdef Stack h
    cdef int j,group
    if k*k>(dx*dx+dy*dy)*p.pose.broad:
        return 0
    trace(p.pose,x*c+y*s,x*s-y*c,p.z,dx*c+dy*s,dx*s-dy*c,dz,&h)
    if not h.limb:
        return 0
    entry[0]=h.outer/factor
    for j in range(3):
        if j==0:
            t=h.preferred
            group=h.group
        elif j==1:
            # A limb-only ray has no core entry. Never trace the infinity sentinel.
            if not h.center or h.core==h.preferred:
                continue
            t=h.core
            group=h.center
        else:
            if h.outer==h.preferred or h.outer==h.core:
                continue
            t=h.outer
            group=h.limb
        t=t/factor+1e-6
        if cover.clear(start,(ox+dx*t,oy+dy*t,oz+dz*t)):
            return group
    return 0

def path(game,shooter,end):
    """All reachable bodies in entry order. Penetration limits apply in league."""
    start=cover.eye(game.coordinate(shooter))
    cdef double dx=end[0]-start[0],dy=end[1]-start[1],dz=end[2]-start[2],t=0.
    cdef double d=sqrt(dx*dx+dy*dy+dz*dz)
    cdef Target target
    cdef int group
    if d==0:
        return []
    dx/=d
    dy/=d
    dz/=d
    entries=[]
    for body in game.units:
        if not body['hp'] or body is shooter:
            continue
        locate(&target,body,game.coordinate(body),start)
        group=intersect(&target,start,dx,dy,dz,&t)
        if group:
            entries.append((t,body['id'],group))
    return [(game.units[k],part) for _,k,part in sorted(entries)]

# Deterministic Hammersley integration, independent of match randomness.
# AWP hold and acquisition can differ by only a couple of percentage points.
# Use sub-percentage resolution for that distribution only.
DEF COUNT = 64
DEF AWP_COUNT = 256
cdef int node_count[GROUPS]
cdef double nodes[GROUPS][AWP_COUNT][2]
cdef double disk[AWP_COUNT][4]

def _radical(int i, int base):
    value=0.
    weight=1.
    while i:
        weight/=base
        value+=(i%base)*weight
        i//=base
    return value

cdef void _init_integration() except *:
    cdef int j, group
    for group in range(GROUPS):
        node_count[group]=AWP_COUNT if group==8 else COUNT
        for j in range(node_count[group]):
            gaussian(group,(j+.5)/node_count[group],_radical(j,2),&nodes[group][j][0],&nodes[group][j][1])
    for j in range(AWP_COUNT):
        for i,(angle,radial) in enumerate([(3,5),(7,11)]):
            t=TWOPI*_radical(j+1,angle)
            r=_radical(j+1,radial)
            disk[j][i*2]=cos(t)*r
            disk[j][i*2+1]=sin(t)*r
_init_integration()

def estimate(game,u,v):
    """Current target only. seats checks central-line penetration separately."""
    cdef Aim a
    cdef Target body
    cdef int j, hits=0
    cdef double ex,ez,dx,dy,dz,t=0.,length
    origin=cover.eye(game.coordinate(u))
    feet=game.coordinate(v)
    cdef int group=prepare(game,u,v,origin,feet,&a,True)
    cdef int count=node_count[group]
    locate(&body,v,feet,origin)
    for j in range(count):
        ex=nodes[group][j][0]
        ez=nodes[group][j][1]
        end=endpoint(&a,origin,a.mx+a.sx*ex,height(&a,a.mz+a.sz*ez),
                     a.r1*disk[j][0]+a.r2*disk[j][2],a.r1*disk[j][1]+a.r2*disk[j][3])
        dx=end[0]-origin[0]
        dy=end[1]-origin[1]
        dz=end[2]-origin[2]
        length=sqrt(dx*dx+dy*dy+dz*dz)
        if length and intersect(&body,origin,dx/length,dy/length,dz/length,&t):
            hits+=1
    return hits/<double>count
