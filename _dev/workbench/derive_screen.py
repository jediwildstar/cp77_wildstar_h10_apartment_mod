#!/usr/bin/env python3
"""Make a new screen design from an existing one (image + its masks), e.g. to fill an odd-shaped screen better.

  derive_screen.py <image png rel. to source/raw> <new name> [--move X0,Y0,X1,Y1:DX,DY ...] [--crop X0,Y0,X1,Y1]

  --move  moves a block of the image (and the masks) by DX,DY first; the vacated area is filled with the background
          from the same columns 24 px higher (keeps scanline patterns), e.g. to get a logo out of a cut-off corner
  --crop  then crops to that rectangle and stretches it back to the original size (image: Lanczos, masks: nearest)
Writes <same folder>/<new name>.png and masks/<new name>_scroll.png / _blink.png; build it with screen_builder.py.
"""
import argparse, os
import numpy as np
from PIL import Image
RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'source', 'raw')
ap = argparse.ArgumentParser(); ap.add_argument('image'); ap.add_argument('name')
ap.add_argument('--move', action='append', default=[]); ap.add_argument('--crop')
a = ap.parse_args()
d, f = os.path.split(a.image); stem = f[:-4]
def find(kind):
    for sub in ('masks', 'mask', '.'):
        p = os.path.join(RAW, d, sub, f'{stem}_{kind}.png')
        if os.path.exists(p): return p
src = {'image': os.path.join(RAW, a.image), 'scroll': find('scroll'), 'blink': find('blink')}
out = {'image': os.path.join(RAW, d, a.name + '.png'),
       'scroll': os.path.join(RAW, d, 'masks', a.name + '_scroll.png'), 'blink': os.path.join(RAW, d, 'masks', a.name + '_blink.png')}
for k, p in src.items():
    if not p: continue
    im = Image.open(p); mode = im.mode; arr = np.asarray(im).copy(); H, W = arr.shape[:2]
    for mv in a.move:
        box, delta = mv.split(':'); x0, y0, x1, y1 = map(int, box.split(',')); dx, dy = map(int, delta.split(','))
        patch = arr[y0:y1, x0:x1].copy()
        if k == 'image': arr[y0:y1, x0:x1] = arr[y0 - 24:y1 - 24, x0:x1]   # background from just above
        else: arr[y0:y1, x0:x1] = patch[0, 0]                               # masks: the block's own background
        arr[y0 + dy:y1 + dy, x0 + dx:x1 + dx] = patch
    im = Image.fromarray(arr, mode)
    if a.crop:
        x0, y0, x1, y1 = map(int, a.crop.split(','))
        im = im.crop((x0, y0, x1, y1)).resize((W, H), Image.LANCZOS if k == 'image' else Image.NEAREST)
    os.makedirs(os.path.dirname(out[k]), exist_ok=True); im.save(out[k]); print(f'{k}: {os.path.relpath(out[k], RAW)}')
