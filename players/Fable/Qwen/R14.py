import math, json

SITE_A, SITE_B = 1406, 4547
NODE_XY={"6531": [226.0, 663.0], "6597": [226.36, 627.05], "6593": [217.27, 636.14], "6613": [217.27, 608.86], "6615": [199.09, 636.14], "3574": [200.17, 606.53], "908": [616.25, 453.3], "1033": [603.24, 411.7], "1162": [602.47, 370.97], "1406": [999.09, 650.57], "1509": [1043.86, 732.33], "1554": [722.56, 259.23], "1609": [1033.81, 579.77], "1646": [1050.04, 592.81], "1670": [731.51, 183.81], "1725": [1107.05, 682.73], "1843": [650.28, 171.87999999999997], "1895": [668.18, 157.73], "2165": [684.46, 88.52], "2210": [818.52, 114.43], "2438": [679.43, 21.35999999999998], "3229": [584.05, 504.02], "3253": [587.44, 475.09], "3473": [879.67, 616.38], "3566": [613.47, 378.47], "3643": [960.4, 719.42], "3667": [631.97, 321.83], "3733": [646.33, 315.76], "3771": [666.09273, 318.67727], "3841": [700.91, 308.07], "3872": [1017.5, 768.69], "4029": [728.55, 237.35], "4334": [1131.82, 785.58], "4515": [702.17, 125.94], "4547": [680.73909, 119.87], "4947": [677.3, 32.450000000000045], "4962": [671.25, 13.86], "5550": [590.0, 572.5], "6370": [890.0, 690.68], "6420": [590.0, 408.86], "6425": [599.09, 417.95], "6546": [880.91, 563.41], "6666": [635.45, 345.23], "6751": [653.64, 336.14], "6796": [990.0, 672.5], "6816": [653.64, 308.86], "6817": [662.73, 308.86], "6906": [671.82, 281.59], "6909": [690.0, 290.68], "6961": [708.18, 272.5], "6964": [717.27, 272.5], "6965": [717.27, 263.41], "6970": [726.36, 254.32], "7090": [971.82, 436.14], "7172": [726.36, 236.14], "7175": [735.45, 217.95], "7187": [753.64, 181.59], "7191": [726.36, 217.95], "7193": [726.36, 199.77], "7207": [744.55, 163.41], "7390": [1080.91, 527.05], "7481": [1126.36, 763.41], "7610": [662.73, 154.32], "7690": [690.0, 127.05], "7697": [717.27, 117.95], "7838": [780.91, 117.95], "7885": [771.82, 108.86], "7956": [662.73, 72.5], "8121": [662.73, 17.95], "8202": [635.45, 27.05], "8311": [953.64, 108.86], "8595": [790.0, 617.95]}

def _dist(a,b):
    return math.hypot(a[0]-b[0],a[1]-b[1])

def _yaw(a,b):
    return int(math.degrees(math.atan2(b[1]-a[1],b[0]-a[0])))%360

class Brain:
    def __init__(self, obs, memory):
        self.o=obs; self.m=memory
        self.me=obs['me']; self.turn=obs['turn']; self.id=self.me['id']
        self.slot=self.id%5; self.side=self.me['side']
        self.cap=obs.get('captain_id')
        if 'board' in obs:
            memory['board']=obs['board']
        self.board=memory.get('board',obs.get('board',{}))
        memory.setdefault('lu',{})
        self.lu=memory['lu']
        if 'alive_e' not in memory:
            base=5 if self.side==0 else 0
            memory['alive_e']=list(range(base,base+5))
        for ev in obs.get('killfeed',[]):
            v=ev.get('victim')
            if v in memory['alive_e']: memory['alive_e'].remove(v)
        self.alive_e=memory['alive_e']
        self.enemies=[c for c in obs.get('contacts',[]) if c['side']!=self.side and c.get('exposure',0)>0]
        self.enemies.sort(key=lambda c:-c.get('hit_pct',0))
        memory.setdefault('seen',{})
        for c in self.enemies:
            memory['seen'][str(c['id'])]={'node':c['node'],'pos':c['pos'],'turn':self.turn}
        self.seen=memory['seen']
        self.blind=self.turn < self.me.get('blind_until',0)
        self.ready=self.turn>=self.me.get('ready',0)
        self.canthrow=(not self.me.get('throwing') and self.turn>=self.me.get('next_throw_turn',0)
                       and not self.blind and self.me['hp']>0)
        for nm in self.me.get('lineups',[]):
            if nm not in self.lu:
                v=self.board.get('utility',{}).get('lineups',{}).get(nm)
                if v: self.lu[nm]={'kind':v['kind'],'target':v['target']}
        self.t=(self.turn-10)*0.2
        self.tm={t['id']:t for t in obs.get('teammates',[])}
        self.pos=self.me['pos']
        for msg in obs.get('radio',[]):
            snd=msg.get('sender')
            txt=msg.get('text','')
            if snd is not None and snd//5==self.id//5:
                self.parse(txt)
        memory.setdefault('stage',0)
        memory.setdefault('said',0)
        # self-check 2024: T attack plan. Captain broadcasts ATTACK A/B at buy turn0.
        # No broadcast = default B (frozen Tv1.19 path). Personal pro-memory fallback:
        # 4 straight T losses with no captain call -> switch to A on my own.
        self.tplan='B'
        match=obs.get('match') or {}
        rnd=match.get('round') or 0
        mm0=memory.get('match_memory') or {}
        # captain silent THIS round: G017 replay shows buy-phase say (turn0/6) is
        # DROPPED by referee (0 early ATTACK/PLAN in all rounds despite captain v28).
        # First reliable broadcast lands on live turns. Wait until turn110 (~20s live)
        # before treating the round as no-broadcast; losses fallback only applies then.
        self.cap_silent=(mm0.get('cap_call',-1)!=rnd and self.turn>=110
                         and 'attack' not in memory)
        if match.get('mode')=='pro' and self.side==0:
            mm=memory.setdefault('match_memory',{})
            prev=match.get('previous')
            if prev and prev.get('round') and mm.get('last_round')!=prev['round']:
                mm['last_round']=prev['round']
                if prev.get('winner')==match.get('team'):
                    mm['losses']=0
                else:
                    mm['losses']=mm.get('losses',0)+1
            if mm.get('losses',0)>=4 and self.cap_silent:
                self.tplan='A'
            if memory.get('attack') in ('A','B'):
                self.tplan=memory['attack']

    def parse(self,text):
        m=self.m
        if text=='POP0':
            m['pop0']=self.turn
        elif text=='POP1' or text=='GO1':
            m.setdefault('pop1',self.turn)
        elif text.startswith('SMK '):
            try: m.setdefault('smks',{})[text[4:].strip()]=self.turn
            except Exception: pass
        elif text.startswith('ROTATE '):
            s=text[7:].strip()
            if s in ('A','B'): m['rot']=s; m['rot_turn']=self.turn
        elif text=='RT GO':
            m['rtgo']=self.turn
        elif text.startswith('ATTACK ') or text.startswith('PLAN '):
            s=text.strip()[-1]
            if s in ('A','B'):
                m['attack']=s
                mm=self.m.setdefault('match_memory',{})
                mm['cap_call']=(self.o.get('match') or {}).get('round') or 0
        elif text.startswith('DEFEND '):
            s=text.strip()[-1]
            if s in ('A','B'): m['defend']=s
        elif text.startswith('ROT '):
            s=text[4:].strip()
            if s in ('A','B'): m['rot']=s; m['rot_turn']=self.turn
        elif text.startswith('EN '):
            try:
                eid,node,turn=json.loads(text[3:])
                m.setdefault('intel',{})[str(eid)]={'node':node,'turn':turn}
            except Exception: pass
        elif text.startswith('DOWN '):
            try:
                node=int(text[5:].split()[0])
                m.setdefault('down_nodes',[]).append((node,self.turn))
            except Exception: pass
            # Tv1.15: also ingest trailing EN [id,node,turn] so teammates can hunt CT7
            i=text.find('EN ')
            if i>=0:
                try:
                    eid,en,et=json.loads(text[i+3:])
                    m.setdefault('intel',{})[str(eid)]={'node':en,'turn':et}
                except Exception: pass
        elif text=='MV':
            m['mv_until']=self.turn+10

    def say(self,text):
        if self.turn>=self.me.get('radio_ready',0):
            self.m['said']=self.turn
            return text
        return None

    def steps(self):
        out=[]
        for f in self.o.get('footsteps',[]):
            if isinstance(f,int): out.append(f)
            elif isinstance(f,dict) and 'id' in f: out.append(f['id'])
        return out

    def step_aim(self,max_age=60):
        best=None
        for f in self.o.get('footsteps',[]):
            if isinstance(f,dict):
                eid=f.get('id')
                if eid is None: continue
                if eid<5 and self.side==0: continue
                if eid>=5 and self.side==1: continue
                # captain#32: live dict has node/pos directly -> freshest source
                if f.get('node'):
                    return f['node']
                if f.get('pos'):
                    bn=None; bd=1e9
                    for k,xy in NODE_XY.items():
                        d=(xy[0]-f['pos'][0])**2+(xy[1]-f['pos'][1])**2
                        if d<bd: bd=d; bn=k
                    if bn is not None: return int(bn)
                v=self.seen.get(str(eid)) or self.m.get('intel',{}).get(str(eid))
                if v and self.turn-v['turn']<=max_age:
                    if best is None or v['turn']>best['turn']: best=v
            elif isinstance(f,int):
                eid=f
                if eid<5 and self.side==0: continue
                if eid>=5 and self.side==1: continue
                v=self.seen.get(str(eid)) or self.m.get('intel',{}).get(str(eid))
                if v and self.turn-v['turn']<=max_age:
                    if best is None or v['turn']>best['turn']: best=v
        return best['node'] if best else None

    def lineup(self,name):
        v=self.board.get('utility',{}).get('lineups',{}).get(name)
        if v and self.me.get(v['kind']) and self.me['node'] in v.get('sources',[]):
            return [v['kind'],v['target']]
        return None

    def hold(self,node):
        self.m['holding']=True
        return {'action':['hold',node]}
    def go(self,node,aim=None,walk=False):
        self.m['holding']=False
        # captain#41: CT9@4947 sees 7192/7193 100%; don't linger there, cross to 7196
        if node in (7192,7193) and self.me.get('node') in (7192,7193):
            v9=self.seen.get('9') or self.m.get('intel',{}).get('9')
            if 9 in self.alive_e and v9 and self.turn-v9['turn']<40 and str(v9['node'])=='4947':
                node=7196
        lp=self.m.get('last_pos'); lt=self.m.get('last_pos_t',0)
        if lp and _dist(self.pos,lp)<3:
            if self.turn-lt>12:
                self.m['last_pos']=self.pos; self.m['last_pos_t']=self.turn
                side='right' if (self.turn//13)%2 else 'left'
                return {'action':['move',side,26]}
        else:
            self.m['last_pos']=self.pos; self.m['last_pos_t']=self.turn
        if self.m.get('yield_until',0)>self.turn:
            return {'action':['wait']}
        if self.m.get('mv_until',0)>self.turn and not self.me.get('has_c4'):
            if self.me.get('move_blocked') or any(_dist(self.pos,t['pos'])<40 for t in self.tm.values()):
                self.m['yield_until']=self.turn+5
                return {'action':['move','left' if self.slot%2 else 'right',22]}
        if self.me.get('move_blocked'):
            n=self.m.get('blk',0)+1; self.m['blk']=n
            if n>=5:
                self.m['blk']=0
                self.m['yield_until']=self.turn+6
                side='right' if self.slot%2 else 'left'
                return {'action':['move',side,20]}
        else:
            self.m['blk']=0
        cmd='walk' if walk else 'strafe'
        if aim is None: return {'action':['move',node]}
        return {'action':[cmd,node,aim]}

    def combat(self, default_aim=None):
        me=self.me
        using = me.get('progress',0)>0
        hurt = me.get('damage_taken',{}).get('bullet',0)>0
        if me.get('in_fire'):
            z=[z for z in me.get('zones',[]) if z['kind']=='fire']
            if z and me.get('last_safe') and me['last_safe']!=me['node']:
                self.m['flee']=me['last_safe']
                return {'action':['move', me['last_safe']]}
            if z:
                return {'action':['move','right',24]}
        self.m.pop('flee',None)
        me['last_safe']=me['node']
        if self.blind:
            if self.m.get('flee'):
                return {'action':['move',self.m['flee']]}
            return {'action':['hold',default_aim or me['node']]}
        gun=me['gun']
        ammo=me.get('ammo',{}).get(gun,0)
        if self.enemies and self.ready and not me.get('knife'):
            e=self.enemies[0]
            if ammo==0:
                if me.get('reserve',{}).get(gun,0)>0: return {'action':['reload']}
                if me.get('secondary') and me.get('ammo',{}).get(me['secondary'],0)>0:
                    return {'action':['switch']}
            hp=e.get('hit_pct',0)
            if using and hp<20 and not hurt:
                return None
            bb=e.get('blocked_by')
            if bb is not None and bb//5==self.id//5:
                return {'action':['hold',e['node']]}
            if hp>=4 or e.get('exposure',0)>=25 or self.m.get('holding'):
                return {'action':['shoot',e['id']]}
            return {'action':['hold',e['node']]}
        if ammo==0 and me.get('reserve',{}).get(gun,0)>0 and self.ready:
            return {'action':['reload']}
        for c in self.o.get('contacts',[]):
            if c.get('source')=='defuse_sound' and self.ready and ammo>0 and 'id' in c:
                return {'action':['shoot',c['id']]}
        return None

B_SITE_NODES={4547,7690,7691,7610,4962,8297,8121,2438,1670,7956,7193,7172,2210,7710,4314,2165,7645}

class TPlan:
    def __init__(self,br):
        self.b=br
    def hunt7(self):
        b=self.b; me=b.me
        v7=b.seen.get('7') or b.m.get('intel',{}).get('7')
        if not (7 in b.alive_e and v7 and b.turn-v7['turn']<45): return None
        xy=NODE_XY.get(str(v7['node']))
        if not xy: return None
        # CT7 camped south of site (1843/2210 area): flank via 7610 (662,154), direct sight
        if xy[0]<720 and xy[1]<210:
            if me['node']!=7610: return b.go(7610,v7['node'])
            return b.hold(v7['node'])
        return None
    def threat_aim(self):
        b=self.b
        v7=b.seen.get('7') or b.m.get('intel',{}).get('7')
        if 7 in b.alive_e and v7 and b.turn-v7['turn']<40: return v7['node']
        if 5 in b.alive_e: return 7956  # captain#41: CT5 camps 7956 in 30/36 rounds
        if 6 not in b.alive_e: return 1936
        return 1670
    def run(self):
        b=self.b; m=b.m; me=b.me
        # G127R8: carrier 0 idled at 3752 for 400 turns waiting for SMK/POP signals.
        # Carrier duty overrides everything: get to site and plant, no signal waits.
        if me['has_c4'] and b.o.get('site') is None:
            if me.get('use_site'): return {'action':['use']}
            # respect captain's car fire window (burns x>655,y<312 until ~turn152)
            fire_wait=(b.turn<152 and b.pos[0]>640 and b.pos[1]<330)
            if b.turn>=150 or m.get('pop0') or m.get('stage',0)>=1:
                if fire_wait:
                    return b.go(3621,3841)
                m['plant_commit']=1
                if me.get('move_blocked'):
                    tx=b.say('MV')
                    if tx: return {'action':['move',SITE_B],'say':tx}
                return b.go(SITE_B,self.threat_aim())
        # dropped c4 pickup
        dc=b.o.get('dropped_c4')
        if dc is None:
            c4=b.o.get('c4') or {}
            if c4.get('state')=='dropped': dc=c4
        if dc is None:
            m.pop('dc_t',None); m.pop('dc_node',None)
        if dc is not None and not me['has_c4'] and b.o.get('site') is None:
            node=dc if isinstance(dc,int) else dc.get('node')
            if node is not None:
                if m.get('dc_node')!=node: m['dc_node']=node; m['dc_t']=b.turn
                m.setdefault('dc_t',b.turn)
                myd=_dist(b.pos,NODE_XY.get(node,b.pos))
                rank=sum(1 for tm in b.tm.values() if _dist(tm['pos'],NODE_XY.get(node,tm['pos']))<myd-15)
                # G123R12: 2/3 ignored drop 240+ turns. After 12 turns EVERYONE goes, no other duty.
                if b.turn-m['dc_t']>=12 or rank==0 or (b.t>60 and rank<=1) or b.t>100:
                    # G153R7/R8: CT7@1843 farmed bomb pickups. Drop inside site + CT7 fresh -> hunt first.
                    nxy=NODE_XY.get(str(node))
                    if nxy and _dist(nxy,NODE_XY['4547'])<40:
                        h=self.hunt7()
                        if h is not None: return h
                    if me['node']==node:
                        # G139R11: camped on drop node 7726 (inside site!) while CT7@1843 19hp tapped me.
                        # Plant needs me.use_site which only obs gives; hold facing live threat instead.
                        v7=b.seen.get('7') or b.m.get('intel',{}).get('7')
                        if 7 in b.alive_e and v7 and b.turn-v7['turn']<50:
                            return b.hold(v7['node'])
                        fa=1936 if (5 not in b.alive_e and 6 not in b.alive_e) else 1843
                        return b.hold(fa)
                    return b.go(node,node)
        if b.o.get('site') is not None:
            return self.postplant()
        if me.get('use_site') and me['has_c4']:
            return {'action':['use']}
        # anti-stall: force execute late
        if b.turn>=260 and not m.get('pop1'):
            m['pop1']=b.turn
        if b.turn>=165 and not m.get('pop0'):
            m['pop0']=b.turn
        # lone carrier: walk if quiet
        if me['has_c4'] and not b.tm and b.o.get('site') is None:
            fresh=any(b.turn-v['turn']<25 for v in b.seen.values())
            if me['node']!=SITE_B:
                return b.go(SITE_B,None,walk=not fresh)
            return {'action':['use']} if me.get('use_site') else b.hold(1670)
        # carrier priority: once execute window open, go plant (G043R4: died at 2001 holding bomb)
        if me['has_c4'] and (m.get('stage',0)>=2 or b.turn>=200 or m.get('pop1')):
            if me.get('use_site'): return {'action':['use']}
            if me['node'] in B_SITE_NODES or m.get('plant_commit'):
                m['plant_commit']=1
                return b.go(SITE_B,1670)
            return b.go(SITE_B,1670)
        stage=m.get('stage',0)
        # stage transitions driven by radio/time
        if stage==0 and (m.get('pop0') or b.turn>=165):
            m['stage']=1; m['rt_k']=0
        if m.get('stage',0)==1 and (m.get('pop1') or b.turn>=200):
            m['stage']=2; m['rt_k']=0
        stage=m.get('stage',0)
        if stage==0:
            out=self.gather()
            if out is not None: return out
            m['stage']=1; m['rt_k']=0
            stage=1
        if stage==1: return self.advance()
        return self.entry()

    def run_a(self):
        # PLAN A minimal execute (self-check): slot4 rear/mid via peek->midwall->bracket->short->A.
        b=self.b; me=b.me; m=b.m
        if b.o.get('site')=='A':
            return self.postplant_a()
        if b.o.get('site')=='B':
            return self.postplant()
        if me['has_c4'] and me.get('use_site'):
            return {'action':['use']}
        # dropped c4: nearest goes (reuse simple rule)
        dc=b.o.get('dropped_c4')
        if dc is None:
            c4=b.o.get('c4') or {}
            if c4.get('state')=='dropped': dc=c4
        if dc is not None and not me['has_c4']:
            node=dc if isinstance(dc,int) else dc.get('node')
            if node is not None:
                if m.get('dc_node')!=node: m['dc_node']=node; m['dc_t']=b.turn
                m.setdefault('dc_t',b.turn)
                myd=_dist(b.pos,NODE_XY.get(str(node),b.pos))
                rank=sum(1 for tm in b.tm.values() if _dist(tm['pos'],NODE_XY.get(str(node),tm['pos']))<myd-15)
                if b.turn-m.get('dc_t',b.turn)>=12 or rank==0:
                    if me['node']==node:
                        return {'action':['use']} if me.get('use_site') else b.hold(3473)
                    return b.go(node,node)
        if me['has_c4']:
            if me.get('use_site'): return {'action':['use']}
            aa=7481 if 8 in b.alive_e else (3473 if 9 in b.alive_e else 6370)
            return b.go(SITE_A,aa)
        # anti-stall: by turn240 push site no matter what
        if b.turn>=240:
            if me['node']!=SITE_A and _dist(b.pos,NODE_XY[str(SITE_A)])>60:
                return b.go(SITE_A,6370)
            n=b.step_aim()
            return b.hold(n or (6370 if int(b.t)%6<4 else 3643))
        # mid AWP threat: CT9 alive & fresh intel on mid line -> wait at cover
        v9=b.seen.get('9') or b.m.get('intel',{}).get('9')
        awp_wait=False
        if 9 in b.alive_e and v9 and b.turn-v9['turn']<40:
            vx=NODE_XY.get(str(v9['node']))
            if vx and vx[0]>700 and vx[1]>350:
                awp_wait=True
        if awp_wait and me['node'] in (5550,5589,5923) and b.pos[0]<650:
            n=b.step_aim()
            return b.hold(n or 8595)
        path=[5550,8595,3473,6370]
        k=m.get('a_k',0)
        # don't sprint mid before turn90 (CT setup) unless teammates already pushing
        if b.turn<90 and k>=1 and not any(t['pos'][0]>700 for t in b.tm.values()):
            n=b.step_aim()
            return b.hold(n or 5918)
        if k<len(path):
            if me['node']==path[k]: m['a_k']=k+1
            else: return b.go(path[k],3473 if k>=1 else 5918)
        # at short 6370: captain#11 CT8 camps pit 7481 farming A entries -> clear pit first
        n=b.step_aim()
        if n: return b.hold(n)
        if me['node']!=6370:
            return b.go(6370,7481 if 8 in b.alive_e else 3473)
        if 8 in b.alive_e:
            return b.hold(7481 if int(b.t)%6<4 else 3473)
        return b.hold(3473 if int(b.t)%6<4 else 1406)

    def postplant_a(self):
        b=self.b; me=b.me; m=b.m
        for ds in b.o.get('defuse_sounds',[]):
            n=ds.get('node') if isinstance(ds,dict) else ds
            if n:
                if _dist(b.pos,NODE_XY.get(str(n),b.pos))>55:
                    return b.go(n,n)
                return b.hold(n)
        for c in b.o.get('contacts',[]):
            if c.get('source')=='defuse_sound':
                return b.go(c['node'],c['node'])
        if not b.tm:
            if _dist(b.pos,NODE_XY[str(SITE_A)])>80:
                return b.go(SITE_A,SITE_A)
            return b.hold(SITE_A)
        holds={0:6370,1:1646,2:1406,3:3643,4:6370}
        aims={0:3473,1:7390,2:6370,3:6370,4:3473}
        alt={0:6347,1:7481,2:3643,3:1406,4:8595}
        # captain#11: CT8 alive -> postplant preaim pit 7481 (it farmed our A plants)
        if 8 in b.alive_e:
            aims[b.slot]=7481
        return self._pp_aim(holds[b.slot],aims[b.slot],alt)

    def gather(self):
        b=self.b; me=b.me; m=b.m
        # G081(win 9-3) vs G097(lose 2-10): CT6@6844(699,301) passive -> early POP0 wins duel;
        # CT6@3841(701,308) aggressive preaim -> everyone who walks 3771/6817 gets tapped t125-165.
        # Rule: hold y>=470 until turn150; scout duel node by 0/1; rest push only after CT5/6 death.
        if b.turn<40:
            return b.hold(908 if b.slot==4 else 6906)
        c6=5 not in b.alive_e or 6 not in b.alive_e
        if b.slot==4:
            # rear guard: 3229 (y>=494, off CT6@6814 line); avoid 1033/6422 (G114R8 died t111@6463 en route)
            if me['node']!=3229:
                if b.pos[1]<470:
                    return b.go(3229,908)
                return b.go(3229,908,walk=True)
            n=b.step_aim()
            if n: return b.hold(n)
            return b.hold(908 if int(b.t)%8<6 else 3253)
        if c6 or b.turn>=200:
            # captain#30: banana car fire burns x>655,y<312 until ~turn152; wait it out
            if b.turn<152 and b.pos[0]>650 and b.pos[1]<316:
                return b.go(3621,3841)
            return None  # caller: transition to advance
        # duel scout: slot0 primary at 3621, slot1 backup at 3752 (both ~55u from 3841)
        if b.slot in (0,1):
            dn={0:3621,1:3752}[b.slot]
            if b.turn>=(125 if b.slot==0 else 140):
                if me['node']!=dn:
                    return b.go(dn,3841)
                return b.hold(3841 if int(b.t)%4<3 else 6814)
        safe={0:3229,1:3253,2:3253,3:3229}[b.slot]
        if _dist(b.pos,NODE_XY.get(str(safe),NODE_XY.get(safe,b.pos)))>40:
            return b.go(safe,908)
        return b.hold(908 if int(b.t)%8<6 else 3229)

    def advance(self):
        b=self.b; me=b.me; m=b.m
        # move up banana to gate staging nodes; clear sandbags
        if b.slot==4:
            # rear guard at 3229. G123R8: blind turn200 push walked into CT6@6823(669,311) and died t147@6804.
            # If CT6 alive & seen forward (y<330), NEVER enter x>640,y<340 corridor; hold & cover 3841/6823.
            c56=(5 not in b.alive_e and 6 not in b.alive_e)
            v6=b.seen.get('6') or b.m.get('intel',{}).get('6')
            fwd6=False
            if 6 in b.alive_e and v6 and b.turn-v6['turn']<50:
                xy=NODE_XY.get(str(v6['node']))
                if xy and xy[1]<330 and xy[0]>630: fwd6=True
            if fwd6 and not c56:
                if b.pos[1]<440:
                    return b.go(3229,908)
                if me['node']!=3229: return b.go(3229,908)
                n=b.step_aim()
                if n: return b.hold(n)
                return b.hold(3841 if int(b.t)%6<4 else 6823)
            if b.turn<(150 if c56 else 165) and me['node'] in (3253,3229):
                if me['node']!=3229: return b.go(3229,908)
                return b.hold(908 if int(b.t)%8<6 else 3253)
            if me['node']!=6909:
                return b.go(6909,908)
            # GO1 fallback: unstick teammates who never heard POP1
            if b.turn>=200 and not m.get('pop1') and not m.get('go1_said'):
                m['go1_said']=1; m['pop1']=b.turn
                tx=b.say('GO1')
                if tx: return {'action':['hold',908],'say':tx}
            return b.hold(908 if int(b.t)%8<6 else 3841)
        gate={0:1554,1:6961,2:6965,3:6964}[b.slot]
        path={0:[3771,6817],1:[3771,6906],2:[6462,3771,6906],3:[6468,3771,6817]}[b.slot]
        k=m.get('rt_k',0)
        if k<len(path):
            if me['node']==path[k]:
                m['rt_k']=k+1
            else:
                return b.go(path[k],3841)
        # smoke duty: slot1 -> 7838 at turn>=156; slot3 -> 2438
        if b.slot==1 and me.get('smoke') and b.canthrow and b.turn>=156 and not m.get('smk1'):
            lu=b.lineup('B_CT_SMOKE') or b.lineup('B_CT_CAR_SMOKE')
            if lu:
                m['smk1']=1
                out={'action':lu}
                tx=b.say('SMK 7838')
                if tx: out['say']=tx
                return out
        if b.slot==3 and me.get('smoke') and b.canthrow and b.turn>=156 and not m.get('smk3'):
            lu=b.lineup('B_COFFINS_SMOKE')
            if lu:
                m['smk3']=1
                out={'action':lu}
                tx=b.say('SMK 2438')
                if tx: out['say']=tx
                return out
        # flash duty: slot2 pops site flash then GO; others fallback slot3, slot0
        smk_done=('7838' in m.get('smks',{})) or m.get('smk1') or b.turn>=176
        if smk_done and b.turn>=168:
            order=[2,3,0,1,4]
            flasher=None
            for s in order:
                if s==b.slot:
                    if me.get('flash') and b.canthrow: flasher=s
                    break
                tm=b.tm.get(s)
                if tm is not None: break  # earlier-priority teammate alive: they handle
            if flasher==b.slot and not m.get('pop1_sent'):
                m['pop1_sent']=1; m['pop1']=b.turn
                out={'action':['flash',4547]}
                tx=b.say('POP1')
                if tx: out['say']=tx
                return out
        smk_t=m.get('smks',{}).get('7838')
        c56=(5 not in b.alive_e and 6 not in b.alive_e)
        smk_ok=(smk_t is not None and b.turn-smk_t>=20) or b.turn>=185 or (c56 and b.turn>=160)
        if not smk_ok:
            wait={0:6817,1:6906,2:6906,3:6817}[b.slot]
            if _dist(b.pos,NODE_XY.get(wait,b.pos))>40:
                return b.go(wait,3841)
            return b.hold(3841 if int(b.t)%6<3 else 1670)
        if me['node']!=gate:
            return b.go(gate,3841 if int(b.t)%6<3 else 1670)
        return b.hold(1670 if int(b.t)%6<3 else 3841)

    def entry(self):
        b=self.b; me=b.me; m=b.m
        # carrier: straight to plant, guarded
        if me['has_c4']:
            if me.get('use_site'): return {'action':['use']}
            if me['node'] in B_SITE_NODES or m.get('plant_commit'):
                m['plant_commit']=1
                return b.go(SITE_B,self.threat_aim())
            # Tv1.16: carrier near site must NOT trigger MV (self mv_until renewal made
            # me orbit 7191<->2034 for 60 turns in G171R7 instead of planting).
            if _dist(b.pos,NODE_XY[SITE_B])>=120 and b.m.get('mv_said')!=1 and me.get('move_blocked'):
                tx=b.say('MV')
                if tx:
                    b.m['mv_said']=1
                    return {'action':['move',SITE_B],'say':tx}
            return b.go(SITE_B,self.threat_aim())
        if b.slot==4:
            # Tv1.18 captain#42: no plant by turn260 -> stop camping 7191, push site.
            if b.turn>=260 and not b.o.get('site'):
                if me['has_c4']:
                    if me.get('use_site'): return {'action':['use']}
                    return b.go(SITE_B,7956 if 5 in b.alive_e else 1843)
                if me['node'] not in (7690,7691,1670,4547):
                    return b.go(7690,7956 if 5 in b.alive_e else 1843)
                n=b.step_aim()
                if n: return b.hold(n)
                return b.hold(1843 if int(b.t)%6<4 else 7956)
            # GO1 fallback for teammates stuck at door
            if b.turn>=200 and not m.get('go1_said'):
                m['go1_said']=1
                if not m.get('pop1'): m['pop1']=b.turn
                tx=b.say('GO1')
                if tx: return {'action':['hold',908],'say':tx}
            # trail entry: 7191; CT5&6 dead -> CT7 peeks 1936 (captain#30), else 1843
            c56=(5 not in b.alive_e and 6 not in b.alive_e)
            fa=7956 if 5 in b.alive_e else (1936 if c56 else 1843)
            if b.o.get('site'): return self.postplant()
            # G123R12: CT7@1843 tapped me 6 turns from 7191 while holding 6970. Hunt fresh intel first.
            h=self.hunt7()
            if h is not None: return h
            # Tv1.17: low hp + fresh CT7 behind us (y>250): stop and face it, don't walk into its back-shot lane
            v7=b.seen.get('7') or b.m.get('intel',{}).get('7')
            if me['hp']<35 and 7 in b.alive_e and v7 and b.turn-v7['turn']<40:
                vx=NODE_XY.get(str(v7['node']))
                if vx and vx[1]>250:
                    return b.hold(v7['node'])
            # Tv1.19 G186R12: died full-hp at 7193 dueling CT5@7956. captain#41:
            # 7196 shows only half body to 7956. CT5 alive -> perch 7196 not 7191.
            perch = 7196 if 5 in b.alive_e else 7191
            if me['node']!=perch:
                return b.go(perch,fa)
            # G153R8: whole team aimed empty 1936 while CT7 camped 1843 and HS'd everyone.
            # c56 dead: alternate real body 1843 with 1936 peek angle.
            # Tv1.15: freeze aim at 7191. G159R3: CT7 preaimed 7191 and won duel by 1
            # tick while I rotated 1936->7635. Fixed single angle wins (G158R8/11/12).
            v7=b.seen.get('7') or b.m.get('intel',{}).get('7')
            if 7 in b.alive_e and v7 and b.turn-v7['turn']<30:
                vx=NODE_XY.get(str(v7['node']))
                # Tv1.17: G174R11 CT7 flanked from behind via banana (y>250) and
                # shot me in the back at 6965 while I held 1936. Lock any fresh CT7.
                if vx and vx[0]<860 and vx[1]<480:
                    return b.hold(v7['node'])
            return b.hold(fa)
        fin={0:[1670,7690,4547],1:[1670,7187],2:[1670,4547],3:[1670,7690]}[b.slot]
        aims={0:[1843,1843,1843],1:[7956,7956],2:[7956,4947],3:[4947,4947]}[b.slot]
        k=m.get('rt_k',0)
        if k<len(fin):
            if me['node']==fin[k]: m['rt_k']=k+1
            else: return b.go(fin[k],aims[k])
        if b.o.get('site'): return self.postplant()
        # sweep remaining CT: freshest intel near site, else default angle
        for eid in b.alive_e:
            v=b.seen.get(str(eid))
            if v and b.turn-v['turn']<25 and v['node'] in B_SITE_NODES:
                if _dist(b.pos,NODE_XY.get(v['node'],b.pos))>50:
                    return b.go(v['node'],v['node'])
                return b.hold(v['node'])
        sweep={0:7885,1:7956,2:4947,3:8202,4:6970}[b.slot]
        if me['node']!=sweep and _dist(b.pos,NODE_XY.get(sweep,b.pos))>60:
            return b.go(sweep,sweep)
        return b.hold({0:2210,1:7885,2:4962,3:4547,4:6970}[b.slot])

    def postplant(self):
        b=self.b; me=b.me; m=b.m
        # defuse sound anywhere: contest immediately
        for ds in b.o.get('defuse_sounds',[]):
            n=ds.get('node') if isinstance(ds,dict) else ds
            if n:
                if _dist(b.pos,NODE_XY.get(n,b.pos))>55:
                    return b.go(n,n)
                return b.hold(n)
        # last T alive: don't camp far angle, contest bomb (G034R11: CT7 defused freely at 4547 while I held 6970)
        if not b.tm and b.o.get('site')=='B':
            if me['node'] not in (7690,4515,7695,4547):
                return b.go(7690,4547)
            return b.hold(4547)
        # 2 T alive: converge to crossfire near bomb instead of split wide (G063R10: picked off one by one)
        if len(b.tm)==1 and b.o.get('site')=='B' and b.slot==4:
            if me['node'] not in (7690,7691,7695):
                return b.go(7690,8120)
            n=b.step_aim()
            if n: return b.hold(n)
            if b.steps():
                appr=[8120,8506,7193,1670]
                return b.hold(appr[(b.turn//6)%4])
            return b.hold(8120 if int(b.t)%6<4 else 8506)
        holds={0:7187,1:7956,2:1895,3:8202,4:7191}
        aim={0:7885,1:7885,2:4962,3:4547,4:8120}
        # captain#30: CT5&6 both dead -> CT7 first peeks from 1936/7635 through smoke ~turn220-237
        c56dead=(5 not in b.alive_e and 6 not in b.alive_e)
        if c56dead and b.slot==4 and b.turn<260:
            aim[4]=1936
        alt={0:7885,1:1670,2:4947,3:4962,4:6970}
        h=holds[b.slot]; a=aim[b.slot]
        return self._pp_aim(h,a,alt,c56dead)

    def _pp_aim(self,h,a,alt,c56dead=False):
        b=self.b; me=b.me; m=b.m
        if m.get('pp_goal')!=h:
            m['pp_goal']=h; m['pp_done']=False
        if not m.get('pp_done'):
            if me['node']==h: m['pp_done']=True
            else: return b.go(h,a)
        for c in b.o.get('contacts',[]):
            if c.get('source')=='defuse_sound':
                return b.go(c['node'],c['node'])
        # latest intel: face freshest known enemy
        best=None
        for eid in b.alive_e:
            v=b.seen.get(str(eid)) or b.m.get('intel',{}).get(str(eid))
            if v and (best is None or v['turn']>best['turn']): best=v
        # teammate just died: CT7 north rotate likely, pre-aim his path
        for kf in b.o.get('killfeed',[]):
            v=kf.get('victim',99)
            if v<5 and v!=b.slot and not kf.get('teamkill'):
                m['tm_dead_t']=b.turn
        # Tv1.18 (G176R9): fresh live-enemy intel beats teammate-death rotate guess.
        # I was 14hp at 7690 facing empty 8120 while CT9 duel intel sat in seen.
        if best and b.turn-best['turn']<(45 if b.slot==4 else 25) and best.get('node'):
            return b.hold(best['node'])
        # Tv1.18: low hp -> face freshest threat incl. dead shooter's lane; CT8 retake
        # comes down east corridor y~108 (7817/7885). Don't stand open facing 8120.
        if b.slot==4 and me['hp']<35:
            if best and best.get('node') and b.turn-best['turn']<60:
                return b.hold(best['node'])
            if 8 in b.alive_e and 7 not in b.alive_e:
                return b.hold(7885)
        if b.slot==4 and b.turn-m.get('tm_dead_t',-99)<30 and 7 in b.alive_e:
            # Tv1.21 (match R13): CT8 pushing east corridor y~108 while teammates die
            # there -> face that intel instead of empty north rotation 8506/8120.
            if best and best.get('node') and b.turn-best['turn']<60 and best['node'] in (7769,7772,7774,7776,7777,7790,7814,7817,7838,7885,8311,2210):
                return b.hold(best['node'])
            return b.hold(8506 if int(b.t)%6<3 else 8120)
        fuse=(b.o.get('fuse') or 0)-b.turn
        if fuse and fuse<95:
            # late fuse: peek defuse likely, hold bomb
            return b.hold(4547 if int(b.t)%6<4 else a)
        n=b.step_aim()
        if n: return b.hold(n)
        if b.steps():
            # Tv1.19 G186R1: heard CT9 rotate east but faced generic 8120; its AWP
            # shot came from (950,105) due east. CT7 dead -> east corridor first.
            if b.slot==4 and 7 not in b.alive_e:
                return b.hold(7885 if int(b.t)%8<6 else 4547)
            appr=[8120,8506,7193,1670] if b.slot in (0,1,4) else [4962,1670,8120,8506]
            return b.hold(appr[(b.turn//6)%4])
        if best and b.turn-best['turn']<40:
            return b.hold(best['node'])
        # slot4: lock north rotate angle 8120 (G056R2: alt-aim 6970 window got me one-tapped by CT7@8120)
        if b.slot==4:
            # Tv1.18: CT7 dead & CT8 alive -> retake/defuse from CT-home east corridor
            if 7 not in b.alive_e and 8 in b.alive_e:
                return b.hold(7885 if int(b.t)%8<6 else 8120)
            return b.hold(8120)
        return b.hold(a if int(b.t)%8<6 else alt[b.slot])

SITEPOS={'A':[999.09,650.57],'B':[680.74,119.87]}
BANANA_NODES={485,476,3121,3229,3230,3253,6467,6715,3717,6908,1551,6965,908,686,6051,6287,3372,1033,6756,6814,1501,7172,7192,7193,3479,3137,6419,6420,1091,1162,6631,3621,646,6464,6465,6629,6662,1208,3752,1057,6666,1152,6622,6804,6907,6914,3771,6906,6970,3841,3667,6751,4029,7175,7198}
MID_NODES={5918,456,5589,5923,5920,5912,5550,8597,8595,3473,5910,3170,3174,6357,3276,3277,5570,5585,5552,5906,5983,6088,6069,5216,2960,2741,235,457,447,5160,5309,6172,6021,5393,5502,186,3159,537,464,3108,5593,8604,8601,8605,8613,6137,356,3502,6472,6356}
A_NODES={5309,5225,6172,6021,3368,6330,6654,6658,6731,3872,4295,1400,1448,6925,1509,1725,4334,1646,1406,6796,7390,6346,6347,3421,3419,6491,1076,6673,1404,1508,8597,8595,3473,5910,3170,3174,6357,6366,6413,1215,6746,6813,7132,3643,6370,4020,1549,7484,3595,1609,1588,1461,1484,1362,1376}

class CTPlan:
    def __init__(self,br):
        self.b=br
    def run(self):
        b=self.b; m=b.m; me=b.me; o=b.o
        site=o.get('site')
        if site:
            return self.retake(site)
        # rotation via radio ROTATE A/B (captain plan 'def' unused now)
        rot=m.get('rot')
        intel=m.get('intel',{})
        recent=[v for v in intel.values() if b.turn-v['turn']<50]
        for node,tn in m.get('down_nodes',[]):
            if b.turn-tn<60:
                recent.append({'node':node,'turn':tn})
        # self-trigger: I see >=2 enemies at one site (captain broadcasts elsewhere)
        if not rot:
            bc=sum(1 for v in recent if v['node'] in BANANA_NODES or v['node'] in B_SITE_NODES)
            ac=sum(1 for v in recent if v['node'] in A_NODES and v['node'] not in MID_NODES)
            if b.id==b.cap:
                if bc>=2:
                    m['rot']='B'; rot='B'
                    tx=b.say('ROTATE B')
                    if tx: return {'action':['hold',5550],'say':tx}
                if ac>=2:
                    m['rot']='A'; rot='A'
                    tx=b.say('ROTATE A')
                    if tx: return {'action':['hold',5550],'say':tx}
        # slot4 (me, id9) is the designated rotator
        if rot and b.slot==4:
            return self.rotate(rot)
        # non-rotators: hold static; if my site is the OTHER site and >=3 enemies confirmed there, small-id teammate of that site also rotates (handled by their own scripts)
        return self.setup()

    def rotate(self,site):
        b=self.b; me=b.me; m=b.m
        rally=8311 if site=='B' else 7090
        aim=1670 if site=='B' else 6370
        if me['node']!=rally and not m.get('rt_arr'):
            return b.go(rally,aim)
        m['rt_arr']=1
        # cap wait at 10 turns after arriving rally (R2: waited ~40 due to ROTATE resets)
        m.setdefault('rt_arr_t',b.turn)
        if m.get('rtgo') or b.turn-m['rt_arr_t']>=10 or not b.tm:
            return self.retake(site,force=True)
        return b.hold(aim)

    def setup(self):
        b=self.b; me=b.me; m=b.m
        # static high positions per captain v1
        cfg={0:(1843,7207),1:(4947,1670),2:(1609,3872),3:(7481,3643),4:(8311,1670)}[b.slot]
        h,a=cfg
        if me['node']!=h:
            if b.t<6 and not me.get('knife') and b.turn>12:
                return {'action':['knife']}
            if me.get('knife'):
                return {'action':['switch']}
            return b.go(h,a)
        if me.get('knife'): return {'action':['switch']}
        # utility: only slot4 has smoke/flash typically; use if enemy push mid
        if b.slot==4 and b.canthrow and me['node']==3473:
            mid_ids=[eid for eid in b.steps() if eid<5 and ((b.seen.get(str(eid)) or b.m.get('intel',{}).get(str(eid)) or {}).get('node') in MID_NODES)]
            if mid_ids and me.get('smoke') and not m.get('u_sm'):
                m['u_sm']=1
                return {'action':['smoke',5550]}
            if mid_ids and me.get('flash') and not m.get('u_fl') and b.turn>60:
                m['u_fl']=1
                return {'action':['flash',5550]}
        # hear footsteps: face freshest known enemy position
        if b.slot==4:
            n=b.step_aim()
            if n: return b.hold(n)
            if b.steps():
                appr=[1670,7207,1843,3733]
                return b.hold(appr[(b.turn//6)%4])
        return b.hold(a)

    def retake(self,site,force=False):
        b=self.b; me=b.me; m=b.m
        target=SITE_A if site=='A' else SITE_B
        sp=SITEPOS[site]
        cands=[(me['id'],_dist(b.pos,sp),me.get('defuse_kit'))]
        for tid,tm in b.tm.items():
            cands.append((tid,_dist(tm['pos'],sp),False))
        cands.sort(key=lambda x:(not x[2],x[1]))
        defuser=cands[0][0]
        fuse_left=(b.o.get('fuse') or b.turn)-b.turn
        if me['id']==defuser:
            if me.get('use_site'):
                need=25 if me.get('defuse_kit') else 50
                if fuse_left>need+8:
                    return {'action':['use']}
                return b.hold(target)
            return b.go(target,target)
        # escort angles
        holds={'A':{0:7090,1:7390,2:1725,3:4334,4:1646},'B':{0:8311,1:1670,2:7956,3:4962,4:8311}}
        aims={'A':{0:1406,1:6370,2:1406,3:1406,4:7390},'B':{0:4547,1:4547,2:1670,3:4547,4:4547}}
        h=holds[site][b.slot]
        key='rt_'+site
        if m.get(key)!=h: m[key]=h; m[key+'_done']=False
        if not m.get(key+'_done'):
            if me['node']==h: m[key+'_done']=True
            else: return b.go(h,aims[site][b.slot])
        if defuser not in b.tm and defuser!=me['id']:
            m[key+'_done']=False
            return b.go(target,target)
        for c in b.o.get('contacts',[]):
            if c.get('source')=='defuse_sound':
                return b.go(c['node'],c['node'])
        return b.hold(aims[site][b.slot])

def buy_action(br):
    me=br.me; b=br.board
    prices=b.get('side_prices',{}).get('CT' if br.side else 'T',{})
    cash=me['cash']
    rprice=prices.get('rifle',2700)
    have_rifle=me.get('primary') in ('rifle','awp','smg')
    match=br.o.get('match') or {}
    rnd=match.get('round') or 1
    prev=match.get('previous')
    # force-buy exceptions: pistol(1/13), half-last(12/24), OT(>24), match point against
    force = rnd in (12,24) or rnd>24
    sc=match.get('score') or [0,0]
    team=match.get('team',0)
    if len(sc)==2 and sc[1-team]>=12: force=True
    won_prev = bool(prev and prev.get('winner')==match.get('team'))
    pistol_win2 = rnd in (2,14) and won_prev
    items=[]
    if br.side==0:
        if rnd==14:
            return {'action':['wait']}
        if rnd in (1,13):
            items=['armor']
            if br.slot==1: items+=['flash','smoke']
            elif br.slot in (2,3,4): items+=['flash']
        elif pistol_win2:
            if not have_rifle: items=['smg']
            items+=['helmet'] if not me['helmet'] else (['armor'] if me['armor']<100 else [])
            if br.slot==1 and not me.get('smoke'): items+=['smoke']
            if not me.get('flash'): items+=['flash']
        elif cash>=3700 or force:
            if not have_rifle and cash>=rprice: items+=['rifle']
            if 'rifle' in items or have_rifle:
                if not me['helmet'] and cash>=rprice+1000: items+=['helmet']
                elif me['armor']<100 and cash>=(rprice if not have_rifle else 0)+650: items+=['armor']
            if br.slot in (1,3) and not me.get('smoke') and cash>=4200: items+=['smoke']
            if not me.get('flash') and cash>=4000: items+=['flash']
        elif force and cash>=1100:
            if not have_rifle: items=['smg']
            if me['armor']<50: items+=['armor']
        else:
            items=[]
    else:
        if rnd in (3,5):
            return {'action':['wait']}
        if rnd in (1,13):
            items=['armor']
            if br.slot in (0,1): items+=['defuse_kit']
            if not me.get('flash'): items+=['flash']
        elif pistol_win2:
            if not have_rifle: items=['smg']
            items+=['helmet'] if not me['helmet'] else (['armor'] if me['armor']<100 else [])
            if not me['defuse_kit'] and br.slot in (0,1,2): items+=['defuse_kit']
        elif cash>=3900 or force:
            if not have_rifle and cash>=rprice: items+=['rifle']
            if not me['helmet'] and cash>=rprice+1000: items+=['helmet']
            elif me['armor']<100 and cash>=650: items+=['armor']
            if not me['defuse_kit'] and br.slot in (0,1,2) and cash>=400: items+=['defuse_kit']
            if br.slot==4 and not me.get('smoke') and cash>=4400: items+=['smoke']
            if br.slot in (0,1,4) and not me.get('flash') and cash>=4200: items+=['flash']
        elif force and cash>=1100:
            if not have_rifle: items=['smg']
            if me['armor']<50: items+=['armor']
            if not me['defuse_kit']: items+=['defuse_kit']
        else:
            items=[]
    if items:
        return {'action':['buy']+items}
    return {'action':['wait']}

def decide(obs,memory):
    try:
        return _decide(obs,memory)
    except Exception:
        return {'action':['wait']}

def _decide(obs,memory):
    me=obs['me']
    br=Brain(obs,memory)
    if obs['phase']=='buy':
        return buy_action(br)
    # death report
    if me['hp']<=0:
        if not memory.get('reported_down') and obs['turn']>=me.get('radio_ready',0):
            memory['reported_down']=True
            last=memory.get('last_en')
            txt=f"DOWN {me['node']}"
            if last: txt+=f" EN {json.dumps(last)}"
            return {'say':txt}
        return {}
    if obs.get('post_round'):
        for item in obs.get('ground_weapons',[]):
            if item.get('in_reach') and item.get('ammo',0)>0:
                if item['gun'] in ('rifle','awp') and me.get('primary') not in ('rifle','awp'):
                    return {'action':['pickup',item['id']]}
        return {'action':['wait']}
    say=None
    if br.enemies:
        e=br.enemies[0]
        memory['last_en']=[e['id'],e['node'],obs['turn']]
        memory.setdefault('intel',{})[str(e['id'])]={'node':e['node'],'turn':obs['turn']}
        last_rep=memory.get('rep',{}).get(str(e['id']),-99)
        if obs['turn']-last_rep>15 and obs['turn']>=me.get('radio_ready',0):
            memory.setdefault('rep',{})[str(e['id'])]=obs['turn']
            say='EN '+json.dumps([e['id'],e['node'],obs['turn']])
    # CT captain: broadcast ROTATE when >=2 fresh enemies one site
    if br.side==1 and br.id==br.cap and not memory.get('rot_said'):
        intel=memory.get('intel',{})
        recent=[v for v in intel.values() if obs['turn']-v['turn']<50]
        bc=sum(1 for v in recent if v['node'] in BANANA_NODES or v['node'] in B_SITE_NODES)
        ac=sum(1 for v in recent if v['node'] in A_NODES and v['node'] not in MID_NODES)
        if bc>=2 or ac>=2:
            site='B' if bc>=ac else 'A'
            memory['rot']=site; memory['rot_turn']=obs['turn']; memory['rot_said']=1
            tx=br.say('ROTATE '+site)
            if tx: say=tx
    fight=br.combat()
    if fight is not None:
        if say: fight['say']=say
        return fight
    if br.side==0:
        if br.tplan=='A':
            out=TPlan(br).run_a()
        else:
            out=TPlan(br).run()
    else:
        out=CTPlan(br).run()
    if say and 'say' not in out: out['say']=say
    return out
