"""Trusted map packs, selected once before importing any simulation modules."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable, NamedTuple

# Distances use one normalized simulation grid. Overview images may have a
# different scale. Physics samples eight times per decision on every map.
SCALE = 4.4
STEP_MS = 25
DEFAULT_MAP = "dust2"


def write_navigation(folder, nav, filename):
    """Write only a derived, versioned file. Concurrent workers see complete JSON."""
    destination = Path(folder) / filename
    payload = json.dumps(nav, separators=(",", ":")).encode()
    if destination.exists():
        if destination.read_bytes() != payload:
            raise ValueError(f"Stale or modified generated graph: {destination}")
        return
    with NamedTemporaryFile(dir=folder, prefix="nav-", delete=False) as f:
        temp = Path(f.name)
        f.write(payload)
    try:
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)


class Graph(NamedTuple):
    navigation: dict
    tracks: dict
    extra_nodes: frozenset = frozenset()


class Locations(NamedTuple):
    sites: dict
    spawns: list
    guards: dict
    entrances: dict
    smoke_targets: dict
    mid_doors: int | None = None


class MapPack(NamedTuple):
    key: str
    build: int
    hull_build: str
    origin: tuple[float, float]
    load_graph: Callable[[Path], Graph]
    export_graph: Callable[[Path, dict], str]
    locations: Callable
    lineups: Callable
    required: tuple[str, ...] = ("navigation.json",)
    install_hint: str = "See docs/map-data.md."
    demo: tuple[str, str] = ("easy_bot.py", "easy_bot.py")
    recover_seams: bool = False
    # Routes that can only be climbed single file, in order of ascent.
    narrow_climbs: tuple[tuple[int, ...], ...] = ()

    @property
    def name(self):
        return "de_" + self.key

    @property
    def assets(self):
        return Path(__file__).with_name(self.key)

    def world(self, point):
        x, y, z = point
        return self.origin[0]+SCALE*x, self.origin[1]-SCALE*y, SCALE*z


def _dust2():
    from dust2_pack import PACK
    return PACK


def _inferno():
    from inferno_pack import PACK
    return PACK


def _ancient():
    from ancient_pack import PACK
    return PACK


# Use fixed factories. Never import module names from the command line.
_PACKS = {"dust2": _dust2, "inferno": _inferno, "ancient": _ancient}
MAPS = tuple(_PACKS)
_active = None


def select_map(key=None):
    """Pin a pack for this process. Existing C++ modules retain graph references."""
    global _active
    if key is None:
        if _active is not None:
            return _active
        key = os.environ.get("CS2SIM_MAP", os.environ.get("DUST2SIM_MAP", DEFAULT_MAP))
    key = key.removeprefix("de_")
    if key not in _PACKS:
        raise ValueError(f"Unknown map {key!r}. Available: {', '.join(MAPS)}")
    if _active is None:
        pack = _PACKS[key]()
        if pack.key != key:
            raise ValueError(f"Expected map pack {key!r}, got {pack.key!r}")
        _active = pack
    elif _active.key != key:
        raise RuntimeError(f"Map {_active.key!r} is already active. Start a new process for {key!r}.")
    return _active
