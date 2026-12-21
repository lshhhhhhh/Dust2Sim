"""Dust II map adapter. Keep the published node numbering and measured jumps."""
import window_route
from map_catalog import Graph, Locations, MapPack, STEP_MS


def load_graph(assets):
    if window_route.STEP_MS != STEP_MS:
        raise ValueError("Jump samples do not match the simulation step")
    nav = window_route.graph((assets / "navigation.json").read_bytes())
    return Graph(nav, window_route.TRACKS, window_route.NEW_NODES)


def export_graph(assets, nav):
    window_route.export_graph(assets, nav)
    return window_route.GRAPH_FILE


def locations(nodes, goals, landmark):
    SITES = {"A": landmark(479,100,98), "B": landmark(125,74,10)}
    SPAWNS = [[landmark(x,539,123) for x in (192,208,224,240,256)],
              [landmark(x,111,-118) for x in (340,350,360,370,380)]]
    GUARDS = {"A": [landmark(x,y,98) for x,y in [(458,83),(478,73),(483,109),(429,91),(500,88)]],
              "B": [landmark(x,y,10) for x,y in [(107,81),(140,91),(120,58),(86,95),(128,100)]]}
    B_WINDOW = 9984
    XBOX = 7113
    ENTRANCES = {"long": landmark(514,240,0), "short": landmark(380,222,6),
                 "tunnels": landmark(103,269,36), "window": B_WINDOW, "xbox": XBOX}
    MID_DOORS = landmark(271,211,0)
    return Locations(SITES, SPAWNS, GUARDS, ENTRANCES, {"A_SHORT": 1587}, MID_DOORS)


def lineups(ground, _zone, _patch, Lineup, ticks, places):
    MID_DOORS = places.mid_doors
    # Setups on either side of the doors are distinct. Long includes the sheltered
    # approach, blue, the corner, pit and the run up Long, but not Short or CT.
    _long = _zone((520, 920, 350, 980, -40, 90),
                  (620, 1420, 740, 1240, -50, 90),
                  (1170, 1770, 840, 1930, -60, 90),
                  (1250, 1850, 120, 1080, -210, 90))
    _outside_long = _zone((50, 900, -680, 350, -50, 105))
    _upper = _zone((-2150, -1600, 880, 1510, 0, 110),
                   (-2160, -1820, 1460, 1830, 0, 90))
    _outside_b = _zone((-1950, -1120, 40, 880, -40, 120))
    _xbox = _zone((-590, -170, 1010, 1510, -170, -30))

    _car = _patch(4854, 120, 72)
    _cross = _patch(9031, 145) | _patch(1420, 130)
    _mid_doors = _patch(MID_DOORS, 105)

    # Times are representative of each family of setups, rounded to decision
    # ticks. The close Xbox smoke uses the usual 2 s flight. See docs/protocol.md.
    return {
        "A_CAR_FIRE":     Lineup("A 大 → 车位火",    "fire", 4854, ticks(2),   _long, _car),
        "A_CROSS_SMOKE":  Lineup("A 大 → 过点烟",    "smoke",9031, ticks(5),   _long, _cross),
        "A_CAR_SMOKE":    Lineup("A 门外 → 车位烟",  "smoke",4854, ticks(6),   _outside_long, _car),
        "A_LONG_FLASH":   Lineup("A 门外 → 抢大闪",  "flash",7317, ticks(1.6), _outside_long, _patch(7317, 105)),
        "B_BACK_FIRE":    Lineup("B 洞 → 后平台火",  "fire", 2203, ticks(2),   _upper, _patch(2203, 120)),
        "B_SITE_FLASH":   Lineup("B 洞 → 包点闪",    "flash",5202, ticks(1.6), _upper, _patch(5202, 150)),
        "B_DOORS_SMOKE":  Lineup("B 洞外 → B 门烟",  "smoke",1687, ticks(8.3), _outside_b, _patch(1687, 120)),
        "B_WINDOW_SMOKE": Lineup("B 洞外 → B 窗烟",  "smoke",9984, ticks(8.4), _outside_b, _patch(9984, 100)),
        "CT_SMOKE":       Lineup("Xbox → 警家烟",    "smoke",8566, ticks(5.6), _xbox, _patch(8566, 130)),
        "MID_DOORS_SMOKE":Lineup("Xbox → 中门烟",    "smoke",MID_DOORS, ticks(2), _xbox, _mid_doors),
        "MID_DOORS_FLASH":Lineup("Xbox → 中门闪",    "flash",MID_DOORS, ticks(1.6), _xbox, _mid_doors),
    }


PACK = MapPack(
    key="dust2", build=2000950, hull_build="2000952", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    narrow_climbs=(window_route.CT_SHORT,),
    install_hint="Run python tools/import_map.py --download or see docs/map-data.md.",
)
