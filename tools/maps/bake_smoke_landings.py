"""Find ground throws beside raised NAV targets on the Dust II short-A approach."""
import math


def short_smoke_landings(radar, transform, physics):
    # Use the rounded coordinates shipped to both the referee and SourceTV.
    scale = transform["scale"]
    points = [(transform["pos_x"] + x*scale, transform["pos_y"] - y*scale, z*scale)
              for x,y,z in radar]
    def short_approach(x,y):
        return (380 <= x <= 580 and 1930 <= y <= 2350
                or 470 <= x <= 925 and 2280 <= y <= 2635)

    floors = []
    for node,(x,y,z) in enumerate(points):
        if not (short_approach(x,y) and 95 <= z <= 102):
            continue
        # Require a continuous patch of walkable floor and standing headroom.
        # This excludes portal samples inside the parapet and the street below.
        if all(not physics.is_visible((x+dx,y+dy,z+8), (x+dx,y+dy,z-10))
               and physics.is_visible((x+dx,y+dy,z+8), (x+dx,y+dy,z+72))
               for dx in (-16,0,16) for dy in (-16,0,16)):
            floors.append(node)

    landings = {}
    for node,(x,y,z) in enumerate(points):
        if not (short_approach(x,y) and 117 <= z <= 161):
            continue
        nearby = sorted((math.hypot(x-points[n][0],y-points[n][1]), n) for n in floors)
        for distance,n in nearby:
            if distance > 88:
                break
            fx,fy,fz = points[n]
            if physics.is_visible((x,y,z+32), (fx,fy,fz+32)):
                landings[node] = n
                break
    return landings
