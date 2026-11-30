# Video-montaj

## "Qizil X — DANG — siniq ekran" o'tishi (`scripts/`)

Quchoqlashish → qizil X tepadan tushadi, shu payt ekran chetlaridan darz ketib X tushadigan
joyga qarab boradi → X urilganda DANG, ekran to'liq yoriladi, kadr qotib oq-qoraga o'tadi,
musiqa to'xtaydi → musiqa "drop"ida ekran X bilan birga shishadek sinib sochiladi va orqasidan
mashq qismi chiqadi.

```bash
mkdir -p assets out
python3 scripts/make_assets.py assets          # red_x.png, dang/crunch/shatter/whoosh.wav
python3 scripts/montage.py input.mp4 assets out  # out/montaj.mp4
```

Talablar: `ffmpeg`, Python 3, `numpy`, `Pillow`.
`montage.py` dagi vaqtlar (kadr raqamlari) aynan shu videoga moslangan:
hug 0–403 kadr, drop manba audioda 14.17 s.

Videofayllar repoga qo'shilmagan (repo public).
