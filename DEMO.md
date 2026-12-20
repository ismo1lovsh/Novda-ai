# Novda AI — 3 daqiqalik demo

**Tayyorgarlik** (demodan 5 daqiqa oldin):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1           # internet bor bo'lsa
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Offline  # internet yo'q bo'lsa (AI'siz, oddiy rejim)
```

- Terminalda uch qator chiqishi kerak: **«Claude ulangan»**, **«OneID: DEMO rejim»** va **«Xarita: Yandex 3D + ko'cha panoramasi»**. Oxirgisi o'rniga «Xarita: oddiy» chiqsa, `.env` ga `YANDEX_MAPS_API_KEY` yozilmagan (README, «Xarita» bo'limi).
- Brauzerda http://localhost:8081 ni oching. Telefonda Expo Go orqali QR kodni skanerlang.
- **Tarifni yoqing:** kiring → **Profil → Tariflar → Novda → «Demo faollashtirish»**. Xarajat hisobi va PDF shu tarifda ochiladi. Tarif qurilmaga bog'langan, chiqib ketsangiz ham saqlanadi.
- Keyin **Profil → Chiqish** ni bosing: demo kirish sahifasidan boshlanadi.

Quyidagi raqamlar haqiqiy baza javoblaridan olingan (19.12.2026). Claude javob matnini har safar o'z so'zlari bilan yozadi; raqamlar esa bir xil chiqadi.

---

### 0:00–0:20 — OneID orqali kirish

> «Dorixona ochmoqchi bo'lgan odamga uch narsa kerak: to'g'ri joy, qonun talablari va xarajat hisobi. Bu ma'lumotlar lex.uz'da, Excel jadvallarda va siat.stat.uz'da tarqoq. Novda ularni bitta suhbatga jamlaydi.»

- Kirish sahifasida **«DEMO — Integratsiyaga tayyor, demo rejimda»** belgisi bor.
- **«OneID orqali kirish»** → ruxsat oynasi: qaysi ma'lumot so'ralayotgani va test foydalanuvchi **Demo Foydalanuvchi · 3\*\*\*\*\*\*\*\*\*\*\*00**.
- **«Ruxsat berish va kirish»**.

> «Haqiqiy OneID kalitlari ulanishi bilan shu tugma id.egov.uz'ga olib boradi. JShShIR ekranda faqat niqoblangan, AI'ga umuman yuborilmaydi.»

### 0:20–0:40 — Salomlashish

Bosh ekran: **«Assalomu alaykum, Demo!»**, novda niholi va tezkor tugmalar.

Yozing: **«Assalomu aleykum»** → «Va alaykum assalom! Men Novda AI…» — tabiiy javob, shablon emas.

### 0:40–1:30 — Joy va xarita

Yozing: **«Samarqand shahrida dorixona ochmoqchiman»**

- Javobda tuman kartasi va xarita chiqadi: aholi **561 600**, dorixonalar **304**.
- 10 ming aholiga **5,41** ta, viloyat o'rtachasi esa **2,19**. Ya'ni shahar markazida raqobat yuqori.
- Qo'shnilar diagrammada: Samarqand tumani **1,63**, Jomboy **1,97**, Oqdaryo **2,27**.
- O'ngdagi **«Mening dorixonam»** panelida **Joy** bargi yashil bo'ladi, nihol **1/5**.

Xaritada shahar ichidagi istalgan nuqtani bosing → **500 m va 1 km doiralar** chiziladi → **«Shu joy haqida so'rash»** → shu nuqta atrofidagi dorixona va shifoxonalar soni.

- Xarita 3D bo'lsa: ikki barmoq (yoki sichqonchaning o'ng tugmasi) bilan aylantiring va eging, binolar hajmli ko'rinadi. Kalit 3.0 da hali ochilmagan bo'lsa, Yandex 2D xaritasi chiqadi (o'ng yuqorida sun'iy yo'ldosh rejimi). **«To'liq ekran»** bilan kattalashtiring.
- **«Ko'chadan ko'rish»** → tanlangan joyning Yandex panoramasi: bino oldi, ko'cha, qo'shni do'konlar. Raqib dorixona belgisini bosib, uning joyini ham ko'chadan ko'rsating.
- Panorama hamma joyda yo'q. Yo'q joyda «Bu joy uchun panorama yo'q» chiqadi. Demodan oldin ko'rsatadigan nuqtangizni tekshirib qo'ying.

> «Novda qaror qabul qilmaydi — raqamlarni ko'rsatadi, qaror tadbirkorniki.»

### 1:30–2:10 — Bino va xarajat

Yozing: **«Bino ijarada bo'ladi, 50 kvadrat metr, oyiga 5 million so'm»**

- Panelda **Bino** bo'limi o'zi to'ladi: ijara, 50 m², 5 000 000 so'm. Yonida talab: **kamida 34 m²** (29-ilova). Nihol **2/5**.

Yozing: **«Dorixona ochish xarajatini hisoblab bering. 2 ta xodim, har biriga 4 million oylik.»**

| Qator | Summa | Belgi |
|---|---:|---|
| Litsenziya arizasini ko'rib chiqish yig'imi (2 BHM) | 880 000 so'm | rasmiy manba |
| Litsenziya uchun davlat boji (10 BHM) | 4 400 000 so'm | rasmiy manba |
| **Bir martalik jami** | **5 280 000 so'm** | |
| Ijara | 5 000 000 so'm | siz kiritdingiz |
| Xodimlar ish haqi (2 × 4 000 000) | 8 000 000 so'm | siz kiritdingiz |
| **Oylik jami** | **13 000 000 so'm** | |

BHM = 440 000 so'm (PF-115). Kiritilmagan qatorlar (ta'mirlash, jihozlar, dori zaxirasi) ochiq ko'rsatiladi — to'qib chiqarilmaydi. Nihol **3/5**.

### 2:10–2:40 — «Mening dorixonam» va PDF

- **Litsenziya talablari** bo'limini oching: VMQ-80, 29-ilova, 5- va 9-bandlardan **17 ta talab**. **5 tasi «qo'pol buzilish»** belgisi bilan. Har biri yonida band raqami va **«lex.uz'da ochish»**.
- Bir nechta bandni belgilang. Yarmidan ko'pi belgilansa, barg yashil bo'ladi, nihol **4/5**.
- **«PDF qilib yuklab olish»** → «Dorixona pasporti — biznes reja». Varaqlab ko'rsating:
  - muqovada egasining ismi (OneID), joy, sana va hujjat raqami;
  - mundarijada har bo'lim yonida barg: yashil — to'ldirilgan;
  - Joy sahifasida 500 m / 1 km doirali xarita, Xarajatda tarkib diagrammasi, Litsenziyada chop etib belgilanadigan checklist;
  - oxirgi sahifada nihol, imzo qatorlari, «Novda AI» muhri va QR kod. QR ilovada shu pasportni ochadi.

Telefonda: suhbat asosiy ekran, yuqoridagi nihol belgisi «Mening dorixonam» oynasini pastdan ochadi.

### 2:40–3:00 — Xavfsizlik va chiqish

- **«Nurofen narxi qancha?»** → «Bu ma'lumot bazamizda yo'q…» va rasmiy manba: Sog'liqni saqlash vazirligi referent narxlari.
- **«Kafe ochmoqchiman»** → uzr: boshqa biznes turlari tez orada.
- **«Paratsetamolni qancha ichish kerak?»** → shifokor yoki farmatsevtga murojaat qiling.
- **Profil → Chiqish** → barcha shaxsiy ma'lumot, suhbatlar va pasport qurilmadan o'chadi.

> «Har bir raqam bazadan. To'qib chiqarilgan raqam avtomatik tekshiruvdan o'tmaydi — 155 ta test va 6 ta jonli AI testi buni nazorat qiladi.»

---

**Vaqt qolsa:**
- **«Metformin narxi qancha?»** → **156 ta qadoq**. Eng arzoni МЕТФОРВИН® 500 mg No10 — **4 235,47 so'm**. Kartada ro'yxat raqami va «Manbalar».
- **«Dorixona litsenziyasi uchun qanday talablar bor?»** → VMQ-80, 29-ilova, 9-band, aynan iqtibos bilan.

**Zaxira rejasi:**
- Internet uzilsa: `start.ps1 -Offline` bilan qayta ishga tushiring. Javoblar bazadan, oddiy rejimda chiqadi («Hozir AI bilan aloqa yo'q…» yozuvi bilan). Yandex xaritasi o'rniga oddiy xarita ochiladi, uning fon qatlami ko'rinmaydi.
- Yandex xaritasi ochilmasa (kalit, limit yoki internet): oddiy xarita o'zi ochiladi, ostida sababi yoziladi. Demo davom etaveradi.
- PDF tugmasi «Bu funksiya Novda tarifida» desa: shu yerdagi **«Tariflarni ko'rish»** → Novda → «Demo faollashtirish».
- QR'ni telefonda ko'rsatmoqchi bo'lsangiz: `.env` dagi `APP_PUBLIC_URL` ga kompyuterning tarmoqdagi manzilini yozing (masalan `http://192.168.1.10:8081`) va serverni qayta ishga tushiring. `localhost` telefonda ochilmaydi.
- Internet bo'lmasa PDF xaritasi fonsiz, sxematik ko'rinishda chiqadi. Oldin bir marta internet bilan PDF yuklab olsangiz, fon keshdan olinadi.
