"""Inferno navigation, landmarks and utility data for build 2000952."""
import json
from pathlib import Path

from map_catalog import Graph, Locations, MapPack
from map_inferno import map_points, tracks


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


def lineups():
    return json.loads(Path(__file__).with_name("inferno_throws.json").read_bytes())


PACK = MapPack(
    key="inferno", build=2000952, hull_build="2000952", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    required=(GRAPH, "c4-health.bin.gz"), install_hint="See docs/inferno.md.",
    recover_seams=True,
)
