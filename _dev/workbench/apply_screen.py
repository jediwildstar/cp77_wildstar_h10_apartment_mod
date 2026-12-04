#!/usr/bin/env python3
"""Put screens built by screen_builder.py onto ANOTHER mesh's screen surfaces (e.g. a computer).

  apply_screen.py <ORIGINAL target mesh.json> <screen material> -s 1=<kind_name> [-s 2=<kind_name> ...]
                  [--drop-appearances SUFFIX] -o <out mesh.json>

- surfaces = separate pieces of geometry that use <screen material> (per LOD), numbered by size: 1 = biggest
- each assigned surface shows that built screen: its base image + its layers (scroll boxes, blink spots, still
  cut-outs) as small quads just in front, mapped through the surface's own UVs. Layers reuse the built screen's
  materials/textures (nothing new to import).
- surfaces of one chunk that get different screens are split into separate chunks (each with its own base material)
- --drop-appearances _alt_screen removes appearances whose name ends with that; --keep-appearances default keeps ONLY the
  listed ones (comma list); local materials no appearance uses any more are removed too.
Run it on the ORIGINAL mesh json (it refuses to run twice on the same mesh).
"""
import argparse, base64, copy, json, os, struct
import numpy as np

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCREENS = os.path.join(PROJ, '_dev', 'screens')
def cn(v): return {"$type": "CName", "$storage": "string", "$value": v}

ap = argparse.ArgumentParser(); ap.add_argument('target'); ap.add_argument('material')
ap.add_argument('-s', '--screen', action='append', required=True, help='SURFACE=kind_name, e.g. 1=4x3_17_civil_blue_improved; all=... for every surface')
ap.add_argument('--drop-appearances'); ap.add_argument('--keep-appearances', help='comma list: keep ONLY these appearances (e.g. default)')
ap.add_argument('-o', required=True)
a = ap.parse_args()
assign = {(k if k == 'all' else int(k)): v for k, v in (x.split('=', 1) for x in a.screen)}
def screen_of(rank): return assign.get(rank, assign.get('all'))

d = json.load(open(a.target)); r = d['Data']['RootChunk']
lb = r['localMaterialBuffer']
# two ways meshes store their own materials: the material buffer (newer) or embedded handles in preloadLocalMaterialInstances
PRELOAD = not lb.get('materials') and bool(r.get('preloadLocalMaterialInstances'))
if PRELOAD:
    files, hdrs = [], []
else:
    files = lb['rawData']['Data']['Files']; hdrs = lb['rawDataHeaders']

# ---- drop appearances + local materials nobody uses any more
if (a.drop_appearances or a.keep_appearances) and PRELOAD: raise SystemExit('--drop/--keep-appearances not supported for preload-material meshes yet')
if a.drop_appearances or a.keep_appearances:
    keep_names = set(a.keep_appearances.split(',')) if a.keep_appearances else None
    gone = [x['Data']['name']['$value'] for x in r['appearances']
            if (a.drop_appearances and x['Data']['name']['$value'].endswith(a.drop_appearances))
            or (keep_names is not None and x['Data']['name']['$value'] not in keep_names)]
    r['appearances'] = [x for x in r['appearances'] if x['Data']['name']['$value'] not in gone]
    used = {c['$value'] for x in r['appearances'] for c in x['Data']['chunkMaterials']}
    keep = [e for e in r['materialEntries'] if e['name']['$value'] in used or not e['isLocalInstance']]
    removed = [e['name']['$value'] for e in r['materialEntries'] if e not in keep]
    old = [(e, lb['materials'][e['index']], files[e['index']], hdrs[e['index']]) for e in keep if e['isLocalInstance']]
    lb['materials'][:] = []; files[:] = []; hdrs[:] = []
    for k, (e, m, f, h) in enumerate(old):
        e['index'] = k; lb['materials'].append(m); files.append(f); hdrs.append(h)
    r['materialEntries'] = keep
    print(f'dropped appearances {gone}; removed unused materials {removed}')

names = [e['name']['$value'] for e in r['materialEntries']]
if any(n.startswith(a.material + '_s') for n in names): raise SystemExit('already applied - run on the original mesh json')
apps = r['appearances']
screen_chunks = [i for i, c in enumerate(apps[0]['Data']['chunkMaterials']) if c['$value'] == a.material]
for x in apps:
    if any(x['Data']['chunkMaterials'][i]['$value'] != a.material for i in screen_chunks):
        raise SystemExit(f'appearance {x["Data"]["name"]["$value"]} uses another material on the screen - drop it or handle it first')

blob = r['renderResourceBlob']['Data']; hdr = blob['header']; buf = base64.b64decode(blob['renderBuffer']['Bytes'])
vb = bytearray(buf[:hdr['vertexBufferSize']]); ib = bytearray(buf[hdr['indexBufferOffset']:hdr['indexBufferOffset'] + hdr['indexBufferSize']])
qs, qo = hdr['quantizationScale'], hdr['quantizationOffset']
QS = np.array([qs['X'], qs['Y'], qs['Z']]); QO = np.array([qo['X'], qo['Y'], qo['Z']])
infos = hdr['renderChunkInfos']

# ---- screens
S = {}; screen_ids = {}
for sname in dict.fromkeys(x for x in [screen_of(1)] + list(assign.values()) if x):   # surface 1's screen = id 1
    k = screen_ids.setdefault(sname, len(screen_ids) + 1)
    sr = json.load(open(os.path.join(SCREENS, sname + '.mesh.json')))['Data']['RootChunk']
    lay = json.load(open(os.path.join(SCREENS, sname + '.layout.json')))
    snames = [c['$value'] for c in sr['appearances'][0]['Data']['chunkMaterials']]
    assert len(snames) == len(lay['quads'])
    S[k] = dict(name=sname, r=sr, layers=lay['quads'][1:], snames=snames,
                sidx={e['name']['$value']: e['index'] for e in sr['materialEntries']})
def base_mat_name(k): return a.material if k == 1 else f'{a.material}_s{k}'
def layer_mat_name(k, li): return f'{a.material}_s{k}_{S[k]["snames"][li + 1]}'

def dec4(raw):
    v = struct.unpack('<I', raw)[0]; n = np.array([((v >> s) & 1023) / 1023 * 2 - 1 for s in (0, 10, 20)]); return n / np.linalg.norm(n)

extra = []          # (chunk info, material name) appended after the original chunks
shifted_uv = set()  # UV bytes already moved into 0..1 (LOD chunks can share them)
report = []
for ci in screen_chunks:
    c = infos[ci]; n = c['numVertices']; off = c['chunkVertices']['byteOffsets']['Elements']
    st = c['chunkVertices']['vertexLayout']['slotStrides']['Elements'][:4]   # stream 0 is 16 bytes on skinned meshes
    assert st[1:] == [4, 8, 8] and st[0] >= 8, f'unexpected vertex layout {st}'
    s0raw = [bytes(vb[off[0] + st[0] * k: off[0] + st[0] * (k + 1)]) for k in range(n)]
    P = np.array([np.frombuffer(x[:8], np.int16)[:3] for x in s0raw]) / 32767.0 * QS + QO
    EXTRA = [x[8:] for x in s0raw]                     # skin indices / weights: copied as they are
    UV = np.frombuffer(bytes(vb[off[1]:off[1] + 4 * n]), np.float16).reshape(n, 2).astype(float)
    NT = [bytes(vb[off[2] + 8 * k: off[2] + 8 * k + 8]) for k in range(n)]
    CU = [bytes(vb[off[3] + 8 * k: off[3] + 8 * k + 8]) for k in range(n)]
    te = c['chunkIndices']['teOffset']
    I = np.frombuffer(bytes(ib[te:te + 2 * c['numIndices']]), np.uint16).reshape(-1, 3)
    parent = list(range(n))
    def f(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for t in I:
        for k in (1, 2): parent[f(int(t[k]))] = f(int(t[0]))
    groups = {}
    for k in range(n): groups.setdefault(f(k), []).append(k)
    surf = []
    for g in groups.values():
        M = np.c_[np.ones(len(g)), UV[g]]; coef, *_ = np.linalg.lstsq(M, P[g], rcond=None); A, Bu, Bv = coef
        surf.append(dict(g=g, A=A, Bu=Bu, Bv=Bv, err=np.abs(M @ coef - P[g]).max(), area=np.linalg.norm(np.cross(Bu, Bv)),
                         tris=[t for t in I if int(t[0]) in g], c=P[g].mean(0)))
    # numbered by size; surfaces of (nearly) equal size are numbered top to bottom, then by x / y, so every LOD
    # numbers them the same way (a niche keeps its screen when the LOD changes)
    surf.sort(key=lambda s: -s['area']); buckets = []
    for sf in surf:
        if buckets and abs(sf['area'] - buckets[-1][0]['area']) <= 0.02 * buckets[-1][0]['area']: buckets[-1].append(sf)
        else: buckets.append([sf])
    surf = [sf for b in buckets for sf in sorted(b, key=lambda q: (-round(float(q['c'][2]), 3), round(float(q['c'][0]), 3), round(float(q['c'][1]), 3)))]
    ids = [screen_ids.get(screen_of(k + 1)) for k in range(len(surf))]   # screen id per surface (None = unchanged)
    split = len(set(ids)) > 1
    if not split and ids[0] is not None and ids[0] != 1:
        raise SystemExit('all surfaces get the same screen: list it first (-s 1=... or -s all=...)')
    pending = {}   # layer material -> quads; quads of one material in this chunk share ONE new chunk (fewer draw calls)
    if split:   # one chunk per SCREEN (not per surface): surfaces showing the same screen share it (fewer draw calls)
        by_sid = {}
        for rank, sf in enumerate(surf, 1): by_sid.setdefault(ids[rank - 1], []).append(sf)
        for gi, (sid, members) in enumerate(by_sid.items()):   # first group holds surface 1 -> keeps the chunk
            sc = c if gi == 0 else copy.deepcopy(c)
            tris = [t for sf in members for t in sf['tris']]
            sc['chunkIndices']['teOffset'] = len(ib); sc['numIndices'] = 3 * len(tris)
            ib += np.array(tris, np.uint16).tobytes()
            if gi > 0: extra.append((sc, base_mat_name(sid) if sid else a.material))
    for rank, s in enumerate(surf, 1):
        g = s['g']; A, Bu, Bv = s['A'], s['Bu'], s['Bv']; N = dec4(NT[g[0]][:4]); sid = ids[rank - 1]
        report.append(f'chunk {ci} (lod {c["lodMask"]}) surface {rank} (z {s["c"][2]:.3f}): {np.linalg.norm(Bu):.3f} x {np.linalg.norm(Bv):.3f} m, '
                      f'uv fit {s["err"]*1000:.2f} mm -> {S[sid]["name"] if sid else "unchanged"}')
        if not sid: continue
        p0, p1, p2 = (P[int(x)] for x in s['tris'][0])
        base_sign = np.sign(np.dot(np.cross(p1 - p0, p2 - p0), N))
        # the texture repeats: a surface mapped to u -1..0 shows the same image as 0..1, so shift the layers there
        uoff = float(np.floor(UV[g][:, 0].min() + 0.01)); voff = float(np.floor(UV[g][:, 1].min() + 0.01))
        if uoff or voff:   # the screen shader clamps UVs: move the surface itself into 0..1 (layers keep their place)
            for k in g:
                addr = off[1] + 4 * k
                if addr in shifted_uv: continue
                shifted_uv.add(addr)
                vb[addr:addr + 4] = np.array([UV[k][0] - uoff, UV[k][1] - voff], np.float16).tobytes()
        for li, (u0, v0, u1, v1, dz, *vs) in enumerate(S[sid]['layers']):
            sv = vs[0] if vs else 1.0   # progress flipbooks show 1/N of their texture
            def pos(u, v): return A + (u + uoff) * Bu + (v + voff) * Bv + N * dz
            ps = [pos(u, v) for u, v in [(u0, v1), (u1, v0), (u1, v1), (u0, v0)]]
            idx = [2, 1, 0, 0, 1, 3]
            if np.sign(np.dot(np.cross(ps[1] - ps[2], ps[0] - ps[2]), N)) != base_sign: idx = [0, 1, 2, 3, 1, 0]
            pending.setdefault(layer_mat_name(sid, li), []).append((ps, idx, sv, NT[g[0]], CU[g[0]], EXTRA[g[0]]))
    for mat, quads in pending.items():
        k4 = 4 * len(quads); s0 = bytearray(); s1 = bytearray(); s2 = bytearray(); s3 = bytearray(); ii = []
        for qn, (ps, idx, sv, nt, cu, ex) in enumerate(quads):
            for p in ps:
                q = np.round((np.array(p) - QO) / QS * 32767)
                assert np.all(np.abs(q) <= 32767), 'layer outside the mesh quantization box'
                s0 += struct.pack('<4h', int(q[0]), int(q[1]), int(q[2]), 32767) + ex
            s1 += np.array([(0.0, sv), (1.0, 0.0), (1.0, sv), (0.0, 0.0)], np.float16).tobytes(); s2 += nt * 4; s3 += cu * 4
            ii += [4 * qn + x for x in idx]
        offs = []
        for stream in (s0, s1, s2, s3):
            while len(vb) % 16: vb.append(0)
            offs.append(len(vb)); vb += stream
        nc = copy.deepcopy(c); nc['numVertices'] = k4; nc['numIndices'] = len(ii)
        nc['chunkVertices']['byteOffsets']['Elements'] = offs + [0]
        nc['chunkIndices']['teOffset'] = len(ib); ib += struct.pack(f'<{len(ii)}H', *ii)
        nc['renderMask'] = 'MCF_RenderInScene'
        extra.append((nc, mat))

ib_off = ((len(vb) + 1023) // 1024) * 1024
blob['renderBuffer']['Bytes'] = base64.b64encode(bytes(vb) + b'\0' * (ib_off - len(vb)) + bytes(ib)).decode()
hdr['vertexBufferSize'] = len(vb); hdr['indexBufferOffset'] = ib_off; hdr['indexBufferSize'] = len(ib)
hdr['renderChunkInfos'] = infos + [nc for nc, _ in extra]

# ---- materials
ti = names.index(a.material); t_entry = r['materialEntries'][ti]
def _handle_ids(o, out):
    if isinstance(o, dict):
        if 'HandleId' in o: out.append(int(o['HandleId']))
        for v in o.values(): _handle_ids(v, out)
    elif isinstance(o, list):
        for v in o: _handle_ids(v, out)
    return out
next_handle = [max(_handle_ids(d, [0])) + 1]
def add_material(name, mat, file, h):
    if PRELOAD:
        pl = r['preloadLocalMaterialInstances']; k = len(pl)
        pl.append({'HandleId': str(next_handle[0]), 'Data': copy.deepcopy(file['RootChunk'])}); next_handle[0] += 1
    else:
        k = len(lb['materials']); lb['materials'].append(mat); files.append(file); hdrs.append(h)
    e = copy.deepcopy(t_entry); e['name'] = cn(name); e['index'] = k; e['isLocalInstance'] = 1; r['materialEntries'].append(e)
for k, sc in S.items():   # k = screen id: 1 = the screen of surface 1 (keeps the existing material)
    sl = sc['r']['localMaterialBuffer']; sf = sl['rawData']['Data']['Files']; sh = sl['rawDataHeaders']; si = sc['sidx']
    b = si[sc['snames'][0]]
    if k == 1:   # the existing screen material becomes screen 1's base
        tidx = t_entry['index']
        for m in ([r['preloadLocalMaterialInstances'][tidx]['Data']] if PRELOAD else [lb['materials'][tidx], files[tidx]['RootChunk']]):
            m['values'] = copy.deepcopy(sl['materials'][b]['values']); m['baseMaterial'] = copy.deepcopy(sl['materials'][b]['baseMaterial'])
    else:
        add_material(base_mat_name(k), copy.deepcopy(sl['materials'][b]), copy.deepcopy(sf[b]), copy.deepcopy(sh[b]))
    for li in range(len(sc['layers'])):
        j = si[sc['snames'][li + 1]]
        add_material(layer_mat_name(k, li), copy.deepcopy(sl['materials'][j]), copy.deepcopy(sf[j]), copy.deepcopy(sh[j]))
for x in apps:
    x['Data']['chunkMaterials'] += [cn(m) for _, m in extra]

json.dump(d, open(a.o, 'w'), indent=1)
print('\n'.join(report))
print(f'{len(extra)} chunks added, {len(r["materialEntries"])} materials, appearances {[x["Data"]["name"]["$value"] for x in apps]}  -> {a.o}')
