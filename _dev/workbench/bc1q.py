"""Small BC1 (DXT1, no alpha) encoder/decoder for screen textures.
Endpoints are picked along each 4x4 block's main colour axis (PCA), then refined once - noticeably better
than plain min/max on coloured text and gradients."""
import numpy as np

def _to565(c):
    c = np.clip(np.round(c), 0, 255).astype(np.int32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)

def _rgb(c):
    r = (c >> 11) & 31; g = (c >> 5) & 63; b = c & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float32)

def encode(img):
    """img: HxWx3 uint8 -> (bytes, rowPitch, size). Pads to a multiple of 4 (min 4x4)."""
    img = np.asarray(img)[..., :3]
    h, w = img.shape[:2]
    ph, pw = max(4, (h + 3) // 4 * 4), max(4, (w + 3) // 4 * 4)
    if (ph, pw) != (h, w):
        img = np.pad(img, ((0, ph - h), (0, pw - w), (0, 0)), mode='edge'); h, w = ph, pw
    bh, bw = h // 4, w // 4
    b = img.reshape(bh, 4, bw, 4, 3).transpose(0, 2, 1, 3, 4).reshape(bh, bw, 16, 3).astype(np.float32)
    mean = b.mean(2, keepdims=True); c = b - mean
    cov = np.einsum('ijkl,ijkm->ijlm', c, c)
    axis = np.ones((bh, bw, 3), np.float32)
    for _ in range(8):  # power iteration
        axis = np.einsum('ijlm,ijm->ijl', cov, axis)
        axis /= np.maximum(np.linalg.norm(axis, axis=-1, keepdims=True), 1e-6)
    proj = np.einsum('ijkl,ijl->ijk', c, axis)
    lo = mean[:, :, 0] + proj.min(2)[..., None] * axis
    hi = mean[:, :, 0] + proj.max(2)[..., None] * axis
    for it in range(2):
        c0 = _to565(hi).astype(np.uint16); c1 = _to565(lo).astype(np.uint16)
        sw = c0 < c1; c0, c1 = np.where(sw, c1, c0), np.where(sw, c0, c1)
        p0, p1 = _rgb(c0), _rgb(c1); eq = (c0 == c1)[..., None]
        p2 = np.where(eq, p0, (2 * p0 + p1) / 3); p3 = np.where(eq, p0, (p0 + 2 * p1) / 3)
        pal = np.stack([p0, p1, p2, p3], 2)
        d = ((b[:, :, :, None, :] - pal[:, :, None, :, :]) ** 2).sum(-1)
        idx = np.where(eq[..., 0][..., None], 0, d.argmin(-1))
        if it == 0:  # least-squares refit of the two endpoints from the chosen indices
            wts = np.array([0, 1, 1 / 3, 2 / 3], np.float32)[idx]   # weight of p1
            a0 = 1 - wts; a1 = wts
            A00 = (a0 * a0).sum(2); A01 = (a0 * a1).sum(2); A11 = (a1 * a1).sum(2)
            B0 = (a0[..., None] * b).sum(2); B1 = (a1[..., None] * b).sum(2)
            det = A00 * A11 - A01 * A01; ok = np.abs(det) > 1e-6
            e0 = np.where(ok[..., None], (B0 * A11[..., None] - B1 * A01[..., None]) / np.where(ok, det, 1)[..., None], np.where(sw[..., None], lo, hi))
            e1 = np.where(ok[..., None], (B1 * A00[..., None] - B0 * A01[..., None]) / np.where(ok, det, 1)[..., None], np.where(sw[..., None], hi, lo))
            hi, lo = e0, e1
    bits = np.zeros((bh, bw), np.uint32)
    for k in range(16): bits |= idx[..., k].astype(np.uint32) << (2 * k)
    out = np.zeros((bh, bw, 8), np.uint8)
    out[..., 0] = c0 & 255; out[..., 1] = c0 >> 8; out[..., 2] = c1 & 255; out[..., 3] = c1 >> 8
    for k in range(4): out[..., 4 + k] = (bits >> (8 * k)) & 255
    return out.tobytes(), bw * 8, bw * 8 * bh

def decode(data, w, h):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    a = np.frombuffer(data[:bw * bh * 8], dtype=np.uint8).reshape(bh, bw, 8)
    c0 = a[..., 0].astype(np.uint16) | (a[..., 1].astype(np.uint16) << 8)
    c1 = a[..., 2].astype(np.uint16) | (a[..., 3].astype(np.uint16) << 8)
    p0, p1 = _rgb(c0), _rgb(c1); gt = (c0 > c1)[..., None]
    p2 = np.where(gt, (2 * p0 + p1) // 3, (p0 + p1) // 2); p3 = np.where(gt, (p0 + 2 * p1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], 2)
    bits = a[..., 4].astype(np.uint32) | (a[..., 5].astype(np.uint32) << 8) | (a[..., 6].astype(np.uint32) << 16) | (a[..., 7].astype(np.uint32) << 24)
    out = np.zeros((bh * 4, bw * 4, 3), np.uint8)
    for py in range(4):
        for px in range(4):
            i = (bits >> (2 * (py * 4 + px))) & 3
            out[py::4, px::4] = np.take_along_axis(pal, i[..., None, None].astype(np.int64).repeat(3, -1), 2)[:, :, 0, :]
    return out[:h, :w]
