#!/usr/bin/env python3
"""Checks a WolvenKit xbm round trip and works around the Linux Kraken compressor bug.

usage: xbm_safe.py compare <source.xbm.json> <roundtrip.xbm.json>   -> exit 0 if pixel data identical
       xbm_safe.py noise   <source.xbm.json>                        -> rewrites alpha as 254/255 noise (invisible)
The Kraken fallback (no Oodle on Linux) silently truncates some very uniform buffers (e.g. big white masks);
a little alpha noise avoids it.
"""
import json, base64, sys
import numpy as np

def data(p):
    b = json.load(open(p))['Data']['RootChunk']['renderTextureResource']['renderResourceBlobPC']['Data']
    return b, base64.b64decode(b['textureData']['Bytes'])

if sys.argv[1] == 'compare':
    _, a = data(sys.argv[2]); _, b = data(sys.argv[3])
    sys.exit(0 if a == b else 1)
elif sys.argv[1] == 'noise':
    p = sys.argv[2]; d = json.load(open(p))
    b = d['Data']['RootChunk']['renderTextureResource']['renderResourceBlobPC']['Data']
    a = np.frombuffer(base64.b64decode(b['textureData']['Bytes']), dtype=np.uint8).copy()
    comp = d['Data']['RootChunk']['setup']['compression']
    if comp == 'TCM_DXTNoAlpha' and len(a) % 8 == 0:
        # BC1: in blocks that only use colour 0 (all index bits 0) the second colour is unused -> randomise it
        blk = a.reshape(-1, 8); rng = np.random.default_rng(7)
        only0 = (blk[:, 4:8] == 0).all(1)
        blk[only0, 2] = rng.integers(0, 256, only0.sum()); blk[only0, 3] = rng.integers(0, 256, only0.sum())
        b['textureData']['Bytes'] = base64.b64encode(blk.tobytes()).decode(); json.dump(d, open(p, 'w'))
    elif len(a) % 4 == 0 and comp == 'TCM_None':
        px = a.reshape(-1, 4); rng = np.random.default_rng(7)
        px[:, 3] = np.where(rng.random(len(px)) < 0.5, 254, 255)
        b['textureData']['Bytes'] = base64.b64encode(px.tobytes()).decode()
        json.dump(d, open(p, 'w'))
