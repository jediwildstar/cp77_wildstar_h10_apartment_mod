#!/usr/bin/env python3
"""Re-draws a built screen mesh from its own geometry + UVs + textures (PNG sources) and compares it with
the original design. If every box quad sits on the right spot with the right crop, the result matches."""
import base64, json, os, struct, sys
import numpy as np
from PIL import Image
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); RAW = os.path.join(PROJ, 'source', 'raw')
mesh_json = sys.argv[1]; out_png = sys.argv[2] if len(sys.argv) > 2 else None
d = json.load(open(mesh_json)); r = d['Data']['RootChunk']
b = r['renderResourceBlob']['Data']; h = b['header']; buf = base64.b64decode(b['renderBuffer']['Bytes'])
qs, qo = h['quantizationScale'], h['quantizationOffset']
mats = {e['name']['$value']: e['index'] for e in r['materialEntries']}
files = r['localMaterialBuffer']['rawData']['Data']['Files']
chunk_mats = [c['$value'] for c in r['appearances'][0]['Data']['chunkMaterials']]
def tex_of(i):
    for v in files[i]['RootChunk']['values']:
        if 'ParalaxTexture' in v: return v['ParalaxTexture']['DepotPath']['$value']
quads = []
for k, c in enumerate(h['renderChunkInfos']):
    off = c['chunkVertices']['byteOffsets']['Elements']
    P = np.frombuffer(buf[off[0]:off[0] + 32], np.int16).reshape(4, 4)[:, :3] / 32767 * np.array([qs['X'], qs['Y'], qs['Z']]) + np.array([qo['X'], qo['Y'], qo['Z']])
    UV = np.frombuffer(buf[off[1]:off[1] + 16], np.float16).reshape(4, 2).astype(float)
    quads.append((P, UV, tex_of(mats[chunk_mats[k]])))
base_P = quads[0][0]
ymin, ymax = base_P[:, 1].min(), base_P[:, 1].max(); zmin, zmax = base_P[:, 2].min(), base_P[:, 2].max()
W, H = 1024, int(round(1024 * (zmax - zmin) / (ymax - ymin)))
canvas = np.zeros((H, W, 3), np.float32)
order = sorted(range(len(quads)), key=lambda k: quads[k][0][:, 0].mean())   # back to front along the normal (+X)
for k in order:
    P, UV, tex = quads[k]
    img = np.asarray(Image.open(os.path.join(RAW, tex.replace('\\', '/')[:-4] + '.png')).convert('RGB')).astype(np.float32)
    th, tw = img.shape[:2]
    y0, y1 = P[:, 1].min(), P[:, 1].max(); z0, z1 = P[:, 2].min(), P[:, 2].max()
    px0, px1 = int(round((y0 - ymin) / (ymax - ymin) * W)), int(round((y1 - ymin) / (ymax - ymin) * W))
    py0, py1 = int(round((zmax - z1) / (zmax - zmin) * H)), int(round((zmax - z0) / (zmax - zmin) * H))
    # uv at each corner: find u along Y and v along Z from the vertex data
    iu = np.argmin(P[:, 1]); u_at_y0 = UV[iu, 0]; u_at_y1 = UV[np.argmax(P[:, 1]), 0]
    v_at_z0 = UV[np.argmin(P[:, 2]), 1]; v_at_z1 = UV[np.argmax(P[:, 2]), 1]
    xs = np.arange(px0, px1); ys = np.arange(py0, py1)
    u = u_at_y0 + (xs + 0.5 - px0) / max(1, px1 - px0) * (u_at_y1 - u_at_y0)
    v = v_at_z1 + (ys + 0.5 - py0) / max(1, py1 - py0) * (v_at_z0 - v_at_z1)
    # stored texture row v (0 = first stored row) == PNG row (1 - v) because images are stored flipped
    sx = np.clip((u * tw).astype(int), 0, tw - 1); sy = np.clip(((1 - v) * th).astype(int), 0, th - 1)
    canvas[py0:py1, px0:px1] = img[sy][:, sx]
    print(f'part {k}: {os.path.basename(tex)} -> screen x{px0}-{px1} y{py0}-{py1}  depth {P[:,0].mean():+.5f}')
lay = json.load(open(mesh_json.replace('.mesh.json', '.layout.json')))
orig = np.asarray(Image.open(os.path.join(RAW, lay['image'])).convert('RGB').resize((W, H), Image.BILINEAR)).astype(np.float32)
diff = np.abs(canvas - orig).mean(); print(f'mean difference vs your design: {diff:.2f} (0-255)')
if out_png:
    Image.fromarray(np.concatenate([orig, canvas], 1).astype(np.uint8)).save(out_png)
