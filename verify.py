import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

exe, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
project = root / "multi.3mf"
results = {}
for mode in ("off", "on"):
    out = root / mode
    data = out / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data/"OrcaSlicer.conf").write_text(json.dumps({"app": {"global_disable_interference_travel": "1" if mode=="on" else "0"}}))
    env = {"PATH":os.environ["PATH"],"HOME":str(out),"APPIMAGE_EXTRACT_AND_RUN":"1","DISPLAY":os.environ.get("DISPLAY","")}
    if "XAUTHORITY" in os.environ:
        env["XAUTHORITY"] = os.environ["XAUTHORITY"]
    args = ["/usr/bin/time","-v",str(exe),"--datadir",str(data),"--outputdir",str(out),
            "--slice","0","--export-3mf","sliced.3mf",str(project)]
    run = subprocess.run(args,cwd=out,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=150)
    (out/"slice.log").write_text(run.stdout)
    if run.returncode:
        print(run.stdout[-9000:],flush=True)
        raise SystemExit(f"SLICE_FAILED {mode}: {run.returncode}")
    memory = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)",run.stdout)
    if not memory:
        raise SystemExit("Invalid memory measurement")
    with ZipFile(out/"sliced.3mf") as z:
        names = sorted(n for n in z.namelist() if n.endswith(".gcode"))
        if len(names) != 2:
            raise SystemExit(f"FIXTURE_INVALID {mode}: {names}")
        plates = []
        for name in names:
            gcode = z.read(name).decode()
            m = re.search(r"^;\s*reduce_infill_retraction\s*=\s*([01])\s*$",gcode,re.M)
            support = len(re.findall(r"^;\s*(?:TYPE|FEATURE):\s*Support",gcode,re.M|re.I))
            if not m or not support:
                print("\n".join(l for l in gcode.splitlines() if "support" in l.casefold())[:1400])
                raise SystemExit(f"FIXTURE_INVALID {mode} {name}: config={bool(m)} support={support}")
            plates.append({"plate":name,"setting":int(m[1]),"support_sections":support})
        results[mode] = (int(memory[1]), plates)
    print(json.dumps({mode:results[mode]}),flush=True)
expected = {"off":1,"on":0}
for mode,(_,plates) in results.items():
    if any(p["setting"]!=expected[mode] for p in plates):
        raise SystemExit("OVERRIDE_FAIL " + mode)
print("PASS: both conflicting 3MF plates honored the installation override, with support G-code present")
