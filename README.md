# Video-montaj

## "Qizil X — DANG" o'tishi (`scripts/`)

Quchoqlashish kadri → qizil X tepadan tushadi (DANG ovozi, kadr qotib oq-qoraga o'tadi,
musiqa to'xtaydi) → musiqa "drop"ida to'g'ridan-to'g'ri kesim bilan mashq qismiga o'tiladi.

```bash
mkdir -p assets out
python3 scripts/make_assets.py assets          # red_x.png, dang.wav, whoosh.wav
python3 scripts/montage.py input.mp4 assets out  # out/montaj.mp4
```

Talablar: `ffmpeg`, Python 3, `numpy`, `Pillow`.
`montage.py` dagi vaqtlar (kadr raqamlari) aynan shu videoga moslangan:
hug 0–403 kadr, drop manba audioda 14.17 s.

Videofayllar repoga qo'shilmagan (repo public).
