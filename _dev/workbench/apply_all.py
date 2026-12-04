#!/usr/bin/env python3
"""Re-applies every entry of applied_screens.json (built screens on other meshes) and prints
'<out_json>|<archive path>' per entry for build.sh to convert. Run by build.sh, so a rebuilt screen
(new speeds, new image, new masks) also updates every mesh that shows it."""
import json, os, subprocess, sys
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); WB = os.path.join(PROJ, '_dev', 'workbench')
for e in json.load(open(os.path.join(WB, 'applied_screens.json'))):
    passes = e.get('passes') or [{k: e[k] for k in ('material', 'screens', 'drop_appearances') if k in e}]
    src = os.path.join(PROJ, e['original']); out = os.path.join(PROJ, e['out_json'])
    for n, ps in enumerate(passes):   # one pass per screen material; each pass works on the previous one's output
        cmd = [sys.executable, os.path.join(WB, 'apply_screen.py'), src, ps['material'], '-o', out]
        for k, v in ps['screens'].items(): cmd += ['-s', f'{k}={v}']
        if ps.get('drop_appearances'): cmd += ['--drop-appearances', ps['drop_appearances']]
        if ps.get('keep_appearances'): cmd += ['--keep-appearances', ps['keep_appearances']]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode: sys.stderr.write(res.stdout + res.stderr); sys.exit(1)
        src = out
    print(f"{out}|{e['archive']}")
