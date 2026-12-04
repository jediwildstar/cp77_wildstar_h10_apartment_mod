#!/usr/bin/env python3
"""Screen builder: turns one screen design (image + scroll mask + blink mask) into its own mesh where
EVERY scrolling box scrolls only its own content.

Why: the game's screen shader has only two scroll lanes (red/green) and each lane wraps over ONE strip
of the image. Boxes of the same colour with different edges therefore pull in content from the whole
strip (logos, menus...). Here each box becomes its own small quad, laid just in front of the screen,
showing a cropped copy of that box with a full-range scroll - so each box wraps only over itself.

usage:
  screen_builder.py <kind 4x3|16x9|3x4|2x1|21x9> <image png, relative to source/raw> [options]
    --name N            mesh/appearance name (default: image file name)
    --scroll P          scroll mask png (default: auto <name>_scroll[_mask].png next to it or in masks/ or mask/)
    --blink P           blink mask png  (default: auto <name>_blink[_mask].png)
    Scroll mask colours:  RED    = vertical               GREEN  = horizontal
                          BLUE   = vertical, reversed     YELLOW = horizontal, reversed
                          MAGENTA = progress bar: the painted area fills up (left->right, or bottom->top if the
                          area is taller than wide), holds full, resets. Draw the bar FULL (100%) in the image.
    --progress-cycle LO-HI  seconds per fill cycle, random per bar (default 4-8)
    --progress-frames N     steps per cycle (default 32), --progress-hold F (fraction held full, 0.2),
    --progress-empty N      frames shown empty before it starts filling (default 2)
    --thick-progress-frames N  bars taller than 32 px (batteries, meters) keep full resolution and use N frames
                            (default 8: 1 empty, 6 growing, 1 full)
    --red-dir / --green-dir vertical|horizontal   override the axis (blue follows red, yellow follows green)
    --red-speed LO-HI   random speed range for red/blue boxes     (default 0.06-0.22)
    --green-speed LO-HI random speed range for green/yellow boxes (default 0.12-0.40)
    --blink-speed LO-HI random blink speed range, per blinking spot and per box (default 1.0-3.0)
                        (a single number = same value for all). On a rebuild, boxes/spots that overlap the
                         previous build's ones KEEP their speeds; only new ones get random values.
    --debug             add a "debug_boxes" appearance (parts drawn red) to check placement; off by default
    --reroll            forget the previous speeds (new random set; --seed N picks another set)
    --blink-group PX    black blink areas closer than this are one spot (default 2)
    --force-textures    re-import every texture (default: only new/changed pngs are imported)
    --no-textures       never import textures
    --step F            ScrollStepFactor (default 100 = smooth)
    --base fullcolor|blue|yellow|aquamarine   screen_fluff_*.mi (default fullcolor)
    Blink mask colours:   BLACK = the game's soft blink (fades part way)    RED = conceal blink: the painted area
                          disappears 100% (filled with the background colour around it) and comes back, hard on/off.
                          Built as a flipbook spot (like the progress bars); red inside a scroll box is ignored.
    --conceal-period LO-HI  seconds per visible+hidden cycle, random per spot (default 2.5-6.5)
    --conceal-frames N      frames per cycle (default 2), --conceal-hidden K  of them hidden (default 1 -> 50/50;
                            e.g. 4 / 1 = visible 75%; texture height grows with N)

Cut-outs: a box doesn't have to be a rectangle. Anything inside its bounding rectangle that isn't painted (an L-shape,
a notch) stays still: that part is left out of the scrolling texture and drawn as a static patch in front of it.

Blink: every separate black area of the blink mask (outside the scroll boxes) becomes its own small quad with its
own blink speed, so spots don't blink in sync. Black inside a scroll box blinks with that box (own speed too).

Writes:
  source/raw/jedi/screens/<name>/box<i>.png (+ box<i>_blink.png)  cropped boxes
  source/raw/jedi/screens/<name>/spot<j>.png + spot<j>_blink.png  cropped blinking spots
  _dev/screens/<kind>_<name>.mesh.json                             -> jedi\\screens\\<kind>\\<name>.mesh
  staged xbm jsons (built by build.sh)
"""
import argparse, base64, copy, filecmp, glob, json, math, os, re, struct, sys, zlib
import numpy as np
from PIL import Image, ImageFilter

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(PROJ, 'source', 'raw')
WB = os.path.join(PROJ, '_dev', 'workbench')
OUT_MESH = os.path.join(PROJ, '_dev', 'screens')
sys.path.insert(0, WB)
import import_png  # noqa: E402

COMMON_MASK = 'jedi/screens/_common/scroll_full_red.png'
DERIVED_KINDS = {'2x1': ('16x9', (16 / 9) / 2),       # kind -> (vanilla template, height scale): 2:1 = the 16:9 screen, shorter
                 '21x9': ('16x9', (16 / 9) / (21 / 9))}  # 21:9 ultrawide = the 16:9 screen, same width, shorter
SPOT_Z = 0.0005   # blink spots sit between the screen and the scroll boxes
PROGRESS_Z = 0.00125  # progress bars: in front of the scroll boxes (a bar may sit inside a box's rectangle)
HIDE_Z = 0.00075  # conceal-blink spots (red in the blink mask): in front of soft blink spots, behind the boxes
STATIC_Z = 0.0015 # cut-outs of a box (parts of its rectangle NOT painted) sit in front of the box
Z_OFFSET = 0.001  # metres in front of the screen for the box quads (scaled with the mesh); 1 mm avoids flicker at range


def cn(v): return {"$type": "CName", "$storage": "string", "$value": v}
def tex(k, v): return {"$type": "rRef:ITexture", k: {"DepotPath": {"$type": "ResourcePath", "$storage": "string", "$value": v}, "Flags": "Default"}}
def flt(k, v): return {"$type": "Float", k: float(v)}
def depot(rel_png): return rel_png[:-4].replace('/', '\\') + '.xbm'


def find_png(img_rel, kind):
    d, f = os.path.split(img_rel); stem = f[:-4]
    for c in (f'{d}/{stem}_{kind}_mask.png', f'{d}/masks/{stem}_{kind}_mask.png', f'{d}/{stem}_{kind}.png', f'{d}/masks/{stem}_{kind}.png',
              f'{d}/mask/{stem}_{kind}_mask.png', f'{d}/mask/{stem}_{kind}.png'):
        if os.path.exists(os.path.join(RAW, c)): return c
    return None


def boxes_from_mask(mask_rel, min_px=64):
    """Connected red / green areas -> list of (colour, x0, y0, x1, y1) in pixels (top-down, x1/y1 exclusive)."""
    a = np.asarray(Image.open(os.path.join(RAW, mask_rel)).convert('RGB')).astype(int)
    H, W = a.shape[:2]; out = []
    r, g, b = a[..., 0] > 128, a[..., 1] > 128, a[..., 2] > 128
    for colour, m in (('red', r & ~g & ~b), ('green', g & ~r & ~b), ('blue', b & ~r & ~g), ('yellow', r & g & ~b), ('magenta', r & b & ~g)):
        for x0, y0, x1, y1, n in components(m):
            if n >= min_px: out.append((colour, x0, y0, x1, y1))
    out.sort(key=lambda b: (b[1], b[2]))
    return out, W, H


def components(m):
    """4-connected areas of a bool mask -> [(x0, y0, x1, y1, pixel count)] (x1/y1 exclusive)."""
    H, W = m.shape; lab = np.zeros(m.shape, np.int32); out = []
    for y, x in zip(*np.nonzero(m)):
        if lab[y, x]: continue
        stack = [(y, x)]; lab[y, x] = 1; ys = []; xs = []
        while stack:
            cy, cx = stack.pop(); ys.append(cy); xs.append(cx)
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < H and 0 <= nx < W and m[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = 1; stack.append((ny, nx))
        out.append((min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(ys)))
    return out


def merge_overlaps(rects):
    """Spots whose rectangles overlap would z-fight (same depth, different blink): merge them into one."""
    rects = [tuple(r) for r in rects]; changed = True
    while changed:
        changed = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                p, q = rects[i], rects[j]
                if p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]:
                    rects[i] = (min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])); del rects[j]
                    changed = True; break
            if changed: break
    return sorted(rects, key=lambda b: (b[1], b[0]))


def rects_of(m, min_px=16):
    """Split a bool mask into rectangles (an L-shaped cut-out becomes 2 patches instead of one rectangle that would
    also cover scrolling parts): runs of True per row, merged downwards while the same run continues.
    -> [(x0, y0, x1, y1, pixel count)] (x1/y1 exclusive), tiny pieces dropped."""
    H, W = m.shape; open_ = {}; out = []
    for y in range(H + 1):
        runs = set()
        if y < H:
            idx = np.flatnonzero(np.diff(np.r_[0, m[y].astype(np.int8), 0]))
            runs = {(int(idx[k]), int(idx[k + 1])) for k in range(0, len(idx), 2)}
        for r in [r for r in open_ if r not in runs]:
            y0 = open_.pop(r); out.append((r[0], y0, r[1], y, (r[1] - r[0]) * (y - y0)))
        for r in runs:
            if r not in open_: open_[r] = y
    return sorted([o for o in out if o[4] >= min_px and o[2] - o[0] >= 3 and o[3] - o[1] >= 3], key=lambda o: (o[1], o[0]))


def save_if_changed(im, rel):
    """Write the png only when its pixels changed (keeps the mtime, so unchanged textures aren't re-imported)."""
    p = os.path.join(RAW, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        old = Image.open(p)
        if old.size == im.size and old.mode == im.mode and np.array_equal(np.asarray(old), np.asarray(im)): return
    im.save(p)


def needs_import(rel):
    xbm = os.path.join(PROJ, 'source', 'archive', rel[:-4] + '.xbm')
    return not os.path.exists(xbm) or os.path.getmtime(os.path.join(RAW, rel)) > os.path.getmtime(xbm)


def progress_flipbook(img, magenta_px, any_box, box, N, empty, hold, fh_cap=32):
    """Frames of a bar filling up, stacked bottom (frame 0) to top: red-axis scrolling moves content DOWN, so the
    window walks up the sheet one frame per step and wraps back to frame 0."""
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0
    full = np.asarray(img.convert('RGB').crop(box)).astype(float)
    m = magenta_px[y0:y1, x0:x1]
    W_, H_ = img.size   # empty look: median of the pixels just around the bar (not painted)
    ex0, ey0, ex1, ey1 = max(0, x0 - 4), max(0, y0 - 4), min(W_, x1 + 4), min(H_, y1 + 4)
    ring = np.asarray(img.convert('RGB').crop((ex0, ey0, ex1, ey1))).astype(float)
    rm = np.ones(ring.shape[:2], bool); rm[y0 - ey0:y1 - ey0, x0 - ex0:x1 - ex0] = False
    rm &= ~any_box[ey0:ey1, ex0:ex1]
    bg = np.median(ring[rm], 0) if rm.any() else np.zeros(3)
    empty_img = full.copy(); empty_img[m] = bg
    hold_n = int(round(N * hold)); grow = N - empty - hold_n
    assert grow >= 2, 'not enough frames to grow'
    prog = [0.0] * empty + [(k + 1) / grow for k in range(grow)] + [1.0] * hold_n
    horizontal = w >= h
    tw = min(pot(w), 512); fh = min(pot(h), fh_cap)
    sheet = Image.new('RGB', (tw, fh * N))
    for k, p in enumerate(prog):
        if horizontal: cov = np.clip(p * w - np.arange(w), 0, 1)[None, :]
        else: cov = np.clip(p * h - (h - 1 - np.arange(h)), 0, 1)[:, None]
        A = (cov * m)[..., None]
        f = empty_img * (1 - A) + full * A
        sheet.paste(Image.fromarray(np.clip(f, 0, 255).astype(np.uint8)).resize((tw, fh), Image.LANCZOS), (0, (N - 1 - k) * fh))
    info = f'{"left->right" if horizontal else "bottom->top"}, {N} frames ({empty} empty, {grow} growing, {hold_n} full)'
    return sheet, info


def conceal_flipbook(img, conceal_px, avoid, box, N, hidden):
    """Hard blink: N frames stacked bottom (frame 0) to top; the first N-hidden show the content, the rest show it
    concealed (painted pixels + 1 px around them filled with the median background just around the spot)."""
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0
    full = np.asarray(img.convert('RGB').crop(box)).astype(float)
    m = conceal_px[y0:y1, x0:x1]
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 128   # anti-aliased edges too
    W_, H_ = img.size
    ex0, ey0, ex1, ey1 = max(0, x0 - 4), max(0, y0 - 4), min(W_, x1 + 4), min(H_, y1 + 4)
    ring = np.asarray(img.convert('RGB').crop((ex0, ey0, ex1, ey1))).astype(float)
    rm = ~conceal_px[ey0:ey1, ex0:ex1] & ~avoid[ey0:ey1, ex0:ex1]
    inner = np.zeros(ring.shape[:2], bool); inner[y0 - ey0:y1 - ey0, x0 - ex0:x1 - ex0] = True
    # prefer the ring outside the spot's rectangle; fall back to unpainted pixels inside it
    pick_px = rm & ~inner if (rm & ~inner).any() else rm
    bg = np.median(ring[pick_px], 0) if pick_px.any() else np.zeros(3)
    hid = full.copy(); hid[m] = bg
    tw, fh = pot(w), pot(h)
    sheet = Image.new('RGB', (tw, fh * N))
    for k in range(N):
        f = full if k < N - hidden else hid
        sheet.paste(Image.fromarray(np.clip(f, 0, 255).astype(np.uint8)).resize((tw, fh), Image.LANCZOS), (0, (N - 1 - k) * fh))
    return sheet


def pot(n): return max(16, min(2048, 1 << math.ceil(math.log2(max(1, n)))))


def renumber_handles(d):
    n = [0]
    def walk(o):
        if isinstance(o, dict):
            if 'HandleId' in o: o['HandleId'] = str(n[0]); n[0] += 1
            for v in o.values(): walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['4x3', '16x9', '3x4', '2x1', '21x9']); ap.add_argument('image')
    ap.add_argument('--name'); ap.add_argument('--scroll'); ap.add_argument('--blink')
    ap.add_argument('--red-dir', default='vertical', choices=['vertical', 'horizontal'])
    ap.add_argument('--green-dir', default='horizontal', choices=['vertical', 'horizontal'])
    ap.add_argument('--red-speed', default='0.06-0.22'); ap.add_argument('--green-speed', default='0.12-0.40')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--debug', action='store_true', help='also add a "debug_boxes" appearance (every part drawn red)')
    ap.add_argument('--reroll', action='store_true', help='new random speeds for everything (default: keep previous ones)')
    ap.add_argument('--no-textures', action='store_true'); ap.add_argument('--force-textures', action='store_true')
    ap.add_argument('--blink-group', type=int, default=2)
    ap.add_argument('--progress-cycle', default='4-8'); ap.add_argument('--progress-frames', type=int, default=32)
    ap.add_argument('--progress-hold', type=float, default=0.2); ap.add_argument('--progress-empty', type=int, default=2)
    ap.add_argument('--step', type=float, default=100); ap.add_argument('--blink-speed', default='1.0-3.0')
    ap.add_argument('--base', default='fullcolor')
    ap.add_argument('--conceal-period', default='2.5-6.5'); ap.add_argument('--conceal-frames', type=int, default=2)
    ap.add_argument('--conceal-hidden', type=int, default=1)
    ap.add_argument('--thick-progress-frames', type=int, default=8)
    a = ap.parse_args()
    STICKY = ('step', 'progress_frames', 'progress_hold', 'progress_empty', 'conceal_frames', 'conceal_hidden', 'thick_progress_frames', 'blink_group')

    img_rel = a.image.replace('\\', '/')
    if img_rel.endswith('.xbm'): img_rel = img_rel[:-4] + '.png'
    name = a.name or os.path.basename(img_rel)[:-4]
    # per-screen options given once on the command line (--step, --progress-frames...) are remembered in the layout
    # and reused on later rebuilds unless given again
    _pl = os.path.join(OUT_MESH, f'{a.kind}_{name}.layout.json')
    if os.path.exists(_pl):
        for k, v in (json.load(open(_pl)).get('opts') or {}).items():
            if k in STICKY and getattr(a, k) == ap.get_default(k) and v != ap.get_default(k):
                setattr(a, k, v); print(f'  using remembered --{k.replace("_", "-")} {v}')
    scroll_rel = a.scroll or find_png(img_rel, 'scroll')
    blink_rel = a.blink or find_png(img_rel, 'blink')
    img = Image.open(os.path.join(RAW, img_rel)).convert('RGBA'); W, H = img.size
    blink_img = Image.open(os.path.join(RAW, blink_rel)).convert('RGBA') if blink_rel else None
    if blink_img is not None and blink_img.size != (W, H): blink_img = blink_img.resize((W, H), Image.NEAREST)
    conceal_m = np.zeros((H, W), bool)
    if blink_img is not None:   # RED = conceal blink (own flipbook spots); the rest of the mask = the game's soft blink
        barr = np.asarray(blink_img.convert('RGB')).astype(int)
        conceal_m = (barr[..., 0] >= 128) & (barr[..., 1] < 128) & (barr[..., 2] < 128)
        if conceal_m.any():
            cl = barr.copy(); cl[conceal_m] = 255
            blink_img = Image.fromarray(cl.astype(np.uint8), 'RGB').convert('RGBA')
    if blink_img is not None and np.asarray(blink_img.convert('L')).min() >= 128:
        if not conceal_m.any(): print('  blink mask is all white (nothing blinks) - skipped'); blink_rel = None
        blink_img = None
    boxes = []; any_box = np.zeros((H, W), bool)
    if scroll_rel:
        boxes, mw, mh = boxes_from_mask(scroll_rel)
        sx, sy = W / mw, H / mh
        boxes = [(c, round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy)) for c, x0, y0, x1, y1 in boxes]
        sm = np.asarray(Image.open(os.path.join(RAW, scroll_rel)).convert('RGB').resize((W, H), Image.NEAREST)) > 128
        R_, G_, B_ = sm[..., 0], sm[..., 1], sm[..., 2]
        colour_px = {'red': R_ & ~G_ & ~B_, 'green': G_ & ~R_ & ~B_, 'blue': B_ & ~R_ & ~G_, 'yellow': R_ & G_ & ~B_, 'magenta': R_ & B_ & ~G_}
        any_box = (R_ | G_ | B_) & ~(R_ & G_ & B_)   # white counts as unpainted background, like black
    print(f'{name}: image {W}x{H}, scroll={scroll_rel}, blink={blink_rel}, {len(boxes)} boxes')
    rng = np.random.default_rng(zlib.crc32(name.encode()) + a.seed)
    def pick(rng_str):
        lo, _, hi = str(rng_str).partition('-'); lo = float(lo); hi = float(hi) if hi else lo
        return round(float(rng.uniform(lo, hi)), 3)
    vert_family = ('red', 'blue')
    speeds = [round(1 / pick(a.progress_cycle), 4) if c == 'magenta' else
              pick(a.red_speed if c in vert_family else a.green_speed) * (-1 if c in ('blue', 'yellow') else 1) for c, *_ in boxes]
    dirs = ['progress' if c == 'magenta' else a.red_dir if c in vert_family else a.green_dir for c, *_ in boxes]

    # ---- blinking spots outside the scroll boxes: one quad + own speed each
    spots = []
    if blink_img is not None:
        black = np.asarray(blink_img.convert('L')) < 128
        out_black = black.copy()
        for (_, x0, y0, x1, y1) in boxes: out_black[y0:y1, x0:x1] = False
        grouped = np.asarray(Image.fromarray((out_black * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * a.blink_group + 1))) > 128
        for x0, y0, x1, y1, _ in components(grouped):
            sub = out_black[y0:y1, x0:x1]
            if sub.sum() < 16: continue
            ys, xs = np.nonzero(sub)   # tight box around the real black pixels, 1 px margin
            spots.append((int(max(0, x0 + xs.min() - 1)), int(max(0, y0 + ys.min() - 1)), int(min(W, x0 + xs.max() + 2)), int(min(H, y0 + ys.max() + 2))))
        spots = merge_overlaps(spots)
    box_bspeeds = [pick(a.blink_speed) for _ in boxes]
    spot_bspeeds = [pick(a.blink_speed) for _ in spots]

    # ---- conceal-blink spots (RED in the blink mask): hard on/off flipbooks, own period each
    conceals = []
    NC, HC = a.conceal_frames, a.conceal_hidden
    assert 2 <= NC and 1 <= HC < NC, '--conceal-frames >= 2 and 1 <= --conceal-hidden < frames'
    if conceal_m.any():
        cm = conceal_m.copy(); inside = 0
        for (_, x0, y0, x1, y1) in boxes: inside += int(cm[y0:y1, x0:x1].sum()); cm[y0:y1, x0:x1] = False
        if inside: print(f'  WARNING: {inside} red (conceal) px inside scroll boxes ignored - a scrolling box cannot conceal-blink')
        grouped = np.asarray(Image.fromarray((cm * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * a.blink_group + 1))) > 128
        for x0, y0, x1, y1, _ in components(grouped):
            sub = cm[y0:y1, x0:x1]
            if sub.sum() < 16: continue
            ys, xs = np.nonzero(sub)
            conceals.append((int(max(0, x0 + xs.min() - 2)), int(max(0, y0 + ys.min() - 2)), int(min(W, x0 + xs.max() + 3)), int(min(H, y0 + ys.max() + 3))))
        conceals = merge_overlaps(conceals)
    conceal_periods = [pick(a.conceal_period) for _ in conceals]

    # ---- keep the previous build's speeds for boxes / spots that are still (mostly) in the same place
    prev_path = os.path.join(OUT_MESH, f'{a.kind}_{name}.layout.json')
    if os.path.exists(prev_path) and not a.reroll:
        prev = json.load(open(prev_path))
        def iou(p, q):
            ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
            inter = ix * iy; u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - inter
            return inter / u if u else 0
        pb = prev.get('boxes', []); used = set()
        pdirs = prev.get('dirs') or [('vertical' if q[0] in ('red', 'blue') else 'horizontal') for q in pb]
        for i, (c, *r) in enumerate(boxes):   # match on the actual scroll axis (a repaint red->green with the same axis keeps it)
            best = max(((iou(r, q[1:]), k) for k, q in enumerate(pb) if k not in used and pdirs[k] == dirs[i]), default=(0, None))
            if best[0] >= 0.3 and 'speeds' in prev:
                k = best[1]; used.add(k)
                speeds[i] = round(abs(prev['speeds'][k]) * (-1 if c in ('blue', 'yellow') else 1), 3)
                if 'box_blink_speeds' in prev: box_bspeeds[i] = prev['box_blink_speeds'][k]
                print(f'  box{i + 1}: kept previous speed {speeds[i]} (matches old box{k + 1})')
            else: print(f'  box{i + 1}: NEW, random speed {speeds[i]}')
        ps = prev.get('spots', []); used = set()
        for j, r in enumerate(spots):
            best = max(((iou(r, q), k) for k, q in enumerate(ps) if k not in used), default=(0, None))
            if best[0] >= 0.3 and 'spot_blink_speeds' in prev:
                used.add(best[1]); spot_bspeeds[j] = prev['spot_blink_speeds'][best[1]]
            else: print(f'  spot{j + 1}: NEW, random blink speed {spot_bspeeds[j]}')
        pc = prev.get('conceals', []); used = set()
        for j, r in enumerate(conceals):
            best = max(((iou(r, q), k) for k, q in enumerate(pc) if k not in used), default=(0, None))
            if best[0] >= 0.3 and 'conceal_periods' in prev:
                used.add(best[1]); conceal_periods[j] = prev['conceal_periods'][best[1]]
            else: print(f'  hide{j + 1}: NEW, random period {conceal_periods[j]} s')

    # ---- textures to import
    base_rel = img_rel      # same picture as another built screen (e.g. an alternative set of masks)? reuse its texture
    for lp in sorted(glob.glob(os.path.join(OUT_MESH, '*.layout.json'))):
        other = json.load(open(lp)).get('image')
        if other and other != img_rel and os.path.exists(os.path.join(RAW, other)) and \
                filecmp.cmp(os.path.join(RAW, other), os.path.join(RAW, img_rel), shallow=False):
            base_rel = other; print(f'  base image identical to {other} - reusing its texture'); break
    to_import = [base_rel]  # the full blink mask isn't used any more: spots and boxes carry their own crops
    common = os.path.join(RAW, COMMON_MASK)
    if not os.path.exists(common):
        os.makedirs(os.path.dirname(common), exist_ok=True)
        Image.new('RGBA', (16, 16), (255, 0, 0, 255)).save(common)
    to_import.append(COMMON_MASK)
    box_tex = []; statics = []   # statics: (box index, x0, y0, x1, y1, rel, brel)
    vspans = {}                  # box index -> fraction of its texture shown at once (progress flipbooks)
    progress_n = {}              # box index -> frames of its progress flipbook
    for i, (colour, x0, y0, x1, y1) in enumerate(boxes, 1):
        w, h = x1 - x0, y1 - y0; tw, th = pot(w), pot(h)
        rel = f'jedi/screens/{name}/box{i}.png'
        if colour == 'magenta':
            if h <= 32:   # thin bar: up to 32 frames of <= 32 px
                fh_cap = 32; N = a.progress_frames
                empty = a.progress_empty; hold = a.progress_hold
            else:         # thick / tall bar (battery, meter): keep its resolution (<= 128 px, tall ones <= 256 px per
                          # frame) and use fewer frames (--thick-progress-frames, default 8: 1 empty, 6 growing, 1 full)
                fh_cap = 256 if h > w else 128; N = a.thick_progress_frames
                empty = 1; hold = 1 / N
            sheet, info = progress_flipbook(img, colour_px['magenta'], any_box, (x0, y0, x1, y1), N, empty, hold, fh_cap)
            save_if_changed(sheet, rel); to_import.append(rel); box_tex.append((rel, None)); vspans[i] = 1 / N; progress_n[i] = N
            print(f'  box{i} {colour:6s} px x{x0}-{x1} y{y0}-{y1}  ->  {sheet.size[0]}x{sheet.size[1]} flipbook, {info}, '
                  f'cycle {1 / speeds[i - 1]:.2f} s')
            continue
        crop = np.asarray(img.crop((x0, y0, x1, y1))).copy()
        holes = ~colour_px[colour][y0:y1, x0:x1] & ~any_box[y0:y1, x0:x1]   # unpainted parts of the rectangle
        if holes.sum() >= 16:
            # scrolling texture: fill the cut-out along the scroll direction (row / column median) so it doesn't carry
            # the still content around; the cut-out itself is drawn by a static patch in front
            horiz = dirs[i - 1] == 'horizontal'
            for k in range(crop.shape[0] if horiz else crop.shape[1]):
                line_holes = holes[k] if horiz else holes[:, k]
                if not line_holes.any(): continue
                line = crop[k] if horiz else crop[:, k]
                keep = line[~line_holes]
                fill = np.median(keep, 0) if len(keep) else np.median(crop[~holes], 0)
                line[line_holes] = fill.astype(crop.dtype)
            for n, (hx0, hy0, hx1, hy1, cnt) in enumerate(rects_of(holes), 1):
                ax0, ay0, ax1, ay1 = x0 + hx0, y0 + hy0, x0 + hx1, y0 + hy1
                srel = f'jedi/screens/{name}/box{i}_still{n}.png'; sbrel = None
                stw, sth = pot(ax1 - ax0), pot(ay1 - ay0)
                save_if_changed(img.crop((ax0, ay0, ax1, ay1)).resize((stw, sth), Image.LANCZOS), srel); to_import.append(srel)
                if blink_img is not None:
                    sb = blink_img.crop((ax0, ay0, ax1, ay1))
                    if np.asarray(sb.convert('L')).min() < 128:
                        sbrel = f'jedi/screens/{name}/box{i}_still{n}_blink.png'
                        save_if_changed(sb.resize((stw, sth), Image.NEAREST), sbrel); to_import.append(sbrel)
                statics.append((i, int(ax0), int(ay0), int(ax1), int(ay1), srel, sbrel))
                print(f'  box{i} cut-out {n}: x{ax0}-{ax1} y{ay0}-{ay1} stays still')
        save_if_changed(Image.fromarray(crop).resize((tw, th), Image.LANCZOS), rel)
        brel = None
        if blink_img is not None:
            bcrop = blink_img.crop((x0, y0, x1, y1))
            if np.asarray(bcrop.convert('L')).min() < 128:   # only boxes that actually blink get a blink mask
                brel = f'jedi/screens/{name}/box{i}_blink.png'
                save_if_changed(bcrop.resize((tw, th), Image.NEAREST), brel)
                to_import.append(brel)
        to_import.append(rel); box_tex.append((rel, brel))
        print(f'  box{i} {colour:6s} px x{x0}-{x1} y{y0}-{y1}  ->  {tw}x{th} texture, {dirs[i-1]} speed {speeds[i-1]}, blink {box_bspeeds[i-1] if brel else "no"}')
    spot_tex = []
    for j, (x0, y0, x1, y1) in enumerate(spots, 1):
        tw, th = pot(x1 - x0), pot(y1 - y0)
        rel = f'jedi/screens/{name}/spot{j}.png'; brel = f'jedi/screens/{name}/spot{j}_blink.png'
        save_if_changed(img.crop((x0, y0, x1, y1)).resize((tw, th), Image.LANCZOS), rel)
        save_if_changed(blink_img.crop((x0, y0, x1, y1)).resize((tw, th), Image.NEAREST), brel)
        to_import += [rel, brel]; spot_tex.append((rel, brel))
        print(f'  spot{j} blink px x{x0}-{x1} y{y0}-{y1}  ->  {tw}x{th} texture, blink speed {spot_bspeeds[j-1]}')
    hide_tex = []
    for j, rect in enumerate(conceals, 1):
        rel = f'jedi/screens/{name}/hide{j}.png'
        sheet = conceal_flipbook(img, conceal_m, any_box, rect, NC, HC)
        save_if_changed(sheet, rel); to_import.append(rel); hide_tex.append(rel)
        x0, y0, x1, y1 = rect
        print(f'  hide{j} conceal px x{x0}-{x1} y{y0}-{y1}  ->  {sheet.size[0]}x{sheet.size[1]} flipbook ({NC - HC} visible / {HC} hidden), '
              f'period {conceal_periods[j - 1]} s')
    # outputs of an earlier build this one no longer uses (fewer spots/boxes): move them out of source/raw and
    # source/archive into _dev/_stale/<name>/ so they aren't packed into the mod (moved, never deleted)
    mine = {os.path.basename(x)[:-4] for x in to_import if x.startswith(f'jedi/screens/{name}/')}
    for root, ext in ((os.path.join(RAW, 'jedi', 'screens', name), '.png'),
                      (os.path.join(PROJ, 'source', 'archive', 'jedi', 'screens', name), '.xbm')):
        if not os.path.isdir(root): continue
        for fn in sorted(os.listdir(root)):
            if not fn.endswith(ext) or fn[:-len(ext)] in mine: continue
            dst = os.path.join(PROJ, '_dev', '_stale', name); os.makedirs(dst, exist_ok=True)
            target = os.path.join(dst, fn)
            n = 1
            while os.path.exists(target): target = os.path.join(dst, f'{fn}.{n}'); n += 1
            os.rename(os.path.join(root, fn), target)
            print(f'  stale output moved to _dev/_stale/{name}/{os.path.basename(target)}')
    for rel in to_import:
        if a.no_textures: continue
        if a.force_textures or needs_import(rel): import_png.convert(rel)
        else: print(f'  (unchanged, not re-imported) {rel}')

    # ---- mesh from the vanilla screen
    template_kind, height_scale = DERIVED_KINDS.get(a.kind, (a.kind, 1.0))
    d = json.load(open(os.path.join(WB, 'vanilla', f'{template_kind}.mesh.json')))
    r = d['Data']['RootChunk']
    d['Header']['ArchiveFileName'] = f'jedi\\screens\\{a.kind}\\{name}.mesh'
    blob = r['renderResourceBlob']['Data']; hdr = blob['header']; buf = base64.b64decode(blob['renderBuffer']['Bytes'])
    tmpl_chunk = hdr['renderChunkInfos'][0]
    assert tmpl_chunk['numVertices'] == 4 and len(hdr['renderChunkInfos']) == 1, 'template must be a single quad'
    off = tmpl_chunk['chunkVertices']['byteOffsets']['Elements']
    qs, qo = hdr['quantizationScale'], hdr['quantizationOffset']
    P = np.frombuffer(buf[off[0]:off[0] + 32], np.int16).reshape(4, 4)[:, :3] / 32767.0 * np.array([qs['X'], qs['Y'], qs['Z']]) + np.array([qo['X'], qo['Y'], qo['Z']])
    UV = np.frombuffer(buf[off[1]:off[1] + 16], np.float16).reshape(4, 2).astype(float)
    nt = buf[off[2]:off[2] + 8]; cu = buf[off[3]:off[3] + 8]
    n_raw = struct.unpack('<I', nt[:4])[0]
    normal = np.array([((n_raw >> s) & 1023) / 1023 * 2 - 1 for s in (0, 10, 20)]); normal /= np.linalg.norm(normal)
    # affine map  position = A + u*Bu + v*Bv   (u,v = texture coordinates as stored)
    M = np.c_[np.ones(4), UV]; coef, *_ = np.linalg.lstsq(M, P, rcond=None); A, Bu, Bv = coef
    if height_scale != 1.0:   # derived kind: same width, other height (kept centred)
        A = A + Bv * (1 - height_scale) / 2; Bv = Bv * height_scale
    def pos(u, v, dz=0.0): return A + u * Bu + v * Bv + normal * dz

    # quads: (u0,v0,u1,v1 in image space, uv coords of the quad's own texture, depth offset)
    quads = [(0.0, 0.0, 1.0, 1.0, 0.0)]
    for (colour, x0, y0, x1, y1) in boxes:
        quads.append((x0 / W, 1 - y1 / H, x1 / W, 1 - y0 / H, PROGRESS_Z if colour == 'magenta' else Z_OFFSET)
                     + ((vspans[len(quads)],) if len(quads) in vspans else ()))
    for (x0, y0, x1, y1) in spots:
        quads.append((x0 / W, 1 - y1 / H, x1 / W, 1 - y0 / H, SPOT_Z))
    for (x0, y0, x1, y1) in conceals:   # flipbooks: one frame (1/N of the texture) at a time
        quads.append((x0 / W, 1 - y1 / H, x1 / W, 1 - y0 / H, HIDE_Z, 1 / NC))
    for (_, x0, y0, x1, y1, _, _) in statics:
        quads.append((x0 / W, 1 - y1 / H, x1 / W, 1 - y0 / H, STATIC_Z))
    # vertex order like the vanilla quad: (u0,v1) (u1,v0) (u1,v1) (u0,v0) ; indices 2,1,0,0,1,3
    allpos = []; alluv = []
    for i, (u0, v0, u1, v1, dz, *vs) in enumerate(quads):
        corners = [(u0, v1), (u1, v0), (u1, v1), (u0, v0)]
        allpos.append([pos(u, v, dz) for u, v in corners])
        sv = vs[0] if vs else 1.0   # progress flipbooks show one frame (1/N of the texture height) at a time
        if i == 0: alluv.append([(u, v) for u, v in corners])
        else: alluv.append([(0.0, sv), (1.0, 0.0), (1.0, sv), (0.0, 0.0)])
    pts = np.array(allpos).reshape(-1, 3)
    lo, hi = pts.min(0), pts.max(0); center = (lo + hi) / 2; half = np.maximum((hi - lo) / 2, 1e-4)
    vb = bytearray(); ib = bytearray(); infos = []
    for k, (ps, uvs) in enumerate(zip(allpos, alluv)):
        base_off = len(vb)
        s0 = bytearray()
        for p in ps:
            q = np.clip(np.round((np.array(p) - center) / half * 32767), -32767, 32767).astype(np.int16)
            s0 += struct.pack('<4h', int(q[0]), int(q[1]), int(q[2]), 32767)
        s1 = np.array(uvs, np.float16).tobytes()
        s2 = bytes(nt) * 4; s3 = bytes(cu) * 4
        vb += s0 + s1 + s2 + s3                      # 32 + 16 + 32 + 32 = 112, all 16-aligned
        ib += struct.pack('<6H', 2, 1, 0, 0, 1, 3)
        c = copy.deepcopy(tmpl_chunk)
        c['chunkVertices']['byteOffsets']['Elements'] = [base_off, base_off + 32, base_off + 48, base_off + 80, 0]
        c['chunkIndices']['teOffset'] = k * 12
        if k > 0: c['renderMask'] = 'MCF_RenderInScene'   # box layers: no shadow casting
        infos.append(c)
    ib_off = ((len(vb) + 1023) // 1024) * 1024
    blob['renderBuffer']['Bytes'] = base64.b64encode(bytes(vb) + b'\0' * (ib_off - len(vb)) + bytes(ib)).decode()
    hdr['renderChunkInfos'] = infos
    hdr['vertexBufferSize'] = len(vb); hdr['indexBufferOffset'] = ib_off; hdr['indexBufferSize'] = len(ib)
    for ax, i in (('X', 0), ('Y', 1), ('Z', 2)):
        hdr['quantizationScale'][ax] = float(half[i]); hdr['quantizationOffset'][ax] = float(center[i])
        r['boundingBox']['Min'][ax] = float(lo[i]); r['boundingBox']['Max'][ax] = float(hi[i])

    # ---- materials: one per quad
    lb = r['localMaterialBuffer']; files = lb['rawData']['Data']['Files']; hdrs = lb['rawDataHeaders']
    t_mat, t_file, t_hdr, t_entry = copy.deepcopy(lb['materials'][1]), copy.deepcopy(files[1]), copy.deepcopy(hdrs[1]), copy.deepcopy(r['materialEntries'][1])
    base_mi = f'base\\materials\\screen\\screen_fluff_{a.base}.mi'
    mats = []
    common_vals = [flt('ImageScale', 1.0)]   # no zoom: the box quads must line up with the base image
    blink_vals = lambda b, sp: [tex('BlinkingMaskTexture', depot(b)), flt('BlinkingSpeed', sp)] if b else []
    mats.append(('screen_base', [tex('ParalaxTexture', depot(base_rel))] + common_vals))
    for i, ((colour, *_), (rel, brel)) in enumerate(zip(boxes, box_tex), 1):
        sp = speeds[i - 1]
        vals = [tex('ParalaxTexture', depot(rel)), tex('ScrollMaskTexture', depot(COMMON_MASK)),
                flt('ScrollVerticalOrHorizontal', 1 if dirs[i - 1] == 'horizontal' else 0)]
        # progress flipbook: vertical scroll that jumps exactly one frame per step (offset = floor(t*speed*step)/step)
        step = progress_n.get(i, a.progress_frames) if dirs[i - 1] == 'progress' else a.step
        for lane in ('1', '2'):   # both lanes identical: works whichever lane the red channel drives
            vals += [flt('ScrollMaskStartPoint' + lane, 0), flt('ScrollMaskHeight' + lane, 1),
                     flt('ScrollSpeed' + lane, sp), flt('ScrollStepFactor' + lane, step)]
        mats.append((f'box_{i}', vals + common_vals + blink_vals(brel, box_bspeeds[i - 1])))
    for j, (rel, brel) in enumerate(spot_tex, 1):
        mats.append((f'blink_{j}', [tex('ParalaxTexture', depot(rel))] + common_vals + blink_vals(brel, spot_bspeeds[j - 1])))
    for j, rel in enumerate(hide_tex, 1):   # hard blink = vertical flipbook scroll, one frame per step, cycle = period
        vals = [tex('ParalaxTexture', depot(rel)), tex('ScrollMaskTexture', depot(COMMON_MASK)), flt('ScrollVerticalOrHorizontal', 0)]
        for lane in ('1', '2'):
            vals += [flt('ScrollMaskStartPoint' + lane, 0), flt('ScrollMaskHeight' + lane, 1),
                     flt('ScrollSpeed' + lane, round(1 / conceal_periods[j - 1], 4)), flt('ScrollStepFactor' + lane, NC)]
        mats.append((f'hide_{j}', vals + common_vals))
    for (i, *_, rel, brel) in statics:
        mats.append((os.path.basename(rel)[:-4], [tex('ParalaxTexture', depot(rel))] + common_vals + blink_vals(brel, box_bspeeds[i - 1])))
    lb['materials'] = []; files.clear(); hdrs.clear(); r['materialEntries'] = []
    for i, (mname, vals) in enumerate(mats):
        m = copy.deepcopy(t_mat); m['baseMaterial']['DepotPath']['$value'] = base_mi; m['values'] = vals; lb['materials'].append(m)
        f = copy.deepcopy(t_file); f['RootChunk']['baseMaterial']['DepotPath']['$value'] = base_mi; f['RootChunk']['values'] = copy.deepcopy(vals); files.append(f)
        hdrs.append(copy.deepcopy(t_hdr))
        e = copy.deepcopy(t_entry); e['name'] = cn(mname); e['index'] = i; e['isLocalInstance'] = 1; r['materialEntries'].append(e)
    r['externalMaterials'] = []; r['preloadExternalMaterials'] = []; r['localMaterialInstances'] = []; r['preloadLocalMaterialInstances'] = []
    # debug materials: each box drawn as a flat red rectangle, to check where the box parts sit
    n_real = len(mats)
    for i in (range(1, n_real) if a.debug else []):
        dm = (f'{mats[i][0]}_debug', [tex('ParalaxTexture', depot(COMMON_MASK)), flt('ImageScale', 1.0)])
        k = len(lb['materials'])
        m = copy.deepcopy(t_mat); m['baseMaterial']['DepotPath']['$value'] = base_mi; m['values'] = dm[1]; lb['materials'].append(m)
        f = copy.deepcopy(t_file); f['RootChunk']['baseMaterial']['DepotPath']['$value'] = base_mi; f['RootChunk']['values'] = copy.deepcopy(dm[1]); files.append(f)
        hdrs.append(copy.deepcopy(t_hdr))
        e = copy.deepcopy(t_entry); e['name'] = cn(dm[0]); e['index'] = k; e['isLocalInstance'] = 1; r['materialEntries'].append(e)
    app = copy.deepcopy(r['appearances'][0]); app['Data']['name'] = cn('default')
    app['Data']['chunkMaterials'] = [cn(m[0]) for m in mats]
    dbg = copy.deepcopy(r['appearances'][0]); dbg['Data']['name'] = cn('debug_boxes')
    dbg['Data']['chunkMaterials'] = [cn('screen_base')] + [cn(f'{mats[i][0]}_debug') for i in range(1, n_real)]
    r['appearances'] = [app, dbg] if a.debug else [app]
    renumber_handles(d)
    os.makedirs(OUT_MESH, exist_ok=True)
    out = os.path.join(OUT_MESH, f'{a.kind}_{name}.mesh.json'); json.dump(d, open(out, 'w'), indent=1)
    layout = json.dumps({'name': name, 'kind': a.kind, 'image': img_rel, 'scroll': scroll_rel, 'blink': blink_rel, 'boxes': boxes,
               'quads': quads, 'speeds': speeds, 'dirs': dirs,
               'box_blink_speeds': box_bspeeds, 'spots': spots, 'spot_blink_speeds': spot_bspeeds,
               'conceals': conceals, 'conceal_periods': conceal_periods, 'conceal_frames': NC, 'conceal_hidden': HC,
               'opts': {k: getattr(a, k) for k in STICKY if getattr(a, k) != ap.get_default(k)},
               'still': [st[:5] for st in statics]}, indent=1)
    open(out.replace('.mesh.json', '.layout.json'), 'w').write(layout)
    print(f'  mesh: jedi\\screens\\{a.kind}\\{name}.mesh  ({len(quads)} parts)')


if __name__ == '__main__':
    main()
