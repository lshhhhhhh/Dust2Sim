"""Build local runtime tables from AWPy inputs and a compatible local CS2 server."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools/maps"))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path,help="Directory containing de_dust2.nav, de_dust2.mesh and map_data.json")
    cli.add_argument("bomb_field",type=Path,help="Text KV3 export of baked_bomb_damage.vdata")
    cli.add_argument("--server",type=Path,help="Isolated CS2 server with the required plugins")
    args=cli.parse_args()
    for item in [args.bomb_field, *(args.source/n for n in ("de_dust2.nav","de_dust2.mesh","map_data.json"))]:
        if not item.is_file():
            cli.error(f"Missing input: {item}")
    out=ROOT/"dust2"
    if out.exists():
        cli.error("dust2/ already exists. Build into a fresh checkout.")
    import base
    import scan
    import walk_graph
    import lateral_scan
    import flat
    import ramps
    import bomb_field
    if args.server:
        scan.DEFAULT_SERVER = args.server.resolve()
    if scan.compatible_server(scan.DEFAULT_SERVER) != "2000952":
        cli.error("The movement scans for this release were measured on server 2000952.")
    scratch=ROOT/".cache/map-build"
    scratch.mkdir(parents=True,exist_ok=True)
    base.bake(args.source)
    shutil.copyfile(args.source/"de_dust2.mesh",out/"de_dust2.mesh")
    hull=scratch/"hull.json"
    scan.bake(hull,[],27587)
    walk_graph.apply_scan(out/"navigation.json",json.loads(hull.read_bytes()),6947)
    lateral_scan.measure(24,out/"lateral-heights.bin.gz",scratch/"lateral.log",port=27588,timeout=480)
    flat.main()
    ramps.main()
    ramps.main(fine=True)
    ramps.main(fine=True,crease=True)
    bomb_field.bake(ROOT,args.bomb_field,out/"c4-health.bin.gz")
    from import_map import check, export_navigation
    check(out)
    export_navigation(out)
    print("Local map matches all eleven competition data files:",out)


if __name__ == "__main__":
    main()
