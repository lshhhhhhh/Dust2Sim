"""Daytime de_ancient. One measured standing graph, no airborne routes."""
import json
from pathlib import Path

from map_catalog import Graph, Locations, MapPack


def load_graph(assets):
    nav = json.loads((assets / "navigation.json").read_bytes())
    if nav["sampled_edges"] or nav["jumps"]:
        raise ValueError("This Ancient pack supports the standing graph only")
    return Graph(nav, {})


def export_graph(assets, nav):
    return "navigation.json"


def locations(nodes, goals, landmark):
    path = Path(__file__).with_name("ancient") / "locations.json"
    data = json.loads(path.read_bytes())
    return Locations(data["sites"], data["spawns"], data["guards"],
                     data["entrances"], smoke_targets={})


def lineups():
    return json.loads(Path(__file__).with_name("ancient_throws.json").read_bytes())


PACK = MapPack(
    key="ancient", build=2000955, hull_build="2000955", origin=(-2476, 3239),
    load_graph=load_graph, export_graph=export_graph, locations=locations, lineups=lineups,
    required=("navigation.json", "locations.json", "de_ancient.mesh", "c4-health.bin.gz",
              "visibility.bin.gz", "exposure.bin.gz", "shot_clearance.bin.gz",
              "lateral-heights.bin.gz", "ramp-tiles.bin.gz", "flat-tiles.bin.gz",
              "ramp-edges.bin.gz", "ramp-creases.bin.gz",
              "../smoke_data/de_ancient.smk", "../ancient_throws.json"),
    install_hint="Run python tools/import_ancient.py --download. See docs/ancient.md.",
    recover_seams=True,
)
