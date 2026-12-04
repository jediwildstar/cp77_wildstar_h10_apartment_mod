#!/usr/bin/env python3
"""Imports PNGs from source/raw into .xbm (WolvenKit JSON) at the same path under source/archive.

usage: import_png.py [--rgba] <png path relative to source/raw> [...]
- Default: BC1 compressed (like the game's own screens, ~8x smaller in memory than raw RGBA), full mip chain.
- Masks (in a masks folder, or names with _mask/_scroll/_blink/_alpha) are linear data (isGamma 0) and are
  stored at half resolution (they are just shapes); everything else is colour (isGamma 1, sRGB).
- Stored vertically flipped, exactly like WolvenKit's import (verified in-game: masks must match the image).
- --rgba keeps the old uncompressed format.
Writes <name>.xbm.json files into ~/wb/xbm_out/<relative dir>/ (staging); build.sh converts + verifies them.
"""
import json, base64, copy, os, re, sys
import numpy as np
from PIL import Image
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(PROJ, 'source', 'raw')
WB = os.path.join(PROJ, '_dev', 'workbench')
sys.path.insert(0, WB)
import bc1q  # noqa: E402
TEMPLATE_RGBA = os.path.join(WB, 'xbm_template_truecolor.json')
TEMPLATE_BC1 = os.path.join(WB, 'xbm_template_bc1.json')
OUTDIR = os.path.expanduser('~/wb/xbm_out')
MASK_SCALE = 0.5

def is_mask(rel):
    n = rel.replace('\\', '/').lower()
    return '/masks/' in n or re.search(r'_(mask|scroll|blink|alpha)(_mask)?\.png$', n) is not None or '/_common/' in n

def mip_chain(img):
    out = [img]
    while out[-1].size != (1, 1):
        w, h = out[-1].size
        out.append(out[-1].resize((max(1, w // 2), max(1, h // 2)), Image.BOX))
    return out

def convert(rel, rgba=False):
    rel = rel.replace('\\', '/')
    src = os.path.join(RAW, rel)
    if not os.path.exists(src): raise SystemExit(f'missing {src}')
    img = Image.open(src).convert('RGBA')
    mask = is_mask(rel)
    if mask and not rgba and min(img.size) >= 64:
        img = img.resize((max(16, int(img.size[0] * MASK_SCALE)), max(16, int(img.size[1] * MASK_SCALE))), Image.BOX)
    w, h = img.size
    if (w & (w - 1)) or (h & (h - 1)):
        print(f'  NOTE {rel}: {w}x{h} is not a power of two - the game prefers 512/1024/2048 sizes')
    d = json.load(open(TEMPLATE_RGBA if rgba else TEMPLATE_BC1)); r = d['Data']['RootChunk']
    blob = r['renderTextureResource']['renderResourceBlobPC']['Data']; hdr = blob['header']
    tmpl_mip = hdr['mipMapInfo'][0]
    flipped = img.transpose(Image.FLIP_TOP_BOTTOM)
    data = bytearray(); mips = []
    for m in mip_chain(flipped):
        mw, mh = m.size
        if rgba:
            enc = np.asarray(m, dtype=np.uint8).tobytes(); row = mw * 4; size = len(enc)
        else:
            if mask:  # keep masks crisp: pure black / white / red / green after filtering
                a = np.asarray(m.convert('RGB')); a = np.where(a >= 128, 255, 0).astype(np.uint8)
            else:
                a = np.asarray(m.convert('RGB'))
            enc, row, size = bc1q.encode(a)
        mi = copy.deepcopy(tmpl_mip)
        mi['layout']['rowPitch'] = row; mi['layout']['slicePitch'] = size
        mi['placement']['offset'] = len(data); mi['placement']['size'] = size
        mips.append(mi); data += enc
    hdr['mipMapInfo'] = mips
    hdr['sizeInfo']['width'] = w; hdr['sizeInfo']['height'] = h
    hdr['textureInfo']['mipCount'] = len(mips)
    hdr['textureInfo']['sliceSize'] = len(data); hdr['textureInfo']['textureDataSize'] = len(data)
    blob['textureData']['Bytes'] = base64.b64encode(bytes(data)).decode()
    r['width'] = w; r['height'] = h
    r['setup']['isGamma'] = 0 if mask else 1
    r['setup']['hasMipchain'] = 1
    depot = rel[:-4].replace('/', '\\') + '.xbm'
    d['Header']['ArchiveFileName'] = depot
    out = os.path.join(OUTDIR, os.path.dirname(rel)); os.makedirs(out, exist_ok=True)
    json.dump(d, open(os.path.join(out, os.path.basename(rel)[:-4] + '.xbm.json'), 'w'))
    print(f'  {depot}  {w}x{h}  {"mask" if mask else "colour"}  {"RGBA" if rgba else "BC1"}  {len(data)//1024} KB')
    return depot

if __name__ == '__main__':
    args = sys.argv[1:]; rgba = '--rgba' in args
    for a in [x for x in args if x != '--rgba']:
        convert(a, rgba)
