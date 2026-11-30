# Video-montaj

## "Yonib-o'chuvchi X — asta yoriladigan ekran — ✓" o'tishi (`scripts/`)

1. Quchoqlashish o'z holicha ketadi; chap yuqori burchakda kichik qizil X boshidan yonib-o'chib turadi.
2. Ekran o'sha burchakdan boshlab asta-sekin yorilib boradi (yuzlar ochiq qoladi), qiz boshini
   yigitning yelkasiga to'liq qo'yganda ekran butunlay yorilgan bo'ladi.
3. O'sha lahzada ekran (X bilan birga) shishadek sinib sochiladi, musiqa "drop"i bilan mashq chiqadi.
4. Mashqda X turgan joyda yashil ✓ musiqa zarbiga mos yonib-o'chib turadi.

```bash
mkdir -p assets out
python3 scripts/make_assets.py assets          # red_x.png + dang/crunch/shatter/whoosh/correct.wav
python3 scripts/montage.py input.mp4 assets out  # out/montaj.mp4
```

Talablar: `ffmpeg`, Python 3, `numpy`, `Pillow`.
`montage.py` dagi vaqtlar (kadr raqamlari) aynan shu videoga moslangan:
hug 0–403 kadr, yuzlar zonasi ekran koordinatalarida, drop manba audioda 14.14 s, zarb 25 kadr.

Videofayllar repoga qo'shilmagan (repo public).
