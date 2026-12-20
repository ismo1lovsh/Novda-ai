# Novda AI — dorixona ochuvchi tadbirkor uchun AI maslahatchi

Open Data Challenge 2026 (19–21-dekabr) uchun loyiha.

Novda AI dorixona ochmoqchi yoki yuritayotgan tadbirkorning to'rt turdagi savoliga javob beradi:

| Mavzu | Nimani beradi | Manba |
|---|---|---|
| **Dori narxlari** | Referent (eng yuqori), ulgurji va chakana narx; savdo nomi yoki MNN bo'yicha qidiruv; analoglar, ishlab chiqaruvchi, ro'yxat raqami | `referent-prices.xlsx` (12 732 qator) |
| **Qonunchilik** | Hujjat nomi, modda/band, sana, lex.uz havolasi, aynan iqtibos | lex.uz: 13 hujjat, 937 modda/band (uz + ru) |
| **Joy tanlash** | Tumandagi dorixonalar soni, 10 ming aholiga zichlik, viloyat o'rtachasi, qo'shni tumanlar, 500 m / 1 km radiusdagi dorixona va shifoxonalar | `Ozbekiston_dorixonalari.xlsx` (8 065 dorixona), siat.stat.uz, OpenStreetMap |
| **Xarajat hisobi** | Suhbatda hisoblanadi; har qator «rasmiy manba» yoki «siz kiritdingiz» belgisi bilan | lex.uz (BHM, yig'im, boj, maydon) + referent narxlar |
| **Dorixona pasporti** | Suhbat davomida o'zi to'ladi: Joy, Bino, Litsenziya talablari (29-ilova ro'yxati), Xarajat, Assortiment; milliy uslubdagi PDF biznes reja (xarita, diagramma, checklist, muhr, QR) | yuqoridagi manbalar |

Kirish — **OneID** orqali (hozircha demo rejim, pastda batafsil). Boshqa biznes turlari bo'yicha savolga xushmuomala uzr va «tez orada» javobi beriladi (uz/ru).

## Asosiy qoidalar

Bu qoidalar avtomatik testlar bilan tekshiriladi.

1. **Tabiiy suhbat, lekin fakt faqat bazadan.** Kalit bo'lsa, har xabar Claude'ga boradi (`pipeline/agent.py`):
   - Claude suhbat tarixini (oxirgi 20 ta xabar), profilning biznes qismini va dorixona pasportini ko'radi;
   - o'zi vosita tanlaydi: dori narxi, analoglar, qonun qidiruvi, tuman statistikasi, manzil, 500 m / 1 km atrofi, xarajat, pasportga yozish (`pipeline/tools.py`);
   - **grounding tekshiruvi** faqat faktlarga qaraydi: raqam, narx, dori nomi, modda/band. Salomlashish va oddiy gap tekshirilmaydi.

   Tekshiruvdan o'tmasa, javob bir marta qayta yoziladi; yana o'tmasa, faktga zid jumlalar olib tashlanadi. To'qib chiqarilgan raqam testdan o'tmaydi (`tests/test_grounding.py`, `tests/test_agent.py`).
2. **Shablon rejimi faqat ikki holatda:** `.env`'da kalit yo'q yoki Claude API xato berdi. Shunda javob boshida «Hozir AI bilan aloqa yo'q, oddiy rejimda javob beryapman» deyiladi va xabarda «shablon» belgisi chiqadi.
3. **Ma'lumot yo'q bo'lsa** — «Bu ma'lumot bazamizda yo'q» va rasmiy manba aytiladi (lex.uz, siat.stat.uz, Sog'liqni saqlash vazirligi referent narxlari).
4. **Tibbiy maslahat yo'q** — doza yoki davolash savollariga: «Bu savol bo'yicha shifokor yoki farmatsevtga murojaat qiling».
5. **Har javob ostida «Manbalar»** bloki: fayl/hujjat nomi, modda, havola, yangilangan sana.
6. **Shaxsiy ma'lumot AI'ga bormaydi.** Claude'ga faqat xabar matni, suhbat tarixi va biznes qismi (viloyat, tuman, bosqich) yuboriladi. JShShIR va OneID'dan kelgan boshqa ma'lumot — yo'q (pastdagi «OneID» bo'limi).

## Tuzilma

```
Novda/
├─ backend/                FastAPI server + ma'lumotlar quvuri (Python 3.11+)
│  ├─ app/
│  │  ├─ main.py           API: /api/chat (SSE oqim), narx/qonun/joy/xarita/xarajat/pasport PDF/OneID/ovoz/kredit
│  │  ├─ pipeline/         agent.py (Claude + vositalar), tools.py, grounding.py; classify/evidence/answer — shablon rejimi
│  │  ├─ auth/oneid.py     OneID OAuth2 (authorization code) + demo rejim
│  │  ├─ search/           dori qidiruvi (fuzzy + translit), qonun qidiruvi (BM25, uz/ru)
│  │  ├─ services/         joy tahlili, xarajat hisobi, litsenziya ro'yxati, PDF (pdf.py, pdf_art.py, pdf_map.py), kreditlar
│  │  ├─ voice/            ovoz provayderi interfeysi + VoiceLab (Aisha API)
│  │  ├─ static/           map3d.html — Yandex 3D (JS API 3.0), map21.html — Yandex 2D (2.1), pano.html — ko'cha panoramasi, map.html — zaxira Leaflet
│  │  └─ llm.py            Claude (model .env'dagi NOVDA_MODEL'dan)
│  ├─ etl/                 Excel, siat.stat.uz, lex.uz, OSM, geokodlash -> DuckDB
│  ├─ data/novda.duckdb    tayyor baza (har jadvalda source va fetched_at)
│  └─ tests/               173 ta avtomatik test + 6 ta jonli Claude testi
├─ app/                    Expo (web + iOS/Android, bitta kod)
│  └─ src/app/             ekranlar: kirish (OneID), Suhbat, Mening dorixonam, Profil, tariflar, manbalar, sozlamalar
├─ scripts/setup.ps1       o'rnatish
├─ scripts/start.ps1       bitta buyruq bilan ishga tushirish
└─ DEMO.md                 3 daqiqalik demo ssenariysi
```

## O'rnatish va ishga tushirish (Windows PowerShell)

Kerak: Python 3.11+, Node.js 18+, Git.

```powershell
git clone https://github.com/ismo1lovsh/Novda-ai.git
cd Novda-ai
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1          # bir marta: .venv, npm, .env
powershell -ExecutionPolicy Bypass -File scripts\start.ps1          # har safar
```

`setup.ps1`:
- `.venv` yaratadi va `backend\requirements.txt` ni o'rnatadi;
- `app\node_modules` ni o'rnatadi;
- `.env` yo'q bo'lsa, uni `.env.example` dan nusxalaydi.

Tayyor baza (`backend/data/novda.duckdb`, geokodlangan nuqtalar bilan) repo'da bor, uni qayta qurish shart emas. Kalitsiz ham ishlaydi: shablon rejimi, demo OneID va Leaflet xaritasi.

Qo'lda ishga tushirish (skriptsiz):

```powershell
copy .env.example .env
python -m venv .venv; .venv\Scripts\python -m pip install -r backend\requirements.txt
cd backend; ..\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
# ikkinchi oynada:
cd app; npm install; npx expo start --web --port 8081
```

`start.ps1`:
- serverni (port 8000) ishga tushiradi;
- web manzilni chiqaradi: http://localhost:8081;
- Expo Go uchun QR kodni chiqaradi. Telefon va kompyuter bitta Wi-Fi'da bo'lishi kerak. Windows Firewall so'rasa, python.exe uchun «Allow» bosing.

Ctrl+C bosilsa, hammasi to'xtaydi.

### Kalitlar (ixtiyoriy)

Kalitlar faqat `.env` faylida saqlanadi. Bu fayl `.gitignore`'da, kodda yoki logda kalit yo'q. Namuna: `.env.example` (barcha o'zgaruvchilar izohi bilan, qiymatlar bo'sh).

```powershell
notepad .env
```

| O'zgaruvchi | Nima uchun | Bo'sh bo'lsa |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude suhbatni olib boradi va vositalarni chaqiradi | Oddiy (shablon) rejim: «Hozir AI bilan aloqa yo'q…» deb, faqat bazadan javob |
| `ONEID_CLIENT_ID`, `ONEID_CLIENT_SECRET`, `ONEID_REDIRECT_URI` | Haqiqiy OneID orqali kirish | Demo OneID: to'qima test foydalanuvchi, ekranda «DEMO» belgisi |
| `ONEID_BASE_URL`, `ONEID_SCOPE`, `ONEID_APP_HOSTS` | OneID manzili (standart `https://sso.egov.uz`), scope, qo'shimcha ruxsat etilgan web manzillar | standart qiymatlar |
| `VOICELAB_API_KEY` | Ovozli savol (STT) va ovozli javob (TTS), [voicelab.uz/app](https://voicelab.uz/app) | Mikrofon tugmasi o'chiq |
| `NOVDA_MODEL` | Claude modeli (standart: `claude-sonnet-5-5`) | — |
| `DATA_MODE` | `online` yoki `offline` | `online` |
| `YANDEX_MAPS_API_KEY` | Chatdagi 3D xarita va ko'cha panoramasi (pastda «Xarita» bo'limi) | Oddiy (Leaflet + OSM) xarita, ostida «Oddiy xarita: Yandex kaliti ulanmagan» yozuvi |
| `APP_PUBLIC_URL` | PDF'dagi QR kod ochadigan ilova manzili (`<manzil>/p/NV-…`) | `http://localhost:8081` |

### Oflayn rejim (sahnada internet bo'lmasa)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Offline
```

`DATA_MODE=offline` rejimida:
- server tashqi xizmatlarga (Claude, VoiceLab, Nominatim) murojaat qilmaydi;
- javoblar tayyor bazadan, shablon bilan chiqadi;
- Yandex xaritasi ishlatilmaydi, zaxira Leaflet xaritasi ochiladi. Leaflet kutubxonasi serverning o'zida turadi, shuning uchun tumanlar va nuqtalar ko'rinadi. Faqat OSM fon xaritasi internet talab qiladi.

Bazani ham internetsiz, `data/raw` keshidan qayta qurish mumkin. `data/raw` repo'ga kirmaydi: u birinchi `setup.ps1 -BuildData` (internet bilan) paytida yig'iladi.

```powershell
cd backend; $env:DATA_MODE='offline'; ..\.venv\Scripts\python -m etl.build_all
```

## PDF: «Dorixona pasporti»

«Mening dorixonam» oynasidagi **«PDF qilib yuklab olish»** tugmasi milliy minimal uslubdagi biznes reja beradi. Mazmuni (bo'limlar, raqamlar, manbalar) ilovadagi bilan bir xil.

- **Uslub:** fil suyagi fon, firuza, lojuvard, terrakota va za'faron ranglar. Naqsh (islimi, girih, atlas) faqat chetlarda va bo'lim ajratgichlarida, matn ustiga tushmaydi. Oq-qora chop etishda ham o'qiladi.
- **Sahifalar:** muqova (egasi OneID'dan, joy, sana, hujjat raqami) → mundarija (to'ldirilgan bo'lim yonida yashil barg) → Joy (500 m va 1 km doirali mini xarita) → Bino → Litsenziya (chop etib belgilanadigan checklist) → Xarajat (boshlang'ich va oylik tarkib diagrammasi) → Assortiment → Manbalar → yakuniy sahifa (nihol, imzo qatorlari, «Novda AI» muhri, QR kod). Har sahifa pastida «Novda AI» va «3 / 8».
- **Shrift:** Noto Sans (`backend/app/assets/fonts`, OFL) PDF ichiga joylanadi: oʻ, gʻ, ʻ va kirill harflari to'g'ri chiqadi.
- **Xarita foni:** OpenStreetMap plitkalari, bir marta yuklanib `data/cache/tiles` da saqlanadi. Internet yo'q bo'lsa (`DATA_MODE=offline` yoki `NOVDA_MAP_TILES=0`) fonsiz sxematik xarita chiziladi.
- **Muhr** davlat muhriga o'xshamaydi: gerb ham, «O'zbekiston Respublikasi» yozuvi ham yo'q. Yonida «Rasmiy hujjat emas» izohi turadi.
- **QR kod** `APP_PUBLIC_URL/p/NV-2026-000123?k=…` sahifasini ochadi. U yerda pasport xulosasi ko'rinadi, «Mening dorixonamga qo'shish» tugmasi ham bor. Server pasport nusxasini `data/passport_docs` ga saqlaydi: faqat biznes ma'lumoti, ism va JShShIR yozilmaydi. Telefonda skanerlash uchun `APP_PUBLIC_URL` ga kompyuterning tarmoqdagi manzilini yozing, masalan `http://192.168.1.10:8081`.
- **Namunalar:** `docs/pdf-namuna/` — to'liq va yarim to'ldirilgan PDF (uz/ru), `rasmlar/` ichida sahifa rasmlari va kulrang (oq-qora) varianti.

## Xarita: Yandex 3D va ko'cha panoramasi

Chatdagi joy kartochkasi va «Mening dorixonam» panelidagi Joy bo'limida **Yandex xaritasi** ochiladi:

- **3D ko'rinish:** boshida 50° egilgan (JS API 3.0 ruxsat bergan eng katta qiymat), binolar hajmli. Ikki barmoq yoki sichqonchaning o'ng tugmasi bilan aylantiriladi va egiladi. O'ngda tugmalar bor: +/−, 3D/2D, aylantirish, shimolga qaratish.
- **Ranglar** Novda uslubida: fil suyagi rangidagi fon, firuza, lojuvard, yo'llar oq.
- **Belgilar:** tanlangan joy Novda bargi shaklida, atrofida 500 m va 1 km doiralar. Dorixonalar manzil aniqligi bo'yicha belgilangan (uy / ko'cha / MFY; «tuman» aniqligidagilarning joyi noma'lum, shuning uchun ko'rsatilmaydi). Shifoxonalar, tuman chegarasi va 3 ta qo'shni tuman ham chiziladi. Dorixona bosilsa: nomi, manzili, tanlangan joygacha masofa.
- **«To'liq ekran»** xaritani alohida oynada ochadi.
- **«Ko'chadan ko'rish»** eng yaqin Yandex panoramasini ochadi (JS API 2.1, alohida oynada). Eng yaqin panorama 400 m dan uzoq bo'lsa, «Bu joy uchun panorama yo'q» deyiladi. Panorama xarita turiga bog'liq emas: kalit bo'lsa, oddiy xaritada ham tugma chiqadi.
- **Qaysi xarita ochiladi:** har safar avval Yandex 3.0 (3D) sinaladi. Kalit 3.0 da ochilmagan bo'lsa (masalan, «Invalid api key»), Yandex 2.1 xaritasi (2D, sun'iy yo'ldosh rejimi bor) ochiladi: doiralar, belgilar, to'liq ekran va panorama unda ham bor. 2.1 ham ochilmasa yoki kalit yo'q bo'lsa, eski Leaflet xaritasi ochiladi va ostida sababi yoziladi. 3.0 ishlay boshlashi bilan 3D o'zi yoqiladi.

Kalitni olish:
1. https://developer.tech.yandex.ru ga Yandex hisobi bilan kiring → **«Подключить API»** → **«JavaScript API и HTTP Геокодер»** → shaklni to'ldiring. Kalit kabinetda paydo bo'ladi.
2. Kalitni `.env` ga yozing: `YANDEX_MAPS_API_KEY=...` va serverni qayta ishga tushiring. Terminalda «Xarita: Yandex 3D + ko'cha panoramasi» chiqadi.
3. Kabinetda kalit sozlamasida **HTTP Referer** cheklovini qo'ying: `localhost`, kompyuterning tarmoqdagi IP manzili (telefon uchun) va keyingi server domeni. Xarita sahifasi server (`:8000`) dan ochiladi, shuning uchun Referer shu manzil bo'ladi.

Kalit `.env` da turadi, kodda, logda va git'da yo'q. Lekin JS API kaliti brauzerdagi xarita sahifasiga beriladi (Yandex shunday ishlaydi), shuning uchun Referer cheklovi majburiy.

Yandex bepul shartlaridan muhimlari ([to'liq matn](https://yandex.ru/legal/maps_api/)):
- Bepul versiya faqat **hamma uchun ochiq va bepul** sayt/ilovalar uchun. Pullik kirish yoki shaxsni tasdiqlovchi ro'yxatdan o'tish talab qilinsa, shartlar tijorat litsenziyasini tavsiya qiladi. Novda'da pullik tariflar va OneID bor, shuning uchun haqiqiy ishga tushirishdan oldin tijorat litsenziyasi kerak. Shartlarda hakaton yoki prototip haqida alohida band yo'q.
- Kunlik limitlar: panorama 100 so'rov/kun, geokoder 1000 so'rov/kun. Biz Yandex geokoderini ishlatmaymiz. Limitdan muntazam oshilsa, kalit butunlay bloklanadi.
- Yandex logotipi, mualliflik yozuvi va «Kartalarda ochish» tugmasi yopilmasligi kerak. Shuning uchun Novda belgilari va oynalari pastki burchaklarga qo'yilmagan. Xarita skrinshotlarini nashr qilish mumkin emas, shuning uchun PDF'da OSM xaritasi qoladi.
- Yandex'dan olingan ma'lumotni saqlash mumkin emas. Biz faqat ko'rsatamiz. Dorixona nuqtalari o'zimizniki (ro'yxat + OSM), ularni Yandex xaritasi ustida ko'rsatishni taqiqlovchi band shartlarda topilmadi.

## OneID orqali kirish

Modul: `backend/app/auth/oneid.py`. OAuth2 «authorization code» oqimi, sozlamalar faqat `.env`'dan.

**Ikki rejim:**
- **Demo** — `ONEID_CLIENT_ID`, `ONEID_CLIENT_SECRET` yoki `ONEID_REDIRECT_URI` bo'sh bo'lsa. Kirish sahifasida «DEMO» belgisi va «Integratsiyaga tayyor, demo rejimda» yozuvi chiqadi. Foydalanuvchi to'qima: «Demo Foydalanuvchi Sinovovich», JShShIR `30000000000000` (haqiqiy shaxsga tegishli emas).
- **OneID** — uchala kalit to'ldirilsa. `ONEID_REDIRECT_URI` OneID'da ro'yxatdan o'tkazilgan bo'lishi kerak, masalan `http://localhost:8000/api/auth/oneid/callback`.

**Oqim:**
1. Ilova `GET /api/auth/oneid/start` → server OneID sahifasi manzilini beradi (`state` 10 daqiqa amal qiladi).
2. Foydalanuvchi OneID'da ruxsat beradi → OneID `GET /api/auth/oneid/callback?code=..&state=..` ga qaytaradi.
3. Server `code` ni `access_token` ga almashtiradi, foydalanuvchi ma'lumotini oladi, tokenni darhol tashlaydi.
4. Server ilovaga faqat bir martalik **chipta** beradi (xotirada, 2 daqiqa). Ilova uni `POST /api/auth/redeem` bilan bir marta almashtiradi.

**Endpoint va maydon nomlari qayerdan olingan.** Rasmiy integratsiya hujjati ochiq e'lon qilinmagan (OneID uni hamkor sifatida ro'yxatdan o'tganda beradi). Shuning uchun ikkita ochiq manbada bir xil ko'ringan narsa olindi:
- Flask-OneID: https://pypi.org/project/Flask-OneID/ , https://github.com/Odya-LLC/flask_oneid
- https://github.com/begyy/id.egov.uz
- Loyiha sahifasi: https://egov.uz/en/projects/one-id

| Qadam | So'rov |
|---|---|
| Brauzer | `GET {ONEID_BASE_URL}/sso/oauth/Authorization.do?response_type=one_code&client_id&redirect_uri&scope&state` |
| Token | `POST …/Authorization.do?grant_type=one_authorization_code&client_id&client_secret&code&redirect_uri` |
| Ma'lumot | `POST …/Authorization.do?grant_type=one_access_token_identify&client_id&client_secret&access_token&scope` |

Javob maydonlari: `valid, pin, user_id, full_name, first_name, sur_name, mid_name, birth_date, birth_place, gd, natn, ctzn, per_adr, tin, mob_phone_no, email, pport_*, user_type, sess_id, ret_cd, legal_info`.

**Aniqlanmagan joylar (kodda `TODO(oneid)` bilan belgilangan, o'ylab topilmagan):**
- parametrlar query'da yuboriladimi yoki form-body'da (ochiq misollar query'da yuboradi, shunday qoldirildi);
- yangi `id.egov.uz` domenida yo'l o'zgarganmi (standart manzil `https://sso.egov.uz`, `.env`'da o'zgartiriladi);
- OneID sessiyasini yopish (logout) grant turi topilmadi, shuning uchun chaqirilmaydi. `access_token` umuman saqlanmaydi;
- `gd` (jins) qiymatlari va `birth_date` formati — o'zgartirmasdan uzatiladi;
- xato javob formati va `valid` maydonining aniq qiymatlari.

Haqiqiy OneID kalitlari bilan sinab ko'rilmagan — kalitlar yo'q. Oqim avtomatik testlarda soxta OneID serveri bilan tekshirilgan (`tests/test_passport_auth.py`).

**JShShIR maxfiyligi:**
- ekranda faqat niqoblangan: `3***********00`;
- logga yozilmaydi (testda tekshiriladi), AI'ga yuborilmaydi;
- server uni saqlamaydi — faqat 2 daqiqalik bir martalik chipta ichida xotirada turadi;
- telefonda faqat shifrlangan `expo-secure-store`'da, web'da umuman saqlanmaydi (faqat niqoblangan ko'rinishi);
- **Profil → Chiqish** barcha shaxsiy ma'lumotni, suhbatlarni va pasportlarni qurilmadan o'chiradi. Faqat anonim qurilma ID'si (kredit hisobi uchun) qoladi.

Profildagi biznes ma'lumotlari (viloyat, tuman, bosqich) qo'lda kiritiladi va chatda ishlatiladi: «mening tumanim» deyilsa, profildagi tuman olinadi.

## Ma'lumotlar

| Jadval | Qatorlar | Manba |
|---|---:|---|
| `pharmacies` | 8 065 | `Ozbekiston_dorixonalari.xlsx` |
| `prices` | 12 732 | `referent-prices.xlsx` (narxlar son ko'rinishiga keltirilgan: bo'shliqli raqamlar, valyuta) |
| `siat_indicators` | 16 946 | siat.stat.uz SDMX API (CC BY 4.0) |
| `districts` | 206 | Excel + siat + OSM chegaralari (200 ta poligon) |
| `law_docs` / `law_chunks` | 13 / 937 | lex.uz, modda/band bo'yicha bo'lingan, uz va ru |
| `osm_pharmacies`, `osm_health`, `osm_places` | 2 367 / 2 659 / 9 705 | OpenStreetMap (ODbL), Overpass API |

**siat.stat.uz ko'rsatkichlari:**
- tuman kesimida: #246 aholi, #500 o'rtacha ish haqi, #1418 shifoxonalar, #1362 poliklinikalar, #2846 shifokorlar;
- viloyat kesimida: #3193 shifokorlar va #3194 o'rinlar (10 ming aholiga);
- mamlakat kesimida: #1385 O'RVI holatlari.

**Qonun hujjatlari:**
- Dori vositalari va farmatsevtika faoliyati to'g'risidagi Qonun (O'RQ-399);
- Litsenziyalash yagona nizomi (VMQ-80, 29-ilova — chakana dorixona);
- Litsenziyalash to'g'risidagi Qonun (O'RQ-701);
- Davlat ro'yxatidan o'tkazish (VMQ-738);
- Sertifikatlash (3386);
- Referent narxlar (3735);
- Davlat boji to'g'risidagi Qonun (O'RQ-600);
- Bojxona, Soliq va Ma'muriy javobgarlik kodekslari (faqat dori bilan bog'liq moddalar);
- PF-20 (2024), PF-137 (2025);
- PF-115 (2026): 1-sentabrdan BHM 440 000 so'm.

**Dorixona manzillarini geokodlash** uch qatlamda ishlaydi:
1. OSM'dagi dorixona nomiga moslash;
2. Nominatim (soniyasiga 1 tadan oshmaydigan so'rov, natijalar keshlanadi);
3. MFY yoki tuman markazi.

Har nuqtaning aniqlik belgisi bor: **uy / ko'cha / MFY / tuman**.

Hozirgi baza (7 872 manzil, 7 734 ta Nominatim so'rovi): uy 567, ko'cha 1 365, MFY 1 378, tuman 4 755. Tuman darajasidagi nuqtalar 500 m / 1 km hisobiga kirmaydi, faqat tuman statistikasida ishlatiladi.

**Ochiq tan olinadigan cheklovlar:**
- Ba'zi ilovalarning ruscha matni lex.uz'da e'lon qilinmagan (ro'yxatdan o'tkazish, sertifikatlash, referent narxlar). Bunday hollarda o'zbekcha matn beriladi va bu haqda belgi chiqadi.
- Bojxona kodeksida dori uchun alohida modda yo'q.
- Soliq kodeksidan faqat 461- va 483-moddalar dori bilan bog'liq.

## Tekshirish

```powershell
cd backend; ..\.venv\Scripts\python -m pytest -q        # 173 test (suhbat, grounding, ma'lumot, API, pasport, PDF, xarita, OneID, ovoz)
$env:NOVDA_LIVE_TESTS='1'; ..\.venv\Scripts\python -m pytest -q tests\test_agent.py -k live   # 6 ta jonli Claude testi (kalit kerak)
cd ..\app;  npx tsc --noEmit;  npx expo lint              # turlar va lint
```

## Tariflar

| Tarif | Narx | Kredit / oy |
|---|---|---|
| Nihol | bepul | 50 |
| **Novda** | 99 000 so'm | 1 000 |
| Chinor | 299 000 so'm | 5 000 |

Qo'shimcha kredit: 100 kredit = 15 000 so'm. Click va Payme orqali to'lov tez orada. Hakaton demosida tariflar to'lovsiz faollashtiriladi.

## Litsenziyalar va atributsiya

- Xarita va joy ma'lumotlari: © OpenStreetMap contributors (ODbL).
- Yandex Xaritalar JS API: [bepul foydalanish shartlari](https://yandex.ru/legal/maps_api/) asosida (pastdagi «Xarita» bo'limiga qarang).
- Statistika: siat.stat.uz (CC BY 4.0).
- Qonun hujjatlari: lex.uz.
- Leaflet (BSD-2), Leaflet.markercluster (MIT).
- Noto Sans shrifti (SIL Open Font License 1.1), segno (BSD), fpdf2 (LGPL-3.0).
