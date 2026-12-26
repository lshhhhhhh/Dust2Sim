"""Private adapter for the scanned 2000952 map and training examples."""
import json

from map_catalog import Graph, Locations, MapPack
from map_inferno import build_lineups, map_points, tracks


GRAPH = "navigation-inferno.json"


def load_graph(assets):
    nav = json.loads((assets / GRAPH).read_bytes())
    # Re-evaluate sight lines at the native feet height of restored positions.
    perches = frozenset(nav.get("b_perches", ())).union(nav.get("a_perches", ()))
    return Graph(nav, tracks(nav), perches)


def export_graph(assets, nav):
    return GRAPH


def locations(nodes, goals, landmark):
    return Locations(*map_points(nodes, goals), smoke_targets={})


def lineups(ground, zone, patch, lineup, ticks, places):
    return build_lineups(ground, patch, lineup, ticks)


PACK = MapPack(
    key="inferno", build=2000952, hull_build="2000952", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    required=(GRAPH, "c4-health.bin.gz"), install_hint="See docs/inferno.md.",
    demo=("examples/inferno/falcon.py", "examples/inferno/tide.py"), recover_seams=True,
)
