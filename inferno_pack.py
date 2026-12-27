"""Inferno navigation, landmarks and utility data for build 2000952."""
import json
from pathlib import Path

from map_catalog import Graph, Locations, MapPack, write_navigation
from map_inferno import GRAPH_FILE, build_navigation, map_points, tracks


def load_graph(assets):
    # The installed navigation-inferno.json is the archived Bronze graph.
    nav = build_navigation(assets)
    # Re-evaluate sight lines at the native feet height of restored positions.
    perches = frozenset(nav.get("b_perches", ())).union(nav.get("a_perches", ()))
    return Graph(nav, tracks(nav), perches)


def export_graph(assets, nav):
    write_navigation(assets, nav, GRAPH_FILE)
    return GRAPH_FILE


def locations(nodes, goals, landmark):
    return Locations(*map_points(nodes, goals), smoke_targets={})


def lineups():
    return json.loads(Path(__file__).with_name("inferno_throws.json").read_bytes())


PACK = MapPack(
    key="inferno", build=2000952, hull_build="2000952", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    required=("navigation.json", "seams.json", "c4-health.bin.gz"), install_hint="See docs/inferno.md.",
    recover_seams=True,
)
