"""Hug -> freeze + red X "DANG" -> hard cut on the beat drop to the training part."""
import sys, subprocess, wave, numpy as np
from PIL import Image

SRC, ASSETS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS, SR = 720, 1280, 30, 44100

# ---- timeline (source frame indices @30fps) ----
IMPACT = 404            # output frame where the X lands; hug plays 0..403
FALL = 8                # X falls during the last 8 hug frames
HOLD = 28               # freeze + X hold (0.933 s)
C1_SRC = range(434, 456)  # pushup shot after the original fade-in (fade compensated)
C1_LEN = 32             # stretched to 32 frames so the drop lands on the cut
C2_START = 456          # first frame of the 2nd training shot: normal speed from here
A0 = 15.2 - C1_LEN / FPS  # source audio time at the cut (drop) = 14.1333

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

# ---------- decode all source frames (bt709-correct) ----------
raw = run(["ffmpeg", "-v", "error", "-i", SRC, "-vf",
           "scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
           "-f", "rawvideo", "-"], capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
N = len(frames)
print("source frames", N)

# ---------- C1: undo the fade-in, then smooth slow-mo ----------
ref = frames[441:445].astype(np.float32).mean()
c1 = []
for i in C1_SRC:
    f = frames[i].astype(np.float32)
    g = ref / f.mean() if f.mean() < ref * 0.97 else 1.0
    c1.append(np.clip(f * g, 0, 255).astype(np.uint8))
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
print("c1 frames", len(c1s))

# ---------- red X helpers ----------
X = Image.open(f"{ASSETS}/red_x.png").convert("RGBA")
BODY = 600 / 792            # X body share of the png (rest is shadow padding)
X_BODY_PX = 520             # on-screen X size
CX, CY = W / 2, H * 0.5

def x_layer(scale, cx, cy, dx=0, dy=0):
    """Premultiplied RGBA float layer with the X at given scale/center."""
    side = max(2, int(round(X.width * (X_BODY_PX / (X.width * BODY)) * scale)))
    xi = np.asarray(X.resize((side, side), Image.BICUBIC)).astype(np.float32) / 255
    layer = np.zeros((H, W, 4), np.float32)
    x0, y0 = int(round(cx + dx - side / 2)), int(round(cy + dy - side / 2))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(W, x0 + side), min(H, y0 + side)
    if ex <= max(0, x0) or ey <= max(0, y0):
        return layer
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
def fall_state(tau):          # tau in [0,1] over the fall, gravity ease-in
    p = tau ** 1.7
    return CY + (Y_START - CY) * (1 - p), S_START + (1 - S_START) * p

def fall_frame(bg, k):         # k = 0..FALL-1, motion-blurred (12 sub-samples)
    acc = np.zeros((H, W, 4), np.float32)
    subs = 12
    for s in range(subs):
        tau = (k + 0.5 * s / (subs - 1)) / FALL   # 180-degree shutter
        cy, sc = fall_state(tau)
        acc += x_layer(sc, CX, cy)
    return over(bg, acc / subs)

# ---------- freeze look ----------
freeze_src = frames[IMPACT - 1].astype(np.float32)
lum = freeze_src @ np.array([0.2126, 0.7152, 0.0722], np.float32)
grey = np.clip(lum * 0.72 + 4, 0, 255).astype(np.uint8)
grey_img = Image.fromarray(np.stack([grey] * 3, -1))
rng = np.random.default_rng(3)
shake = [(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(HOLD)]

def hold_frame(k):              # k = 0..HOLD-1, t = seconds since impact
    t = k / FPS
    zoom = 1.06 + 0.035 * (k / (HOLD - 1))          # punch-in, then slow push
    amp = 16 * np.exp(-k / 2.6)                     # decaying camera shake
    dx, dy = shake[k][0] * amp, shake[k][1] * amp
    zw, zh = int(W * zoom), int(H * zoom)
    big = grey_img.resize((zw, zh), Image.LANCZOS)
    lx = int((zw - W) / 2 - dx); ly = int((zh - H) / 2 - dy)
    bg = np.asarray(big.crop((lx, ly, lx + W, ly + H)))
    sc = 1 - 0.13 * np.cos(2 * np.pi * t / 0.17) * np.exp(-t / 0.075)  # landing bounce
    return over(bg, x_layer(sc, CX, CY, dx, dy))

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

for i in range(IMPACT):                       # A: hug (X falls over last frames)
    k = i - (IMPACT - FALL)
    put(fall_frame(frames[i], k) if k >= 0 else frames[i])
for k in range(HOLD):                          # B: freeze + X
    put(hold_frame(k))
for f in c1s:                                  # C1: pushup, drop on the cut
    put(f)
for i in range(C2_START, N):                   # C2: rest of training, untouched
    put(frames[i])
enc.stdin.close(); enc.wait()
total = count / FPS
print("video frames", count, "dur", total)

# ---------- audio ----------
def read_wav(p):
    with wave.open(p) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return a.reshape(-1, w.getnchannels()).T

src_a = np.frombuffer(run(["ffmpeg", "-v", "error", "-i", SRC, "-vn", "-ac", "2", "-ar", str(SR),
                           "-f", "f32le", "-"], capture_output=True).stdout, np.float32).reshape(-1, 2).T
dang, whoosh = read_wav(f"{ASSETS}/dang.wav"), read_wav(f"{ASSETS}/whoosh.wav")
n_out = int(round(total * SR))
mix = np.zeros((2, n_out), np.float32)
t_imp = IMPACT / FPS
t_cut = (IMPACT + HOLD) / FPS

def ramp(n, up=True):
    r = np.linspace(0, 1, n, dtype=np.float32)
    return r if up else r[::-1]

nA = int(round(t_imp * SR))
a = src_a[:, :nA].copy(); a[:, -int(0.012 * SR):] *= ramp(int(0.012 * SR), False)
mix[:, :nA] += a
s0 = int(round(A0 * SR)); c = src_a[:, s0:].copy()
c[:, :int(0.010 * SR)] *= ramp(int(0.010 * SR))
iC = int(round(t_cut * SR)); c = c[:, :n_out - iC]
fo = int(0.6 * SR); c[:, -fo:] *= ramp(fo, False)    # soft music fade over the end black
mix[:, iC:iC + c.shape[1]] += c
iw = nA - whoosh.shape[1]; mix[:, iw:nA] += whoosh
dg = dang * 10 ** (-5 / 20); end = min(n_out, nA + dg.shape[1])
mix[:, nA:end] += dg[:, :end - nA]

with wave.open(f"{OUT}/audio.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1).T * 32767).astype("<i2").tobytes())

run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/video_only.mp4", "-i", f"{OUT}/audio.wav",
     "-af", "alimiter=limit=0.89:level=false:latency=true", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
     "-shortest", "-movflags", "+faststart", f"{OUT}/montaj.mp4"])
print("done", total)
