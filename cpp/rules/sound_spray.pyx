"""Blind fire at one remembered defuse. No access to pawns or impact results."""
import math
import random

from cs2_map import SCALE
from spray_profile import LOCATION, PROFILES, PULL, TRACKS

GUN = {"pistol": ("glock", "usp"), "smg": ("mac", "mp9"), "rifle": ("ak", "m4"),
       "deagle": ("deagle",)*2, "awp": ("awp",)*2}


def weapon_profile(gun, side, index):
    """Interpolate fractional recovery. Hold the last supported bin in sparse tails."""
    rows = PROFILES[GUN[gun][side]]
    i = min(len(rows)-1, int(index))
    if i == len(rows)-1 or index == i:
        return rows[i]
    return tuple(x+(y-x)*(index-i) for x,y in zip(rows[i], rows[i+1]))


class SoundSpray:
    """One listener and one tap. Shot times come from the existing fire scheduler."""
    def __init__(self, seed, start, tap):
        self.rng = random.Random(seed)
        x,y,z = tap
        dx,dy = x-start[0], y-start[1]
        d = math.hypot(dx,dy)
        # Equal variance mix of fixed spatial and angular localization models.
        # Use a fixed world point so strafing never tracks a hidden player.
        spatial, slope, height, vertical = LOCATION
        sigma = math.hypot(spatial, slope*d*SCALE) / math.sqrt(2)
        offset = self.rng.gauss(0., sigma) / SCALE
        side = max(-.6*d, min(.6*d, offset)) / (d or 1.)
        self.anchor = (x+dy*side, y-dx*side, z+self.rng.gauss(height,vertical)/SCALE)
        self.last_ms = None
        self.last_gun = None
        self.count = 0
        self.track = ()
        self.cursor = 0
        self.used = self.yaw = self.pitch = 0.

    def advance(self, elapsed):
        # Resample entire strokes in milliseconds. At a splice keep the endpoint
        # and start the next motion from there, never teleport to a new offset.
        while elapsed > 0.:
            if self.cursor == len(self.track):
                self.track = self.rng.choice(TRACKS)
                self.cursor = 0
                self.mirror = self.rng.choice((-1, 1))
            duration, dx, dy = self.track[self.cursor]
            dt = min(duration-self.used, elapsed)
            self.yaw += self.mirror*dx*dt/duration
            self.pitch += dy*dt/duration
            self.used += dt
            elapsed -= dt
            if self.used >= duration-1e-8:
                self.used = 0.
                self.cursor += 1

    def shoot(self, start, gun, side, ms, cycle, recovery=None):
        gap = ms-self.last_ms if self.last_ms is not None else 0
        if self.last_gun != (gun,side) or gap > max(250, cycle*1.5):
            # Keep the sound, not the previous trigger pull.
            self.track = ()
            self.cursor = self.count = 0
            self.used = self.yaw = self.pitch = 0.
        elif self.last_ms is not None:
            self.advance(min(cycle if gap <= 0 else gap, 250))
        self.last_ms, self.last_gun = ms, (gun,side)
        index = self.count if recovery is None else recovery
        self.count += 1
        ky, kp, inaccuracy, spread = weapon_profile(gun, side, index)
        dx,dy,dz = (a-b for a,b in zip(self.anchor,start))
        dist = max(1./SCALE, math.hypot(dx,dy))
        # Soft limits keep long concatenated strokes searching around the cue.
        # Positive CS yaw points up on the radar, positive pitch down.
        sweep = 12.*math.tanh(self.yaw/12.)
        lift = 5.*math.tanh(self.pitch/5.)
        hand_y = sweep - PULL[0]*ky
        hand_p = lift - PULL[1]*kp
        yaw = math.atan2(-dy,dx) + math.radians(hand_y+ky)
        pitch = -math.atan2(dz,dist) + math.radians(hand_p+kp)

        def point(y,p):
            return (start[0]+dist*math.cos(y), start[1]-dist*math.sin(y),
                    start[2]-dist*math.tan(max(-1.553, min(1.553,p))))

        axis = point(yaw,pitch)
        # Independent radial draws for the two measured cone components.
        # Neither term is a camera movement. Never reroll after a collision.
        for radius in (inaccuracy,spread):
            theta = self.rng.random()*math.tau
            length = self.rng.random()*radius
            yaw += math.cos(theta)*length
            pitch += math.sin(theta)*length
        return axis, point(yaw,pitch)
