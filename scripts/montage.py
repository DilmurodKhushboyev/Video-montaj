"""Scenario:
  * hug plays normally; a small red X blinks in the top-left corner from the very start
  * the whole screen slowly cracks from that corner during the hug
  * once her head is laid fully on his shoulder the glass is fully cracked and shatters
    exactly on the beat drop (original music untouched), revealing the training part
  * in training, a green check blinks in the X's place, on the beat."""
import sys, subprocess, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC, ASSETS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS, SR = 720, 1280, 30, 44100

# ---- timeline (output frame indices @30fps) ----
CUT = 424               # hug plays 0..423 (her head laid fully on his shoulder) -> shatter on the drop
CRACK_START = 15        # first chip next to the X (0.5 s)
CRACK_FULL = 420        # glass fully cracked (14.0 s), as her head comes to rest
X_STEADY = 405          # X stops blinking and stays lit while she lays her head down
SHATTER = 18
C1_SRC = range(434, 456)  # pushup shot after the original fade-in (fade compensated)
C1_LEN = 32
C2_START = 456
A0 = 15.2 - C1_LEN / FPS  # source audio at the cut = 14.1333 (beat drop)
OFFSET = round(A0 * FPS) - CUT            # source frame = output frame + OFFSET in training (0)
TRAIN_END = 729 - OFFSET                  # source 24.3 s: footage ends (black tail)
BEAT = 25                                 # training music: kick every 0.8333 s = 25 frames
CHECK_FIRST = CUT + BEAT                  # first check on the 2nd kick, after the shards
ICON_C = np.array([100.0, 82.0])          # top-left corner, inside the black bar
O = ICON_C                                # cracks start from the X

def in_heads(p, margin=0.0):
    """No keep-clear zone: the whole screen cracks."""
    return np.zeros(np.asarray(p).shape[:-1], bool)

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

# ---------- decode all source frames (bt709-correct) ----------
raw = run(["ffmpeg", "-v", "error", "-i", SRC, "-vf",
           "scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
           "-f", "rawvideo", "-"], capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
N = len(frames)

# ---------- hug: the original fades to black from 13.53 s, and her head goes fully down during
# that fade, so undo the fade on those frames (per-frame measured brightness, content rows only)
hug_ref = frames[398:404].astype(np.float32).mean()
def hug_frame(i):
    f = frames[i]
    if i < 407: return f
    a = f.astype(np.float32).mean() / hug_ref
    out = f.copy()
    out[160:1120] = np.clip(f[160:1120].astype(np.float32) / a, 0, 255).astype(np.uint8)
    return out

# ---------- C1: undo the original fade-in, then smooth slow-mo ----------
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

def with_glow(patch, color, radius, strength, pad=24):
    p = Image.new("RGBA", (patch.width + 2 * pad, patch.height + 2 * pad), (0, 0, 0, 0))
    p.alpha_composite(patch, (pad, pad))
    gl = Image.new("RGBA", p.size, color + (0,))
    gl.putalpha(p.split()[3].filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(min(255, v * strength))))
    out = Image.new("RGBA", p.size, (0, 0, 0, 0))
    out.alpha_composite(gl); out.alpha_composite(p)
    return out

def check_patch(progress, size, ss=4):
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
    rgb = (np.array([70, 225, 120]) * (1 - gy) + np.array([20, 165, 75]) * gy).repeat(Wd, 1).astype(np.uint8)
    ck = Image.fromarray(rgb, "RGB").convert("RGBA"); ck.putalpha(mask)
    sh = Image.new("RGBA", (Wd, Wd), (0, 0, 0, 0))
    sh.putalpha(mask.filter(ImageFilter.GaussianBlur(S * 0.03)).point(lambda v: int(v * 0.55)))
    out = Image.new("RGBA", (Wd, Wd), (0, 0, 0, 0))
    out.alpha_composite(sh, (0, int(S * 0.02))); out.alpha_composite(ck)
    return out.resize((Wd // ss, Wd // ss), Image.LANCZOS)

X_BODY = 130
_x = Image.open(f"{ASSETS}/red_x.png").convert("RGBA")
X_ICON = with_glow(_x.resize((int(X_BODY * 792 / 600),) * 2, Image.LANCZOS), (255, 40, 40), 12, 1.1)
CHECK_ICON = with_glow(check_patch(1.0, 160), (60, 225, 110), 12, 1.1)
CHECK_DRAW = [with_glow(check_patch(p, 160), (60, 225, 110), 12, 1.1) for p in (0.2, 0.45, 0.7, 0.9)]

def scaled(icon, s):
    return icon if abs(s - 1) < 1e-3 else icon.resize((int(icon.width * s), int(icon.height * s)), Image.BICUBIC)

def blink(ph, on=15, period=30):
    """alpha + light-up pop for a blink cycle position ph (frames)."""
    if ph < 2: a = (ph + 1) / 3
    elif ph < on: a = 1.0
    elif ph < on + 3: a = 1 - (ph - on + 1) / 4
    else: a = 0.0
    return a, 1 + 0.12 * max(0.0, 1 - ph / 5)

def icon_layer(f):
    if f < CUT:                                        # red X: blinks, then stays lit
        if f >= X_STEADY: a, s = 1.0, 1.0
        else: a, s = blink(f % 30, on=18, period=30)
        return None if a <= 0 else place(scaled(X_ICON, s), *ICON_C) * a
    if CHECK_FIRST <= f < TRAIN_END:                   # green check: blinks on every kick
        k = f - CHECK_FIRST
        if k < len(CHECK_DRAW):                        # first time it draws itself in
            return place(CHECK_DRAW[k], *ICON_C)
        a, s = blink(k % BEAT, on=15, period=BEAT)
        if k < BEAT: a, s = 1.0, 1.0
        return None if a <= 0 else place(scaled(CHECK_ICON, s), *ICON_C) * a
    return None

# ======================= glass crack geometry (from the X corner) =======================
g = np.random.default_rng(21)
vis = np.deg2rad(np.linspace(-5, 93, 22) + g.uniform(-1.8, 1.8, 22))
back = np.deg2rad(np.array([140, 190, 235, 280, 320]) + g.uniform(-8, 8, 5))
theta = np.sort(np.mod(np.concatenate([vis, back]), 2 * np.pi))
NR = len(theta)
RADII = [0, 40, 90, 160, 240, 330, 430, 540, 660, 790, 930, 1080, 1240, 1410, 1600, 1850]
NJ = len(RADII)
def dirv(a):
    return np.array([np.cos(a), np.sin(a)])
V = np.zeros((NR, NJ, 2))
for i in range(NR):
    for j in range(NJ):
        gap = min(RADII[j] - RADII[j - 1], RADII[min(j + 1, NJ - 1)] - RADII[j]) if j else 0
        V[i, j] = O if j == 0 else O + (RADII[j] + g.uniform(-0.28, 0.28) * gap) * dirv(theta[i] + g.uniform(-0.03, 0.03))

def jag(p0, p1, step=26.0, amp=3.5):
    v = p1 - p0; L = np.linalg.norm(v); n = max(1, int(L / step))
    perp = np.array([-v[1], v[0]]) / (L + 1e-9)
    mids = [p0 + v * t + perp * g.normal(0, amp) for t in np.linspace(0, 1, n + 1)[1:-1]]
    return np.array([p0, *mids, p1])

ray_seg = [[jag(V[i, j], V[i, j + 1]) for j in range(NJ - 1)] for i in range(NR)]
ring_seg = [[None] + [jag(V[i, j], V[(i + 1) % NR, j], step=20, amp=3.0) for j in range(1, NJ)] for i in range(NR)]

cells = []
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

class Crack:
    """Densified polyline; draws the first `length` px, skipping the face zone and off-screen."""
    def __init__(self, pts, width):
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        s = np.arange(0, cum[-1] + 1e-6, 3.0)
        self.p = np.stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])], -1)
        self.s = s; self.w = width
        self.free = ~in_heads(self.p, 10)
        on = (self.p[:, 0] > -20) & (self.p[:, 0] < W + 20) & (self.p[:, 1] > -20) & (self.p[:, 1] < H + 20)
        self.vis_len = s[np.nonzero(on)[0][-1]] if on.any() else 0.0
        self.total = s[-1]
    s0 = 0.0                                   # cracks that fork off further out start here
    def pieces(self, length):
        n = int(np.searchsorted(self.s, length, side="right"))
        if n < 2: return []
        k = int(np.searchsorted(self.s, self.s0))
        ok = self.free[:n]; out = []
        while k < n:
            if not ok[k]: k += 1; continue
            e = k
            while e < n and ok[e]: e += 1
            if e - k >= 2: out.append(self.p[k:e])
            k = e
        return out

# ---- growth schedule (slow at first, accelerating until the head rests on the shoulder) ----
def gprog(f):
    return np.clip((f - CRACK_START) / (CRACK_FULL - CRACK_START), 0, 1) ** 1.1

def smooth_levels(levels):
    """levels per frame -> lengths that ease to each new level over 3 frames."""
    out = levels.astype(float).copy()
    for f in range(1, len(levels)):
        if levels[f] != levels[f - 1]:
            for d in range(3):
                if f + d < len(levels) and levels[f + d] == levels[f]:
                    e = 1 - (1 - (d + 1) / 3) ** 2
                    out[f + d] = levels[f - 1] + (levels[f] - levels[f - 1]) * e
    return out

NF = CUT
events = []                                   # (frame, size 0..1) -> crack tick sounds
rays = []
order = list(g.permutation(NR))
vis_idx = [i for i in range(NR) if np.rad2deg(theta[i]) % 360 < 100 or np.rad2deg(theta[i]) % 360 > 350]
first = int(g.choice([i for i in vis_idx if 20 < np.rad2deg(theta[i]) % 360 < 85]))  # first crack: into the picture
order.remove(first); order.insert(0, first); order = np.array(order)
act = np.sort(g.uniform(0.0, 0.35, NR)); act[0] = 0.0; act[1] = 0.03
for rank, i in enumerate(order):
    full = np.vstack([ray_seg[i][0]] + [s[1:] for s in ray_seg[i][1:]])
    primary = rank == 0 or g.random() < 0.45
    c = Crack(full, g.uniform(0.95, 1.35) if primary else g.uniform(0.7, 0.95))
    if not primary: c.s0 = g.uniform(70, 280)
    Lm = c.vis_len
    K = int(g.integers(7, 13))
    lv = np.sort(np.concatenate([g.uniform(0, 1, K - 1), [1.0]]))
    if rank == 0: lv[0] = 0.025
    lev = np.zeros(NF)
    for f in range(NF):
        p = np.clip((gprog(f) - act[rank]) / (1 - act[rank]), 0, 1) ** 0.65 if f >= CRACK_START else 0
        k = np.searchsorted(lv, p, side="right")
        lev[f] = 0.0 if k == 0 else lv[k - 1]
        if f >= CRACK_FULL: lev[f] = 1.0
    for f in range(1, NF):
        if lev[f] != lev[f - 1]: events.append((f, lev[f] - lev[f - 1]))
    rays.append(dict(c=c, len=c.s0 + smooth_levels(lev) * max(0.0, Lm - c.s0), Lm=Lm))
rays_by_idx = {int(order[r]): rays[r] for r in range(NR)}

branches = []
for r in rays:
    if r["Lm"] - r["c"].s0 < 160: continue
    for _ in range(int(g.integers(2, 7))):
        sb = g.uniform(r["c"].s0 + 60, r["Lm"] - 40)
        if sb <= r["c"].s0 + 60: continue
        k = int(np.searchsorted(r["c"].s, sb)); k = min(max(k, 1), len(r["c"].p) - 1)
        p = r["c"].p[k]; dv = r["c"].p[k] - r["c"].p[k - 1]; dv /= np.linalg.norm(dv) + 1e-9
        a = np.deg2rad(g.uniform(25, 60)) * g.choice([-1, 1])
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ dv
        bc = Crack(jag(p, p + rot * g.uniform(25, 120), step=14, amp=2.5), 0.6)
        if not bc.free.any(): continue
        appear = next((f for f in range(NF) if r["len"][f] >= sb), CRACK_FULL)
        branches.append(dict(c=bc, appear=min(appear, CRACK_FULL)))
        events.append((min(appear, CRACK_FULL), 0.08))

RING_P = {j: (1.0 if RADII[j] <= 90 else 0.8 if RADII[j] <= 240 else 0.42) for j in range(1, NJ - 1)}
rings = []
for i in range(NR):
    for j in range(1, NJ - 1):
        if g.random() > RING_P[j]: continue
        rc = Crack(ring_seg[i][j], 0.8)
        if not rc.free.any() or rc.vis_len <= 0: continue
        need = RADII[j] * 0.95
        a, b = rays_by_idx[i]["len"], rays_by_idx[(i + 1) % NR]["len"]
        reach = next((f for f in range(NF) if min(a[f], b[f]) >= min(need, min(rays_by_idx[i]["Lm"], rays_by_idx[(i + 1) % NR]["Lm"]))), CRACK_FULL)
        appear = min(CRACK_FULL, reach + int(g.integers(3, 45)))
        rings.append(dict(c=rc, appear=appear))
        events.append((appear, 0.1))

micro = []
for _ in range(7):                            # the first chip right next to the X
    a = g.uniform(-0.3, 1.9); p0 = O + dirv(a) * g.uniform(10, 30)
    micro.append(Crack(jag(p0, p0 + dirv(a + g.normal(0, 0.4)) * g.uniform(18, 45), step=8, amp=2), 0.6))
events.append((CRACK_START, 0.15))

def crack_state(f):
    return (tuple(int(r["len"][f]) for r in rays),
            tuple(int(np.clip((f - x["appear"] + 1) / 3, 0, 1) * 3) for x in branches),
            tuple(int(np.clip((f - x["appear"] + 1) / 4, 0, 1) * 4) for x in rings), f >= CRACK_START)

def crack_lines(f):
    lines = []
    if f >= CRACK_START:
        lines += [(m.p, m.w) for m in micro]
    for r in rays:
        lines += [(pc, r["c"].w) for pc in r["c"].pieces(r["len"][f])]
    for b in branches:
        if f >= b["appear"]:
            lines += [(pc, 0.6) for pc in b["c"].pieces(b["c"].total * np.clip((f - b["appear"] + 1) / 3, 0, 1))]
    for rg in rings:
        if f >= rg["appear"]:
            lines += [(pc, 0.8) for pc in rg["c"].pieces(rg["c"].total * np.clip((f - rg["appear"] + 1) / 4, 0, 1))]
    return lines

SS = 2
def crack_masks(lines):
    size = (W * SS, H * SS)
    sh, core, glow = (Image.new("L", size, 0) for _ in range(3))
    ds, dc, dg = ImageDraw.Draw(sh), ImageDraw.Draw(core), ImageDraw.Draw(glow)
    for pts, w in lines:
        if len(pts) < 2: continue
        P = [(float(x) * SS, float(y) * SS) for x, y in pts]
        ds.line([(x + 2.5, y + 2.5) for x, y in P], fill=170, width=max(2, int(4 * w)))
        dg.line(P, fill=255, width=max(3, int(8 * w)))
        dc.line(P, fill=250, width=max(2, int(round(3 * w))), joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(5)); sh = sh.filter(ImageFilter.GaussianBlur(1.2))
    a_sh = np.asarray(sh.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_c = np.asarray(core.resize((W, H), Image.LANCZOS), np.float32) / 255
    a_g = np.clip(np.asarray(glow.resize((W, H), Image.LANCZOS), np.float32) / 255 * 0.33, 0, 1)
    return a_sh, 1 - (1 - a_c) * (1 - a_g)

def apply_cracks(img, masks):
    a_sh, a_w = masks
    f = img.astype(np.float32) * (1 - 0.55 * a_sh[..., None])
    return np.clip(f * (1 - a_w[..., None]) + 255 * a_w[..., None] + 0.5, 0, 255).astype(np.uint8)

# ======================= shatter =======================
QC = np.array([360.0, 640.0])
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
        cen = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        dv = cen - QC; dist = np.linalg.norm(dv)
        u = dv / dist if dist > 1 else dirv(g.uniform(0, 2 * np.pi))
        out.append(dict(img=Image.fromarray(rgba, "RGBA"), x0=x0, y0=y0, cen=cen,
                        delay=0.07 * np.linalg.norm(cen - O) / 1450,       # breaks from the X corner
                        v=u * g.uniform(200, 560) + np.array([g.uniform(-60, 60), g.uniform(-280, -40)]),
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
    lay = icon_layer(count)
    if lay is not None: f = over(f, lay)
    enc.stdin.write(np.ascontiguousarray(f).tobytes()); count += 1

cache_key, cache_m = None, None
last = None
for i in range(CUT):                             # hug + blinking X + slowly spreading cracks
    key = crack_state(i)
    if key != cache_key:
        cache_key, cache_m = key, crack_masks(crack_lines(i))
    img = apply_cracks(hug_frame(i), cache_m) if i >= CRACK_START else hug_frame(i)
    if i == CUT - 1:
        last = over(img, icon_layer(i))          # the lit X shatters with the glass
    put(img)
shards = make_shards(last)
for s, f in enumerate(c1s):                      # glass shatters on the drop, training behind
    put(shatter_frame(f, shards, s) if s < SHATTER else f)
for i in range(C2_START, N):
    put(frames[i])
enc.stdin.close(); enc.wait()
total = count / FPS
print("video frames", count, "dur", round(total, 3), "shards", len(shards), "crack events", len(events))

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
    if i1 > i0: mix[:, i0:i1] += sig[:, :i1 - i0] * 10 ** (gain_db / 20)

t_cut = CUT / FPS
assert OFFSET == 0                                # the cut sits exactly on the drop: original music, uncut
c = src_a[:, :n_out].copy()
fo = int(0.6 * SR); c[:, -fo:] *= ramp(fo, False)   # soft fade over the final black
mix[:, :c.shape[1]] += c

add(read_wav(f"{ASSETS}/crunch.wav"), CRACK_FULL / FPS, -12)
add(read_wav(f"{ASSETS}/shatter.wav"), t_cut, -4)
add(read_wav(f"{ASSETS}/correct.wav"), CHECK_FIRST / FPS, -4)

tr = np.random.default_rng(5)
def tick(amp):
    L = int(0.05 * SR); t2 = np.arange(L) / SR
    s = np.diff(tr.standard_normal(L), prepend=0) * np.exp(-t2 / tr.uniform(0.003, 0.010))
    s += 0.6 * np.sin(2 * np.pi * tr.uniform(2800, 6500) * t2) * np.exp(-t2 / tr.uniform(0.008, 0.025))
    s = s / np.abs(s).max() * amp; p = tr.uniform(0.25, 0.75)
    return np.array([s * np.cos(p * np.pi / 2), s * np.sin(p * np.pi / 2)]) * 1.41
for f, size in events:                          # crack sounds, quiet at first, louder as it spreads
    if f >= CUT: continue
    amp = (0.05 + 0.13 * gprog(f) ** 1.2) * (0.7 + 0.6 * min(1.0, size * 4))
    add(tick(amp), f / FPS + tr.uniform(0, 0.02))

with wave.open(f"{OUT}/audio.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1).T * 32767).astype("<i2").tobytes())

run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/video_only.mp4", "-i", f"{OUT}/audio.wav",
     "-af", "alimiter=limit=0.708:level=false:latency=true", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
     "-shortest", "-movflags", "+faststart", f"{OUT}/montaj.mp4"])
print("done", round(total, 3))
