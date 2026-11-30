"""Hug (clean) -> freeze on the head-on-shoulder moment + tape stop + punch-in
-> red X falls under the heads while the screen cracks in from the edges (heads stay clear)
-> DANG -> glass shatters on the beat drop -> training, sealed with a green check."""
import sys, subprocess, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC, ASSETS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS, SR = 720, 1280, 30, 44100

# ---- timeline (output frame indices @30fps) ----
FREEZE = 404            # hug plays clean 0..403 (ends on her head on his shoulder)
ZOOM_N = 10             # punch-in on the heads
FALL = 18               # X falls + cracks creep in from the edges
IMPACT = FREEZE + ZOOM_N + FALL   # 432: DANG
HOLD = 22               # cracked, grey freeze
CUT = IMPACT + HOLD     # 454: beat drop -> glass shatters -> training
SHATTER = 18
CHECK_IN = CUT + 14     # green check draws once the shards are gone
CHECK_DRAW, CHECK_OUT = 6, CUT + 44
C1_SRC = range(434, 456)  # pushup shot after the original fade-in (fade compensated)
C1_LEN = 32             # stretched so the drop lands on the cut
C2_START = 456          # rest of the training: untouched
A0 = 15.2 - C1_LEN / FPS  # source audio time at the cut (drop) = 14.1333

# ---- screen-space layout of the freeze (zoom 1.12 about PIVOT) ----
PIVOT = np.array([600.0, 560.0]); ZMAX = 1.12
HEADS_C, HEADS_R = np.array([480.0, 574.0]), np.array([265.0, 185.0])  # keep-clear ellipse
XC = np.array([430.0, 980.0]); X_BODY_PX = 440   # X crosses out the embrace, below the heads
C = XC                                            # crack impact point

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

def in_heads(p, margin=0.0):
    d = (np.asarray(p) - HEADS_C) / (HEADS_R + margin)
    return (d ** 2).sum(-1) < 1

# ---------- decode all source frames (bt709-correct) ----------
raw = run(["ffmpeg", "-v", "error", "-i", SRC, "-vf",
           "scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
           "-f", "rawvideo", "-"], capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
N = len(frames)

# ---------- C1: undo the fade-in, then smooth slow-mo ----------
ref = frames[441:445].astype(np.float32).mean()
c1 = []
for i in C1_SRC:
    f = frames[i].astype(np.float32)
    gn = ref / f.mean() if f.mean() < ref * 0.97 else 1.0
    c1.append(np.clip(f * gn, 0, 255).astype(np.uint8))
c1 = np.stack(c1)
factor = (C1_LEN - 1) / (len(c1) - 1)
mi = run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
          "-r", str(FPS), "-i", "-", "-vf",
          f"setpts={factor}*PTS,minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,format=rgb24",
          "-frames:v", str(C1_LEN), "-f", "rawvideo", "-"],
         input=c1.tobytes(), capture_output=True).stdout
c1s = np.frombuffer(mi, np.uint8).reshape(-1, H, W, 3)
if len(c1s) < C1_LEN:
    c1s = np.concatenate([c1s, np.repeat(c1s[-1:], C1_LEN - len(c1s), 0)])

# ---------- overlay helpers ----------
def place(patch_img, cx, cy):
    """Premultiplied RGBA float layer with patch centred at (cx, cy)."""
    layer = np.zeros((H, W, 4), np.float32)
    pw, ph = patch_img.size
    x0, y0 = int(round(cx - pw / 2)), int(round(cy - ph / 2))
    if x0 + pw <= 0 or y0 + ph <= 0 or x0 >= W or y0 >= H:
        return layer
    xi = np.asarray(patch_img).astype(np.float32) / 255
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(W, x0 + pw), min(H, y0 + ph)
    patch = xi[sy0:sy0 + ey - max(0, y0), sx0:sx0 + ex - max(0, x0)]
    a = patch[..., 3:4]
    layer[max(0, y0):ey, max(0, x0):ex, :3] = patch[..., :3] * a
    layer[max(0, y0):ey, max(0, x0):ex, 3:] = a
    return layer

def over(bg_u8, layer):
    bg = bg_u8.astype(np.float32) / 255
    return (np.clip(layer[..., :3] + bg * (1 - layer[..., 3:]), 0, 1) * 255 + 0.5).astype(np.uint8)

X = Image.open(f"{ASSETS}/red_x.png").convert("RGBA")
X_SIDE = X.width * (X_BODY_PX / (X.width * 600 / 792))
def x_layer(scale, cx, cy):
    side = max(2, int(round(X_SIDE * scale)))
    return place(X.resize((side, side), Image.BICUBIC), cx, cy)

Y_START, S_START = -400.0, 1.30
def with_falling_x(bg, k):              # k = 0..FALL-1, gravity ease, 12-sample motion blur
    acc = np.zeros((H, W, 4), np.float32)
    for s in range(12):
        tau = (k + 0.5 * s / 11) / FALL
        p = tau ** 2
        acc += x_layer(S_START + (1 - S_START) * p, XC[0], Y_START + (XC[1] - Y_START) * p)
    return over(bg, acc / 12)

# green check (same visual language as the X)
def check_patch(progress, size=250, ss=4):
    S = size * ss; pad = int(S * 0.2); Wd = int(S * 1.0) + 2 * pad
    rel = np.array([(-0.40, 0.04), (-0.12, 0.32), (0.42, -0.28)])
    pts = Wd / 2 + rel * S
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); L = seg.sum() * progress
    mask = Image.new("L", (Wd, Wd), 0); d = ImageDraw.Draw(mask)
    w = int(S * 0.17); r = w // 2
    drawn = [pts[0]]
    for k in range(2):
        if L <= 0: break
        part = min(1.0, L / seg[k]); q = pts[k] + (pts[k + 1] - pts[k]) * part
        d.line([tuple(pts[k]), tuple(q)], fill=255, width=w); drawn.append(q); L -= seg[k]
    for q in drawn:
        d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
    gy = np.linspace(0, 1, Wd)[:, None, None]
    rgb = (np.array([60, 214, 110]) * (1 - gy) + np.array([20, 160, 72]) * gy).repeat(Wd, 1).astype(np.uint8)
    ck = Image.fromarray(rgb, "RGB").convert("RGBA"); ck.putalpha(mask)
    sh = Image.new("RGBA", (Wd, Wd), (0, 0, 0, 0))
    sh.putalpha(mask.filter(ImageFilter.GaussianBlur(S * 0.03)).point(lambda v: int(v * 0.55)))
    out = Image.new("RGBA", (Wd, Wd), (0, 0, 0, 0))
    out.alpha_composite(sh, (0, int(S * 0.02))); out.alpha_composite(ck)
    return out.resize((Wd // ss, Wd // ss), Image.LANCZOS)
CHECK_C = (360, 272)                    # in the empty sky above the athlete

def check_layer(f):
    k = f - CHECK_IN
    if k < 0 or f >= CHECK_OUT + 6: return None
    prog = min(1.0, (k + 1) / CHECK_DRAW) ** 0.7
    pop = 1 + 0.08 * np.sin(np.pi * np.clip((k - CHECK_DRAW + 1) / 4, 0, 1))
    alpha = 1 - np.clip((f - CHECK_OUT) / 6, 0, 1)
    pt = check_patch(prog)
    if pop != 1: pt = pt.resize((int(pt.width * pop), int(pt.height * pop)), Image.BICUBIC)
    lay = place(pt, *CHECK_C)
    return lay * alpha

# ======================= glass crack geometry (screen space, heads kept clear) =======================
g = np.random.default_rng(11)
NR = 13
RADII = [0, 45, 100, 180, 290, 430, 620, 850, 1450]
NJ = len(RADII)
theta = np.sort(np.mod(np.arange(NR) / NR * 2 * np.pi + g.uniform(0, 2 * np.pi)
                       + g.uniform(-0.17, 0.17, NR), 2 * np.pi))
def dirv(a):
    return np.array([np.cos(a), np.sin(a)])
V = np.zeros((NR, NJ, 2))
for i in range(NR):
    for j in range(NJ):
        jit = 0.12 if j <= 2 else 0.22
        V[i, j] = C if j == 0 else C + RADII[j] * (1 + g.uniform(-jit, jit)) * dirv(theta[i] + g.uniform(-0.06, 0.06))

def jag(p0, p1, step=28.0, amp=3.5):
    v = p1 - p0; L = np.linalg.norm(v); n = max(1, int(L / step))
    perp = np.array([-v[1], v[0]]) / (L + 1e-9)
    mids = [p0 + v * t + perp * g.normal(0, amp) for t in np.linspace(0, 1, n + 1)[1:-1]]
    return np.array([p0, *mids, p1])

ray_seg = [[jag(V[i, j], V[i, j + 1]) for j in range(NJ - 1)] for i in range(NR)]
ring_seg = [[None] + [jag(V[i, j], V[(i + 1) % NR, j], step=20, amp=3.0) for j in range(1, NJ)] for i in range(NR)]

cells = []                                         # glass shards = web cells
for i in range(NR):
    i2 = (i + 1) % NR
    for j in range(NJ - 1):
        parts = [ray_seg[i][j], ring_seg[i][j + 1][1:], ray_seg[i2][j][::-1][1:]]
        if j > 0: parts.append(ring_seg[i][j][::-1][1:-1])
        cells.append(np.concatenate(parts))
cm = Image.new("I", (W, H), 0); dcm = ImageDraw.Draw(cm)
for ci, poly in enumerate(cells):
    dcm.polygon([tuple(p) for p in poly], fill=ci + 1)
cellmap = np.asarray(cm, np.int32) - 1
cellmap[cellmap < 0] = 0

def plen(pts):
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])

def cut_at(pts, cum, s):
    if s <= 0: return pts[:1]
    if s >= cum[-1]: return pts
    k = int(np.searchsorted(cum, s))
    a = (s - cum[k - 1]) / (cum[k] - cum[k - 1] + 1e-9)
    return np.vstack([pts[:k], pts[k - 1] + (pts[k] - pts[k - 1]) * a])

def first_hit(pts, cum, margin=8.0):
    """Arc length where the polyline first enters the heads ellipse (None if never)."""
    fine = np.arange(0, cum[-1], 3.0)
    xy = np.stack([np.interp(fine, cum, pts[:, 0]), np.interp(fine, cum, pts[:, 1])], -1)
    hit = np.nonzero(in_heads(xy, margin))[0]
    return None if len(hit) == 0 else max(0.0, fine[hit[0]] - 6)

def inside(p):
    return 0 <= p[0] <= W and 0 <= p[1] <= H

FALL0 = IMPACT - FALL
rays = []
for i in range(NR):
    full = np.vstack([ray_seg[i][0]] + [s[1:] for s in ray_seg[i][1:]])   # centre -> outer
    pts = full[::-1]; cum = plen(pts)                                       # outer -> centre
    sb = cum[next(k for k in range(len(pts)) if inside(pts[k]))]
    stop = first_hit(pts, cum)                      # crack from the edge stops short of the heads
    inner = None
    if stop is not None:                            # piece from the impact up to the heads, at impact
        ic = plen(full); s_in = first_hit(full, ic)
        if s_in and s_in > 20:
            inner = cut_at(full, ic, s_in)
    rays.append(dict(pts=pts, cum=cum, sb=sb, S=cum[-1] if stop is None else stop, blocked=stop is not None,
                     inner=inner, start=FALL0 + int(g.integers(0, 8)), w=g.uniform(0.9, 1.4)))

def ray_tip(r, f):
    if f >= IMPACT: return r["S"]
    gp = np.clip((f - r["start"]) / (IMPACT - r["start"]), 0, 1)
    if gp <= 0: return 0.0
    full_len = r["cum"][-1]
    return min(r["S"], r["sb"] + (full_len - r["sb"]) * 0.86 * gp ** 1.35)

branches = []
for r in rays:
    if r["S"] - r["sb"] < 140: continue
    for _ in range(int(g.integers(2, 5))):
        sbr = g.uniform(r["sb"] + 20, r["S"] - 90)
        p = cut_at(r["pts"], r["cum"], sbr)[-1]
        k = min(max(int(np.searchsorted(r["cum"], sbr)), 1), len(r["pts"]) - 1)
        dv = r["pts"][k] - r["pts"][k - 1]; dv /= np.linalg.norm(dv) + 1e-9
        a = np.deg2rad(g.uniform(25, 65)) * g.choice([-1, 1])
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ dv
        bp = jag(p, p + rot * g.uniform(25, 95), step=14, amp=2.5)
        if in_heads(bp, 8).any(): continue
        appear = next((f for f in range(FALL0, IMPACT) if ray_tip(r, f) >= sbr), IMPACT)
        branches.append(dict(pts=bp, cum=plen(bp), appear=appear))

RING_P = {1: 1.0, 2: 0.85, 3: 0.6, 4: 0.4, 5: 0.28, 6: 0.18, 7: 0.14}
rings = []
for i in range(NR):
    for j in range(1, NJ - 1):
        seg = ring_seg[i][j]
        if in_heads(seg, 10).any(): continue
        if g.random() < RING_P[j]: appear = IMPACT
        elif g.random() < 0.3: appear = int(g.integers(IMPACT + 5, CUT - 2))
        else: continue
        rings.append(dict(pts=seg, cum=plen(seg), appear=appear))

micro = [jag(p, p + g.uniform(10, 34) * dirv(g.uniform(0, 2 * np.pi)), step=8, amp=2.0)
         for p in (C + g.normal(0, 30, 2) for _ in range(16))]

def crack_lines(f):
    lines = []
    for r in rays:
        tip = ray_tip(r, f)
        if tip > r["sb"]:
            lines.append((cut_at(r["pts"], r["cum"], tip), r["w"]))
        if f >= IMPACT and r["inner"] is not None:
            ic = plen(r["inner"]); frac = np.clip((f - IMPACT + 1) / 3, 0, 1)
            lines.append((cut_at(r["inner"], ic, ic[-1] * frac), r["w"]))
    for b in branches:
        if f >= b["appear"]:
            frac = 1.0 if f >= IMPACT else np.clip((f - b["appear"] + 1) / 3, 0, 1)
            lines.append((cut_at(b["pts"], b["cum"], b["cum"][-1] * frac), 0.65))
    if f >= IMPACT:
        for rg in rings:
            if f >= rg["appear"]:
                frac = np.clip((f - rg["appear"] + 1) / 4, 0, 1)
                lines.append((cut_at(rg["pts"], rg["cum"], rg["cum"][-1] * frac), 0.85))
        lines += [(m, 0.6) for m in micro]
    return lines

SS = 2
def crack_masks(lines, boost=1.0):
    size = (W * SS, H * SS)
    sh, core, glow = (Image.new("L", size, 0) for _ in range(3))
    ds, dc, dg = ImageDraw.Draw(sh), ImageDraw.Draw(core), ImageDraw.Draw(glow)
    for pts, w in lines:
        P = [(float(x) * SS, float(y) * SS) for x, y in pts]
        if len(P) < 2: continue
        ds.line([(x + 2.5, y + 2.5) for x, y in P], fill=170, width=max(2, int(4 * w)))
        dg.line(P, fill=255, width=max(3, int(8 * w)))
        dc.line(P, fill=250, width=max(2, int(round(3 * w))), joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(5)); sh = sh.filter(ImageFilter.GaussianBlur(1.2))
    a_sh = np.asarray(sh.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_c = np.asarray(core.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_g = np.clip(np.asarray(glow.resize((W, H), Image.LANCZOS), np.float32) / 255 * 0.33 * boost, 0, 1)
    return a_sh, 1 - (1 - a_c) * (1 - a_g)

def apply_cracks(img, masks):
    a_sh, a_w = masks
    f = img.astype(np.float32) * (1 - 0.55 * a_sh[..., None])
    return np.clip(f * (1 - a_w[..., None]) + 255 * a_w[..., None] + 0.5, 0, 255).astype(np.uint8)

# ======================= freeze frames =======================
PADP = 60
def padded(img_u8):
    return Image.fromarray(np.pad(img_u8, ((PADP, PADP), (PADP, PADP), (0, 0))))
freeze_rgb = frames[FREEZE - 1]
lum = freeze_rgb.astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
freeze_col = padded(freeze_rgb)
freeze_grey = padded(np.stack([np.clip(lum * 0.72 + 4, 0, 255).astype(np.uint8)] * 3, -1))

def zoomed(img, z, dx=0.0, dy=0.0):
    l = PIVOT[0] - PIVOT[0] / z - dx / z + PADP; t = PIVOT[1] - PIVOT[1] / z - dy / z + PADP
    return np.asarray(img.resize((W, H), Image.LANCZOS, box=(l, t, l + W / z, t + H / z)))

def zoom_at(k):                          # k = frames since FREEZE
    return 1 + (ZMAX - 1) * (1 - (1 - min(1.0, (k + 1) / ZOOM_N)) ** 3)

rs = np.random.default_rng(3)
shake = [(rs.uniform(-1, 1), rs.uniform(-1, 1)) for _ in range(HOLD)]

def hold_frame(k):
    t = k / FPS
    amp = 16 * np.exp(-k / 2.6)
    dx, dy = shake[k][0] * amp, shake[k][1] * amp
    bg = zoomed(freeze_grey, ZMAX, dx, dy)
    sc = 1 - 0.13 * np.cos(2 * np.pi * t / 0.17) * np.exp(-t / 0.075)
    img = over(bg, x_layer(sc, XC[0] + dx, XC[1] + dy))
    boost = {0: 2.0, 1: 1.5, 2: 1.2}.get(k, 1.0)
    return apply_cracks(img, crack_masks(crack_lines(IMPACT + k), boost))

# ======================= shatter =======================
def make_shards(tex):
    out = []
    for ci in range(len(cells)):
        m = cellmap == ci
        ys, xs = np.nonzero(m)
        if len(ys) < 4: continue
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sm = m[y0:y1, x0:x1]; pm = np.pad(sm, 1)
        er = pm[1:-1, 1:-1] & pm[:-2, 1:-1] & pm[2:, 1:-1] & pm[1:-1, :-2] & pm[1:-1, 2:]
        rgb = tex[y0:y1, x0:x1].astype(np.float32); edge = sm & ~er
        rgb[edge] = rgb[edge] * 0.45 + 255 * 0.55
        rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), (sm * 255).astype(np.uint8)])
        cen = np.array([(x0 + x1) / 2, (y0 + y1) / 2]); dv = cen - C; dist = np.linalg.norm(dv)
        u = dv / dist if dist > 1 else dirv(g.uniform(0, 2 * np.pi))
        out.append(dict(img=Image.fromarray(rgba, "RGBA"), x0=x0, y0=y0, cen=cen, delay=0.05 * dist / 900,
                        v=u * g.uniform(260, 680) + np.array([g.uniform(-60, 60), g.uniform(-300, -60)]),
                        om=g.uniform(-340, 340), tum=g.uniform(5, 13), zr=g.uniform(0.3, 1.0),
                        fade=g.uniform(0.16, 0.28)))
    return sorted(out, key=lambda s: s["zr"])

GRAV = 2800.0
def shatter_frame(bg, shards, s):
    t = (s + 0.5) / FPS
    canvas = Image.fromarray(bg)
    for sh in shards:
        tt = t - sh["delay"]; img = sh["img"]
        if tt <= 0:
            canvas.paste(img, (int(sh["x0"]), int(sh["y0"])), img); continue
        alpha = 1 - np.clip((tt - sh["fade"]) / 0.2, 0, 1)
        if alpha <= 0: continue
        c = abs(np.cos(sh["tum"] * tt)); sc = 1 + sh["zr"] * tt
        im = img.resize((max(1, int(img.width * sc * (0.3 + 0.7 * c))), max(1, int(img.height * sc))), Image.BILINEAR)
        arr = np.asarray(im).astype(np.float32)
        arr[..., :3] *= 0.65 + 0.35 * c; arr[..., 3] *= alpha
        im = Image.fromarray(arr.astype(np.uint8), "RGBA").rotate(sh["om"] * tt, Image.BICUBIC, expand=True)
        pos = sh["cen"] + sh["v"] * tt + np.array([0, 0.5 * GRAV * tt * tt])
        canvas.paste(im, (int(pos[0] - im.width / 2), int(pos[1] - im.height / 2)), im)
    return np.asarray(canvas)

# ---------- write video ----------
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                        "-colorspace", "bt709", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-color_range", "tv",
                        f"{OUT}/video_only.mp4"], stdin=subprocess.PIPE)
count = 0
def put(f):
    global count
    lay = check_layer(count)
    if lay is not None: f = over(f, lay)
    enc.stdin.write(np.ascontiguousarray(f).tobytes()); count += 1

for i in range(FREEZE):                          # 1. hug, nothing on top
    put(frames[i])
for k in range(ZOOM_N):                          # 2. freeze + punch-in on the heads
    put(zoomed(freeze_col, zoom_at(k)))
for k in range(FALL):                            # 3. X falls, cracks creep in from the edges
    f = FALL0 + k
    put(apply_cracks(with_falling_x(zoomed(freeze_col, ZMAX), k), crack_masks(crack_lines(f))))
last = None
for k in range(HOLD):                            # 4. DANG: grey, cracked
    last = hold_frame(k); put(last)
shards = make_shards(last)
for s, f in enumerate(c1s):                      # 5. drop: glass shatters, training behind
    put(shatter_frame(f, shards, s) if s < SHATTER else f)
for i in range(C2_START, N):
    put(frames[i])
enc.stdin.close(); enc.wait()
total = count / FPS
print("video frames", count, "dur", round(total, 3), "shards", len(shards))

# ---------- audio ----------
def read_wav(p):
    with wave.open(p) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return a.reshape(-1, w.getnchannels()).T

src_a = np.frombuffer(run(["ffmpeg", "-v", "error", "-i", SRC, "-vn", "-ac", "2", "-ar", str(SR),
                           "-f", "f32le", "-"], capture_output=True).stdout, np.float32).reshape(-1, 2).T
n_out = int(round(total * SR))
mix = np.zeros((2, n_out), np.float32)

def ramp(n, up=True):
    r = np.linspace(0, 1, n, dtype=np.float32)
    return r if up else r[::-1]

def add(sig, t0, gain_db=0.0):
    i0 = int(round(t0 * SR)); i1 = min(n_out, i0 + sig.shape[1])
    mix[:, i0:i1] += sig[:, :i1 - i0] * 10 ** (gain_db / 20)

t_frz, t_imp, t_cut = FREEZE / FPS, IMPACT / FPS, CUT / FPS
nA = int(round(t_frz * SR))
mix[:, :nA] += src_a[:, :nA]
# tape stop: the romance music winds down to silence
T = 0.45
tt = np.arange(int(T * SR)) / SR
pos = (t_frz + tt - tt ** 2 / (2 * T)) * SR
idx = np.arange(src_a.shape[1])
ts = np.array([np.interp(pos, idx, src_a[c]) for c in range(2)])
ts *= np.clip((T - tt) / 0.18, 0, 1)
mix[:, nA:nA + ts.shape[1]] += ts
# training music from the drop
s0 = int(round(A0 * SR)); c = src_a[:, s0:].copy()
c[:, :int(0.010 * SR)] *= ramp(int(0.010 * SR))
iC = int(round(t_cut * SR)); c = c[:, :n_out - iC]
fo = int(0.6 * SR); c[:, -fo:] *= ramp(fo, False)
mix[:, iC:iC + c.shape[1]] += c

whoosh = read_wav(f"{ASSETS}/whoosh.wav")
add(whoosh, t_imp - whoosh.shape[1] / SR)
add(read_wav(f"{ASSETS}/dang.wav"), t_imp, -5)
add(read_wav(f"{ASSETS}/crunch.wav"), t_imp, -9)
add(read_wav(f"{ASSETS}/shatter.wav"), t_cut, -5)
add(read_wav(f"{ASSETS}/correct.wav"), CHECK_IN / FPS, -4)

tr = np.random.default_rng(5)
def tick(amp):
    L = int(0.05 * SR); t2 = np.arange(L) / SR
    s = np.diff(tr.standard_normal(L), prepend=0) * np.exp(-t2 / tr.uniform(0.003, 0.010))
    s += 0.6 * np.sin(2 * np.pi * tr.uniform(2800, 6500) * t2) * np.exp(-t2 / tr.uniform(0.008, 0.025))
    s = s / np.abs(s).max() * amp; p = tr.uniform(0.25, 0.75)
    return np.array([s * np.cos(p * np.pi / 2), s * np.sin(p * np.pi / 2)]) * 1.41
ticks = [(r["start"] + 1) / FPS for r in rays]
ticks += [b["appear"] / FPS for b in branches if b["appear"] < IMPACT]
ticks += [(FALL0 + FALL * np.sqrt(tr.uniform())) / FPS for _ in range(8)]
for tk in ticks:
    prog = np.clip((tk - FALL0 / FPS) / (FALL / FPS), 0, 1)
    add(tick(0.06 + 0.16 * prog ** 1.5), tk)
for rg in rings:
    if rg["appear"] > IMPACT: add(tick(0.10), rg["appear"] / FPS)

with wave.open(f"{OUT}/audio.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1).T * 32767).astype("<i2").tobytes())

run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/video_only.mp4", "-i", f"{OUT}/audio.wav",
     "-af", "alimiter=limit=0.708:level=false:latency=true", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
     "-shortest", "-movflags", "+faststart", f"{OUT}/montaj.mp4"])
print("done", round(total, 3))
