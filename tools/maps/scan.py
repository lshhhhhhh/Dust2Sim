"""Bake a walk graph using CS2 standing hull traces, preserving stable node IDs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
LEAGUE=HERE.parents[1]
sys.path.insert(0,str(LEAGUE/"native"))
from record_demo import DEFAULT_SERVER, compatible_server, compile_plugin, staging_copy


def bake(out, rays, port, rays_only=False):
    navfile=LEAGUE/"dust2/navigation.json"
    nav=json.loads(navfile.read_bytes())
    nodes=[[-2476+4.4*x,3239-4.4*y,4.4*z] for x,y,z in nav["nodes"]]
    data=dict(nodes=[] if rays_only else nodes,links=nav["links"],jumps=nav["jumps"],rays=rays)
    code=(HERE/"walk_scan.js").read_text().replace("/*__INPUT__*/ {}",json.dumps(data,separators=(",",":"))).encode()
    frames=math.ceil(len(data["nodes"])*2/64*5/64)+6
    text,build=run_scan(code,frames,out.with_suffix(".log"),port)
    if rays_only:
        matches=ray_results(text,len(rays))
        out.write_text(json.dumps([matches[i] for i in range(len(rays))]))
    else:
        parse_scan(out, text, build, navfile, len(rays))


def run_scan(code,frames,log,port,timeout=150):
    lab=LEAGUE/".cache"
    log.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=lab,prefix="hull-scan-") as tmp:
        game=Path(tmp)/"game"
        shutil.copytree(DEFAULT_SERVER,game,copy_function=staging_copy,ignore=shutil.ignore_patterns("*.dem","*.log","*.dmp"))
        build=compatible_server(game)
        css=game/"csgo/addons/counterstrikesharp"
        plugin=css/"plugins/DustReplay"
        compile_plugin(css,plugin)
        cfg=css/"configs/core.json"
        flags=json.loads((cfg if cfg.exists() else cfg.with_name("core.example.json")).read_bytes())
        cfg.write_text(json.dumps(dict(flags,AutoUpdateEnabled=False,PluginHotReloadEnabled=False)))
        # The normal replay plug-in clocks the map script and exits the server.
        frame=dict(shots=[],p=[[0,0,0,0,0,100]]*10,guns=["weapon_glock"]*10)
        (plugin/"clip.json").write_text(json.dumps([frame]*frames))
        (plugin/"film.json").write_text(json.dumps(dict(models=["",""],names=[f"Probe-{i}" for i in range(10)])))
        script=game/"csgo/maps/scripts/dust_native.vjs_c"
        script.parent.mkdir(parents=True,exist_ok=True)
        script.write_bytes(struct.pack("<IHHII4sII",28+len(code),12,4,8,1,b"DATA",8,len(code))+code)
        cmd=[str(game/"bin/win64/cs2.exe"),"-dedicated","-insecure","-console","-condebug","-ip","127.0.0.1",
             "-port",str(port),"+tv_port",str(port+1),"+sv_lan","1","+sv_hibernate_when_empty","0","+tv_enable","1","+map","de_dust2"]
        with log.open("wb") as sink:
            subprocess.run(cmd,cwd=game/"bin/win64",stdout=sink,stderr=subprocess.STDOUT,
                           timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW,check=False)
        text=log.read_text("utf8",errors="replace")
    return text,build


def ray_results(text,count):
    matches={int(i):int(v) for i,v in re.findall(r"DL_RAY (\d+) ([01])",text)}
    if "DL_SCAN_COMPLETE" not in text or set(matches)!=set(range(count)):
        raise ValueError("Incomplete native sightline scan")
    return matches


def parse_scan(out, text, build, navfile, ray_count):
    nav=json.loads(navfile.read_bytes())
    nodes=nav["nodes"]
    placements=[None]*len(nodes)
    links=[None]*len(nodes)
    for row in re.finditer(r"DL_NODE (\d+) ([-.\d]+) ([-.\d]+) ([-.\d]+) ([01])(?:[ \t]+([\d,]+))?",text):
        i=int(row[1])
        if row[5]=="1":
            placements[i]=list(map(float,row.groups()[1:4]))
        links[i]=list(map(int,row[6].split(","))) if row[6] else []
    matches=ray_results(text,ray_count)
    if None in links:
        raise ValueError(f"Incomplete CS2 hull scan. See {out.with_suffix('.log')}")
    snapshot=dict(build=build,source=hashlib.sha256(navfile.read_bytes()).hexdigest(),feet=placements,links=links)
    out.write_text(json.dumps(snapshot,separators=(",",":")))
    out.with_suffix(".rays.json").write_text(json.dumps([matches[i] for i in range(ray_count)]))
    print(build,len(nodes),sum(p is not None for p in placements),sum(map(len,nav["links"])),sum(map(len,links)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--rays",type=Path)
    parser.add_argument("--rays-only",action="store_true")
    parser.add_argument("--port",type=int,default=27586)
    args=parser.parse_args()
    bake(args.output,json.loads(args.rays.read_bytes()) if args.rays else [],args.port,args.rays_only)
