"""Apply the native standing-hull scan to an archived navigation file at build time."""
import hashlib
import heapq
import json
import math


def reachable(edges, start):
    seen = {start}
    stack = [start]
    while stack:
        for n in edges[stack.pop()]:
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


def apply_scan(path, scan, start):
    original = path.read_bytes()
    if hashlib.sha256(original).hexdigest() != scan["source"]:
        raise ValueError("Standing hull scan was made on another navigation graph")
    nav = json.loads(original)
    old = nav["nodes"]
    links = scan["links"]
    reverse = [[] for _ in old]
    for i, row in enumerate(links):
        for j in row:
            reverse[j].append(i)
    main = reachable(links, start) & reachable(reverse, start)
    # Both sites, all ten spawn positions and the three public entrances on
    # the pinned source navigation must share bidirectional walking routes.
    anchors = {9654,2064,6947,6664,6484,6495,6413,4252,4327,9062,4325,9073,3899,7615,8468}
    if not anchors <= main:
        raise ValueError(f"Disconnected gameplay anchors: {anchors-main}")
    routes = [r for r in nav["jumps"] if all(n in main for n in r)
              and all(b in links[a] for a,b in zip(r,r[1:]))]
    # Preserve public aim IDs. Map movement goals on discarded surfaces to the
    # nearest reachable stance by distance along the original navigation graph.
    distance = [0 if i in main else math.inf for i in range(len(old))]
    alias = list(range(len(old)))
    queue = [(0.,i) for i in sorted(main)]
    original_reverse = [[] for _ in old]
    for i,row in enumerate(nav["links"]):
        for j in row:
            original_reverse[j].append(i)
    while queue:
        cost,i = heapq.heappop(queue)
        if cost != distance[i]:
            continue
        for j in original_reverse[i]:
            d = cost + math.dist(old[i],old[j])
            if d < distance[j]:
                distance[j],alias[j] = d,alias[i]
                heapq.heappush(queue,(d,j))
    for i,cost in enumerate(distance):
        if not math.isfinite(cost):
            # No path to this disconnected historical island. Select a goal only.
            alias[i] = min(main,key=lambda n:(math.dist(old[n],old[i]),n))
    nav["nodes"] = [[round((p[0]+2476)/4.4,5),round((3239-p[1])/4.4,5),round(p[2]/4.4,5)]
                    if i in main and (p:=scan["feet"][i]) else v for i,v in enumerate(old)]
    nav["links"] = [[j for j in row if j in main] if i in main else [] for i,row in enumerate(links)]
    nav.update(jumps=routes,walk_goal=alias,hull_build=scan["build"])
    path.write_text(json.dumps(nav,separators=(",",":")),encoding="utf8")
    return {"reachable_stances":len(main),"usable_edges":sum(map(len,nav["links"])),"jump_routes":len(routes)}
