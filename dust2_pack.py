"""Dust II map adapter. Keep the published node numbering and measured jumps."""
import json
from pathlib import Path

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


def lineups():
    try:
        data = Path(__file__).with_name("dust2_throws.json").read_bytes()
    except FileNotFoundError:
        # The Dust II ladder bundles the exact same bytes with its signed-off
        # native modules instead of sending both maps with every match.
        from dust2_catalogue import DATA
        data = DATA
    return json.loads(data)


PACK = MapPack(
    key="dust2", build=2000950, hull_build="2000952", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    narrow_climbs=(window_route.CT_SHORT,),
    install_hint="Run python tools/import_map.py --download or see docs/map-data.md.",
)
