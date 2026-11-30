"""Generate the red X graphic and the DANG / whoosh sound effects."""
import sys, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
SR = 44100
rng = np.random.default_rng(7)

# ---------------- red X ----------------
def make_x(size=600, stroke=0.19, ss=4):
    S = size * ss
    pad = int(S * 0.16)                      # room for the shadow
    W = S + 2 * pad
    mask = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(mask)
    w = int(S * stroke)
    r = w // 2
    a, b = pad + r, pad + S - r
    for (x0, y0, x1, y1) in [(a, a, b, b), (b, a, a, b)]:
        d.line([(x0, y0), (x1, y1)], fill=255, width=w)
        for (cx, cy) in [(x0, y0), (x1, y1)]:     # rounded caps
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    # vertical red gradient
    g = np.linspace(0, 1, W)[:, None]
    top, bot = np.array([238, 36, 40]), np.array([196, 12, 20])
    rgb = (top * (1 - g[..., None]) + bot * g[..., None]).repeat(W, 1).astype(np.uint8)
    rgb = rgb.reshape(W, W, 3)
    xl = Image.fromarray(rgb, "RGB").convert("RGBA")
    xl.putalpha(mask)
    # soft drop shadow
    sh_a = mask.filter(ImageFilter.GaussianBlur(S * 0.03))
    sh_a = sh_a.point(lambda v: int(v * 0.55))
    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    shadow.putalpha(sh_a)
    canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    canvas.alpha_composite(shadow, (0, int(S * 0.02)))
    canvas.alpha_composite(xl)
    return canvas.resize((W // ss, W // ss), Image.LANCZOS)

make_x().save(f"{out}/red_x.png")

# ---------------- audio helpers ----------------
def onepole_lp(x, fc):
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    y = np.empty_like(x); s = 0.0
    k = 1 - np.exp(-2 * np.pi * fc / SR)
    for i in range(len(x)):
        s += k[i] * (x[i] - s); y[i] = s
    return y

def write_wav(path, st):
    st = np.clip(st, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st.T * 32767).astype("<i2").tobytes())  # interleave L/R

# ---------------- DANG ----------------
dur = 1.6
t = np.arange(int(SR * dur)) / SR
f0 = 233.0
partials = [  # ratio, amp, decay tau (s)
    (1.00, 1.00, 0.70), (1.52, 0.35, 0.45), (2.32, 0.60, 0.40),
    (3.10, 0.25, 0.30), (4.25, 0.35, 0.22), (5.40, 0.15, 0.15),
    (6.63, 0.18, 0.11), (9.38, 0.10, 0.06)]
# same signal in L and R (mono-safe on phone speakers); width comes from the reverb
m = np.zeros_like(t)
for ratio, amp, tau in partials:
    ph = rng.uniform(0, 2 * np.pi)
    m += amp * np.sin(2 * np.pi * f0 * ratio * t + ph) * np.exp(-t / tau)
metal = np.array([m, m])
# low body thump with pitch drop
fsweep = 48 + (150 - 48) * np.exp(-t / 0.05)
thump = np.sin(2 * np.pi * np.cumsum(fsweep) / SR) * np.exp(-t / 0.20)
# click / attack transient
noise = rng.standard_normal(len(t))
click = np.diff(noise, prepend=0) * np.exp(-t / 0.006) * 0.5
dry = 0.55 * metal + 0.9 * thump + click
dry *= np.minimum(1, t / 0.0015)  # 1.5 ms attack ramp, no hard click
dry = np.tanh(1.6 * dry) / np.tanh(1.6)
# small room reverb (exponential noise IR)
irt = np.arange(int(SR * 1.2)) / SR
ir = np.array([onepole_lp(rng.standard_normal(len(irt)), 4500) * np.exp(-irt / 0.28) for _ in range(2)])
ir /= np.abs(ir).sum(1, keepdims=True) ** 0.5 * 20
n = dry.shape[1] + ir.shape[1]
wet = np.array([np.fft.irfft(np.fft.rfft(dry[c], n) * np.fft.rfft(ir[c], n), n)[:dry.shape[1]] for c in range(2)])
dang = dry + 0.35 * wet / np.abs(wet).max() * np.abs(dry).max()
dang *= np.minimum(1, (dur - t) / 0.15)    # fade the tail to zero
dang /= np.abs(dang).max()
dang *= 10 ** (-2.0 / 20)                  # peak -2 dBFS
write_wav(f"{out}/dang.wav", dang)

# ---------------- whoosh (X falling, 0.45 s, ends at impact) ----------------
T = 0.45
tw = np.arange(int(SR * T)) / SR
p = tw / T
nz = rng.standard_normal(len(tw))
band = onepole_lp(nz, 900 + 3200 * p) - onepole_lp(nz, 250 + 500 * p)
env = p ** 2.2
wh = band * env
wh /= np.abs(wh).max()
wh *= 10 ** (-16 / 20)
write_wav(f"{out}/whoosh.wav", np.array([wh * 0.9, wh]))

def pan(sig, pos):                      # pos 0..1, equal power
    return np.array([sig * np.cos(pos * np.pi / 2), sig * np.sin(pos * np.pi / 2)]) * 1.41

def norm(st, peak_db):
    return st / np.abs(st).max() * 10 ** (peak_db / 20)

# ---------------- glass crunch (screen cracks at impact) ----------------
dur = 0.6
t = np.arange(int(SR * dur)) / SR
cr = np.zeros((2, len(t)))
for c in range(2):
    nz = rng.standard_normal(len(t))
    cr[c] += (onepole_lp(nz, 5500) - onepole_lp(nz, 700)) * np.exp(-t / 0.07)
for _ in range(14):                     # crackles inside the crunch
    t0 = rng.uniform(0, 0.18); n0 = int(t0 * SR); L = int(0.03 * SR)
    tt = np.arange(L) / SR
    k = np.diff(rng.standard_normal(L), prepend=0) * np.exp(-tt / rng.uniform(0.002, 0.008))
    cr[:, n0:n0 + L] += pan(k * rng.uniform(0.6, 1.4) * np.exp(-t0 / 0.15), rng.uniform(0.2, 0.8))
cr *= np.minimum(1, t / 0.001)
write_wav(f"{out}/crunch.wav", norm(cr, -2))

# ---------------- glass shatter (on the beat drop) ----------------
dur = 1.4
t = np.arange(int(SR * dur)) / SR
sh = np.zeros((2, len(t)))
for c in range(2):
    nz = rng.standard_normal(len(t))
    sh[c] += np.diff(nz, prepend=0) * np.exp(-t / 0.05) * 0.9
    sh[c] += onepole_lp(nz, 2500) * np.exp(-t / 0.025) * 1.4
for _ in range(120):                    # glass tinkles
    t0 = min(rng.exponential(0.16), 1.1); n0 = int(t0 * SR)
    tau = rng.uniform(0.015, 0.11); L = min(int(tau * 7 * SR), len(t) - n0)
    tt = np.arange(L) / SR; f = rng.uniform(2200, 9500)
    sig = (np.sin(2 * np.pi * f * tt + rng.uniform(0, 6.3))
           + 0.5 * np.sin(2 * np.pi * f * 1.58 * tt) + 0.3 * np.sin(2 * np.pi * f * 2.37 * tt))
    sig *= np.exp(-tt / tau) * rng.uniform(0.12, 0.5) * np.exp(-t0 / 0.45)
    sh[:, n0:n0 + L] += pan(sig, rng.uniform(0.15, 0.85))
for _ in range(60):                     # small debris clicks
    t0 = min(rng.exponential(0.3), 1.2); n0 = int(t0 * SR); L = int(0.006 * SR)
    k = np.diff(rng.standard_normal(L), prepend=0) * np.exp(-np.arange(L) / SR / 0.0015)
    sh[:, n0:n0 + L] += pan(k * rng.uniform(0.1, 0.4) * np.exp(-t0 / 0.5), rng.uniform(0.1, 0.9))
sh *= np.minimum(1, t / 0.001) * np.minimum(1, (dur - t) / 0.2)
write_wav(f"{out}/shatter.wav", norm(sh, -2))

# ---------------- "correct" chime for the green check (two rising bell notes) ----------------
dur = 0.9
t = np.arange(int(SR * dur)) / SR
ch = np.zeros(len(t))
for t0, f in ((0.0, 1046.5), (0.085, 1568.0)):          # C6 -> G6
    n0 = int(t0 * SR); tt = t[: len(t) - n0]
    note = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt) * np.exp(-tt / 0.08)
            + 0.15 * np.sin(2 * np.pi * 3.01 * f * tt) * np.exp(-tt / 0.05))
    ch[n0:] += note * np.exp(-tt / 0.22) * np.minimum(1, tt / 0.002)
ch *= np.minimum(1, (dur - t) / 0.1)
write_wav(f"{out}/correct.wav", norm(np.array([ch, ch]), -2))
print("assets ok")
