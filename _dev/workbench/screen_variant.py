#!/usr/bin/env python3
"""Variant of a built screen mesh that only changes material parameters (same textures, nothing re-imported).

  screen_variant.py <kind_name> --suffix _glitch --set IsBroken=1 [--set Emissive=5 ...] [--only base|layers]

Writes _dev/screens/<kind_name><suffix>.mesh.json (+ a copy of the layout) -> jedi\\screens\\<kind>\\<name><suffix>.mesh;
build.sh converts and installs it like any other screen. Rebuilding the original screen does NOT update the variant:
run this again afterwards.
"""
import argparse, copy, json, os, shutil
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); SCREENS = os.path.join(PROJ, '_dev', 'screens')
ap = argparse.ArgumentParser(); ap.add_argument('screen'); ap.add_argument('--suffix', required=True)
ap.add_argument('--set', action='append', required=True, help='Param=value (float)'); ap.add_argument('--only', choices=['base', 'layers'])
a = ap.parse_args()
kind, name = a.screen.split('_', 1)
d = json.load(open(os.path.join(SCREENS, a.screen + '.mesh.json'))); r = d['Data']['RootChunk']
d['Header']['ArchiveFileName'] = f'jedi\\screens\\{kind}\\{name}{a.suffix}.mesh'
sets = {k: float(v) for k, v in (x.split('=', 1) for x in a.set)}
lb = r['localMaterialBuffer']; files = lb['rawData']['Data']['Files']
for e in r['materialEntries']:
    if not e['isLocalInstance']: continue
    mname = e['name']['$value']
    if a.only == 'base' and mname != 'screen_base': continue
    if a.only == 'layers' and mname == 'screen_base': continue
    for vals in (lb['materials'][e['index']]['values'], files[e['index']]['RootChunk']['values']):
        vals[:] = [v for v in vals if not any(k in v for k in sets)]
        vals += [{"$type": "Float", k: v} for k, v in sets.items()]
out = os.path.join(SCREENS, f'{a.screen}{a.suffix}.mesh.json'); json.dump(d, open(out, 'w'), indent=1)
shutil.copyfile(os.path.join(SCREENS, a.screen + '.layout.json'), os.path.join(SCREENS, f'{a.screen}{a.suffix}.layout.json'))
print(f'variant: jedi\\screens\\{kind}\\{name}{a.suffix}.mesh  ({", ".join(f"{k}={v}" for k, v in sets.items())}'
      f'{", only " + a.only if a.only else ""})')
