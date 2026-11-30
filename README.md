# Video-montaj

## "Qizil X — DANG — siniq ekran — yashil ✓" o'tishi (`scripts/`)

1. Quchoqlashish toza ko'rinadi, qiz boshini yigitga qo'ygan lahzada kadr qotadi
   (musiqa tape-stop bilan o'chadi, kamera boshlarga yaqinlashadi).
2. Qizil X tushadi va boshlarning pastiga — quchoqlashning ustiga tushadi; ekran chetlaridan
   darz ketadi, darzlar yuzlarni aylanib o'tadi (yuzlar ochiq qoladi). X urilganda DANG.
3. Musiqa "drop"ida ekran X bilan birga shishadek sinib sochiladi, orqasidan mashq chiqadi.
4. Mashq ustida yashil ✓ "to'g'ri" ovozi bilan: qizil X = xato, yashil ✓ = sport.

```bash
mkdir -p assets out
python3 scripts/make_assets.py assets          # red_x.png + dang/crunch/shatter/whoosh/correct.wav
python3 scripts/montage.py input.mp4 assets out  # out/montaj.mp4
```

Talablar: `ffmpeg`, Python 3, `numpy`, `Pillow`.
`montage.py` dagi vaqtlar (kadr raqamlari) aynan shu videoga moslangan:
hug 0–403 kadr, boshlar zonasi va X joyi ekran koordinatalarida, drop manba audioda 14.17 s.

Videofayllar repoga qo'shilmagan (repo public).
