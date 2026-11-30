# Video-montaj

## "Yonib-o'chuvchi X — asta yoriladigan ekran — ✓" o'tishi (`scripts/`)

1. Quchoqlashish o'z holicha ketadi; chap yuqori burchakda kichik qizil X boshidan yonib-o'chib turadi.
2. Butun ekran o'sha burchakdan boshlab asta-sekin yorilib boradi; asl videodagi qorayish
   (13.5–14.1 s) yoritilgan, shunda qiz boshini yigitning yelkasiga to'liq qo'yishi ko'rinadi.
3. 14.13 s da — aynan musiqa "drop"ida — ekran (X bilan birga) shishadek sinib sochiladi va
   mashq chiqadi. Asl musiqa hech qayerda kesilmagan.
4. Mashqda X turgan joyda yashil ✓ musiqa zarbiga mos yonib-o'chib turadi.

```bash
mkdir -p assets out
python3 scripts/make_assets.py assets          # red_x.png + dang/crunch/shatter/whoosh/correct.wav
python3 scripts/montage.py input.mp4 assets out  # out/montaj.mp4
```

Talablar: `ffmpeg`, Python 3, `numpy`, `Pillow`.
`montage.py` dagi vaqtlar (kadr raqamlari) aynan shu videoga moslangan:
hug 0–423 kadr (407–423 yoritiladi), sinish 424-kadr = drop (14.13 s), zarb 25 kadr.

Videofayllar repoga qo'shilmagan (repo public).
