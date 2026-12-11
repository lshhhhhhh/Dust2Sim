"""Load a local referee tape and its matching collision mesh."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / ".cache" / "recordings"


def collision_mesh():
    try:
        from awpy._awpy import VisibilityChecker
    except ModuleNotFoundError:
        from _awpy import VisibilityChecker
    return VisibilityChecker(ROOT / "dust2" / "de_dust2.mesh")


def load_match(path):
    source = path.read_text("utf-8-sig")
    if path.suffix.lower()==".html":
        marker = "const D = "
        if marker not in source:
            raise ValueError("Select a match replay HTML, not a results index")
        data = json.JSONDecoder().raw_decode(source.split(marker,1)[1])[0]
    else:
        data = json.loads(source)
    if isinstance(data,list):
        # Official round-robin JSON stores the roster in the match filename.
        names = re.fullmatch(r"\d+_(.+)_vs_(.+)_\d+", path.stem)
        data = {"rounds":data,"teams":list(names.groups()) if names else ["Team 1","Team 2"]}
    if not data.get("rounds") or len(data.get("teams",[]))!=2:
        raise ValueError("Expected a replay with two teams and recorded rounds")
    return data
