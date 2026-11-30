"""Hug -> screen cracks in from the edges while the red X falls -> DANG, glass fully cracked
-> the frame shatters (with the X) on the beat drop, revealing the training part."""
import sys, subprocess, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC, ASSETS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS, SR = 720, 1280, 30, 44100

# ---- timeline (frame indices @30fps) ----
IMPACT = 404            # X lands (DANG); hug plays 0..403
FALL = 24               # X falls + cracks creep in from the edges during the last 24 hug frames
HOLD = 28               # cracked freeze + X (0.933 s)
CUT = IMPACT + HOLD     # 432: beat drop -> glass shatters, training revealed behind
SHATTER = 18            # shard flight duration in frames
C1_SRC = range(434, 456)  # pushup shot after the original fade-in (fade compensated)
C1_LEN = 32             # stretched to 32 frames so the drop lands on the cut
C2_START = 456          # 2nd training shot onward: untouched
A0 = 15.2 - C1_LEN / FPS  # source audio time at the cut (drop) = 14.1333

CX, CY = W / 2, H * 0.5
C = np.array([CX, CY])

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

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

# ---------- red X ----------
X = Image.open(f"{ASSETS}/red_x.png").convert("RGBA")
BODY = 600 / 792
X_BODY_PX = 520

def x_layer(scale, cx, cy, dx=0, dy=0):
    side = max(2, int(round(X.width * (X_BODY_PX / (X.width * BODY)) * scale)))
    layer = np.zeros((H, W, 4), np.float32)
    x0, y0 = int(round(cx + dx - side / 2)), int(round(cy + dy - side / 2))
    if x0 + side <= 0 or y0 + side <= 0 or x0 >= W or y0 >= H:
        return layer
    xi = np.asarray(X.resize((side, side), Image.BICUBIC)).astype(np.float32) / 255
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(W, x0 + side), min(H, y0 + side)
    patch = xi[sy0:sy0 + ey - max(0, y0), sx0:sx0 + ex - max(0, x0)]
    a = patch[..., 3:4]
    layer[max(0, y0):ey, max(0, x0):ex, :3] = patch[..., :3] * a
    layer[max(0, y0):ey, max(0, x0):ex, 3:] = a
    return layer

def over(bg_u8, layer):
    bg = bg_u8.astype(np.float32) / 255
    out = layer[..., :3] + bg * (1 - layer[..., 3:])
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)

Y_START, S_START = -400.0, 1.30
def fall_state(tau):                    # gravity: slow start, slams in at the end
    p = tau ** 2.0
    return CY + (Y_START - CY) * (1 - p), S_START + (1 - S_START) * p

def with_falling_x(bg, k):              # k = 0..FALL-1, motion blur with 12 sub-samples
    acc = np.zeros((H, W, 4), np.float32)
    subs = 12
    for s in range(subs):
        cy, sc = fall_state((k + 0.5 * s / (subs - 1)) / FALL)
        acc += x_layer(sc, CX, cy)
    return over(bg, acc / subs)

# ======================= glass crack geometry =======================
g = np.random.default_rng(11)
NR = 13                                          # radial cracks
RADII = [0, 45, 100, 180, 290, 430, 620, 950]    # concentric rings (web)
NJ = len(RADII)
theta = np.sort(np.mod(np.arange(NR) / NR * 2 * np.pi + g.uniform(0, 2 * np.pi)
                       + g.uniform(-0.17, 0.17, NR), 2 * np.pi))
def dirv(a):
    return np.array([np.cos(a), np.sin(a)])
V = np.zeros((NR, NJ, 2))
for i in range(NR):
    for j in range(NJ):
        jit = 0.12 if j <= 2 else 0.22               # outer web more irregular
        V[i, j] = C if j == 0 else C + RADII[j] * (1 + g.uniform(-jit, jit)) * dirv(theta[i] + g.uniform(-0.06, 0.06))

def jag(p0, p1, step=28.0, amp=3.5):
    v = p1 - p0; L = np.linalg.norm(v); n = max(1, int(L / step))
    perp = np.array([-v[1], v[0]]) / (L + 1e-9)
    mids = [p0 + v * t + perp * g.normal(0, amp) for t in np.linspace(0, 1, n + 1)[1:-1]]
    return np.array([p0, *mids, p1])

ray_seg = [[jag(V[i, j], V[i, j + 1]) for j in range(NJ - 1)] for i in range(NR)]
# web cracks between radial cracks: jagged near-straight chords (real glass), not circles
ring_seg = [[None] + [jag(V[i, j], V[(i + 1) % NR, j], step=20, amp=3.0) for j in range(1, NJ)] for i in range(NR)]

cells, cell_j = [], []                            # glass shards = web cells
for i in range(NR):
    i2 = (i + 1) % NR
    for j in range(NJ - 1):
        parts = [ray_seg[i][j], ring_seg[i][j + 1][1:], ray_seg[i2][j][::-1][1:]]
        if j > 0:
            parts.append(ring_seg[i][j][::-1][1:-1])
        cells.append(np.concatenate(parts)); cell_j.append(j)
cm = Image.new("I", (W, H), 0)
dcm = ImageDraw.Draw(cm)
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

def inside(p):
    return 0 <= p[0] <= W and 0 <= p[1] <= H

# radial cracks creep from the screen edges toward the landing point
rays = []
for i in range(NR):
    full = np.vstack([ray_seg[i][0]] + [s[1:] for s in ray_seg[i][1:]])
    pts = full[::-1]                               # outer -> centre
    cum = plen(pts)
    sb = cum[next(k for k in range(len(pts)) if inside(pts[k]))]
    rays.append(dict(pts=pts, cum=cum, sb=sb, S=cum[-1],
                     start=IMPACT - FALL + int(g.integers(0, 11)), w=g.uniform(0.9, 1.4)))

def ray_tip(r, f):
    if f >= IMPACT: return r["S"]
    gp = np.clip((f - r["start"]) / (IMPACT - r["start"]), 0, 1)
    return 0.0 if gp <= 0 else r["sb"] + (r["S"] - r["sb"]) * 0.86 * gp ** 1.35

branches = []
for r in rays:
    for _ in range(int(g.integers(2, 5))):
        sbr = g.uniform(r["sb"] + 20, r["S"] - 90)
        p = cut_at(r["pts"], r["cum"], sbr)[-1]
        k = min(max(int(np.searchsorted(r["cum"], sbr)), 1), len(r["pts"]) - 1)
        dv = r["pts"][k] - r["pts"][k - 1]; dv /= np.linalg.norm(dv) + 1e-9
        a = np.deg2rad(g.uniform(25, 65)) * g.choice([-1, 1])
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ dv
        bp = jag(p, p + rot * g.uniform(25, 95), step=14, amp=2.5)
        appear = next((f for f in range(IMPACT - FALL, IMPACT) if ray_tip(r, f) >= sbr), IMPACT)
        branches.append(dict(pts=bp, cum=plen(bp), appear=appear))

RING_P = {1: 1.0, 2: 0.85, 3: 0.6, 4: 0.4, 5: 0.28, 6: 0.18}
rings = []
for i in range(NR):
    for j in range(1, NJ - 1):
        seg = ring_seg[i][j]
        if g.random() < RING_P[j]:
            appear = IMPACT
        elif g.random() < 0.3:
            appear = int(g.integers(IMPACT + 5, CUT - 2))   # keeps creeping during the hold
        else:
            continue
        rings.append(dict(pts=seg, cum=plen(seg), appear=appear))

micro = [jag(p, p + g.uniform(10, 34) * dirv(g.uniform(0, 2 * np.pi)), step=8, amp=2.0)
         for p in (C + g.normal(0, 30, 2) for _ in range(16))]

def crack_lines(f):
    lines = []
    for r in rays:
        tip = ray_tip(r, f)
        if tip > r["sb"]:
            lines.append((cut_at(r["pts"], r["cum"], tip), r["w"]))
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
    glow = glow.filter(ImageFilter.GaussianBlur(5))
    sh = sh.filter(ImageFilter.GaussianBlur(1.2))
    a_sh = np.asarray(sh.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_c = np.asarray(core.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_g = np.clip(np.asarray(glow.resize((W, H), Image.LANCZOS), np.float32) / 255 * 0.33 * boost, 0, 1)
    return a_sh, 1 - (1 - a_c) * (1 - a_g)

def apply_cracks(img, masks):
    a_sh, a_w = masks
    f = img.astype(np.float32) * (1 - 0.55 * a_sh[..., None])
    f = f * (1 - a_w[..., None]) + 255 * a_w[..., None]
    return np.clip(f + 0.5, 0, 255).astype(np.uint8)

# per-shard refraction once the glass is broken (tiny offsets + brightness)
nc = len(cells)
cj = np.array(cell_j)
mag = np.where(cj <= 2, 3.0, 1.8)
cdx, cdy = g.uniform(-1, 1, nc) * mag, g.uniform(-1, 1, nc) * mag
cgain = g.uniform(0.93, 1.07, nc).astype(np.float32)
yy, xx = np.mgrid[0:H, 0:W]
RSY = np.clip(yy - np.round(cdy[cellmap]).astype(int), 0, H - 1)
RSX = np.clip(xx - np.round(cdx[cellmap]).astype(int), 0, W - 1)
RGAIN = cgain[cellmap][..., None]
def refract(img):
    return np.clip(img[RSY, RSX].astype(np.float32) * RGAIN, 0, 255).astype(np.uint8)

# ======================= frames =======================
freeze_src = frames[IMPACT - 1].astype(np.float32)
lum = freeze_src @ np.array([0.2126, 0.7152, 0.0722], np.float32)
grey_img = Image.fromarray(np.stack([np.clip(lum * 0.72 + 4, 0, 255).astype(np.uint8)] * 3, -1))
rs = np.random.default_rng(3)
shake = [(rs.uniform(-1, 1), rs.uniform(-1, 1)) for _ in range(HOLD)]

def hold_frame(k):
    t = k / FPS
    zoom = 1.06 + 0.035 * (k / (HOLD - 1))
    amp = 16 * np.exp(-k / 2.6)
    dx, dy = shake[k][0] * amp, shake[k][1] * amp
    zw, zh = int(W * zoom), int(H * zoom)
    big = grey_img.resize((zw, zh), Image.LANCZOS)
    lx, ly = int((zw - W) / 2 - dx), int((zh - H) / 2 - dy)
    bg = np.asarray(big.crop((lx, ly, lx + W, ly + H)))
    sc = 1 - 0.13 * np.cos(2 * np.pi * t / 0.17) * np.exp(-t / 0.075)
    img = refract(over(bg, x_layer(sc, CX, CY, dx, dy)))
    boost = {0: 2.0, 1: 1.5, 2: 1.2}.get(k, 1.0)
    return apply_cracks(img, crack_masks(crack_lines(IMPACT + k), boost))

# shards (texture = last hold frame)
def make_shards(tex):
    out = []
    for ci in range(nc):
        m = cellmap == ci
        ys, xs = np.nonzero(m)
        if len(ys) < 4: continue
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sm = m[y0:y1, x0:x1]
        pm = np.pad(sm, 1)
        er = pm[1:-1, 1:-1] & pm[:-2, 1:-1] & pm[2:, 1:-1] & pm[1:-1, :-2] & pm[1:-1, 2:]
        rgb = tex[y0:y1, x0:x1].astype(np.float32)
        edge = sm & ~er
        rgb[edge] = rgb[edge] * 0.45 + 255 * 0.55          # glinting glass edge
        rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), (sm * 255).astype(np.uint8)])
        cen = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        dv = cen - C; dist = np.linalg.norm(dv)
        u = dv / dist if dist > 1 else dirv(g.uniform(0, 2 * np.pi))
        out.append(dict(img=Image.fromarray(rgba, "RGBA"), x0=x0, y0=y0, cen=cen,
                        delay=0.05 * dist / 700,
                        v=u * g.uniform(260, 680) + np.array([g.uniform(-60, 60), g.uniform(-300, -60)]),
                        om=g.uniform(-340, 340), tum=g.uniform(5, 13), zr=g.uniform(0.3, 1.0),
                        fade=g.uniform(0.16, 0.28)))
    return sorted(out, key=lambda s: s["zr"])               # fastest-to-camera drawn last

GRAV = 2800.0
def shatter_frame(bg, shards, s):
    t = (s + 0.5) / FPS
    canvas = Image.fromarray(bg)
    for sh in shards:
        tt = t - sh["delay"]
        img = sh["img"]
        if tt <= 0:
            canvas.paste(img, (int(sh["x0"]), int(sh["y0"])), img)
            continue
        alpha = 1 - np.clip((tt - sh["fade"]) / 0.2, 0, 1)
        if alpha <= 0: continue
        c = abs(np.cos(sh["tum"] * tt))
        sc = 1 + sh["zr"] * tt
        w = max(1, int(img.width * sc * (0.3 + 0.7 * c))); h = max(1, int(img.height * sc))
        im = img.resize((w, h), Image.BILINEAR)
        arr = np.asarray(im).astype(np.float32)
        arr[..., :3] *= 0.65 + 0.35 * c                    # darker when tumbling edge-on
        arr[..., 3] *= alpha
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
    enc.stdin.write(np.ascontiguousarray(f).tobytes()); count += 1

for i in range(IMPACT):                         # A: hug; X falls + cracks creep in at the end
    k = i - (IMPACT - FALL)
    if k < 0:
        put(frames[i]); continue
    put(apply_cracks(with_falling_x(frames[i], k), crack_masks(crack_lines(i))))
last = None
for k in range(HOLD):                           # B: DANG, cracked freeze + X
    last = hold_frame(k); put(last)
shards = make_shards(last)
for s, f in enumerate(c1s):                     # C1: glass shatters on the drop, training behind
    put(shatter_frame(f, shards, s) if s < SHATTER else f)
for i in range(C2_START, N):                    # C2: rest of training, untouched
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
t_imp, t_cut = IMPACT / FPS, CUT / FPS

def ramp(n, up=True):
    r = np.linspace(0, 1, n, dtype=np.float32)
    return r if up else r[::-1]

def add(sig, t0, gain_db=0.0):
    i0 = int(round(t0 * SR)); i1 = min(n_out, i0 + sig.shape[1])
    mix[:, i0:i1] += sig[:, :i1 - i0] * 10 ** (gain_db / 20)

nA = int(round(t_imp * SR))
a = src_a[:, :nA].copy(); a[:, -int(0.012 * SR):] *= ramp(int(0.012 * SR), False)
mix[:, :nA] += a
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

# crack ticks synced to the cracks appearing
tr = np.random.default_rng(5)
def tick(amp):
    L = int(0.05 * SR); tt = np.arange(L) / SR
    s = np.diff(tr.standard_normal(L), prepend=0) * np.exp(-tt / tr.uniform(0.003, 0.010))
    s += 0.6 * np.sin(2 * np.pi * tr.uniform(2800, 6500) * tt) * np.exp(-tt / tr.uniform(0.008, 0.025))
    s = s / np.abs(s).max() * amp
    p = tr.uniform(0.25, 0.75)
    return np.array([s * np.cos(p * np.pi / 2), s * np.sin(p * np.pi / 2)]) * 1.41
f0 = IMPACT - FALL
ticks = [(r["start"] + 1) / FPS for r in rays]
ticks += [b["appear"] / FPS for b in branches if b["appear"] < IMPACT]
ticks += [(f0 + FALL * np.sqrt(tr.uniform())) / FPS for _ in range(10)]
for tk in ticks:
    prog = np.clip((tk - f0 / FPS) / (FALL / FPS), 0, 1)
    add(tick(0.10 + 0.20 * prog ** 1.5), tk)
for rg in rings:
    if rg["appear"] > IMPACT:
        add(tick(0.12), rg["appear"] / FPS)

with wave.open(f"{OUT}/audio.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1).T * 32767).astype("<i2").tobytes())

run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/video_only.mp4", "-i", f"{OUT}/audio.wav",
     "-af", "alimiter=limit=0.79:level=false:latency=true", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
     "-shortest", "-movflags", "+faststart", f"{OUT}/montaj.mp4"])
print("done", round(total, 3))
