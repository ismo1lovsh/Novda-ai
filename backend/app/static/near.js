/*
 * Novda «Mening yonimda»: radar animatsiyasi va natijalarni xaritada birin-ketin ko'rsatish.
 * Xarita turidan qat'i nazar ishlaydi (Yandex 3.0, 2.1, Leaflet) — sahifa faqat «adapter» beradi:
 *   anchor()  -> {x, y, r}  foydalanuvchi nuqtasining ekrandagi joyi va 1 km radius (px);
 *   reveal(p, approx)       dorixona belgisini xaritaga qo'shadi (kichik pulsatsiya bilan);
 *   send(msg)               ilovaga xabar (near_found / near_done).
 * Nuqta URL'ning «#p=lat,lon» qismida keladi: bu qism serverga yuborilmaydi va logga tushmaydi.
 * Qidiruv — haqiqiy: POST /api/nearby (koordinata so'rov tanasida). Animatsiya faqat ko'rinish:
 * natija kelgach nur bir marta aylanib chiqadi (~1,4 s) va to'xtaydi.
 */
(function () {
  "use strict";
  var DEG = Math.PI / 180, TAU = 2 * Math.PI;
  var PERIOD = 1400;          // bir aylanish, ms
  var TRAIL = 80 * DEG;       // nur ortidagi iz
  var MAX_WAIT = 8000;        // natija shuncha vaqtda kelmasa — radar to'xtaydi (xato)

  function parse(hash) {
    var m = /(?:^#|&)p=(-?\d{1,2}(?:\.\d+)?),(-?\d{1,3}(?:\.\d+)?)/.exec(hash || "");
    if (!m) return null;
    var lat = Number(m[1]), lon = Number(m[2]);
    if (!(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) return null;
    return { lat: lat, lon: lon, still: /(?:^#|&)still=1(?:&|$)/.test(hash) };
  }

  /** Shimoldan soat yo'nalishida burchak (radian). */
  function bearing(lat, lon, lat2, lon2) {
    var y = Math.sin((lon2 - lon) * DEG) * Math.cos(lat2 * DEG);
    var x = Math.cos(lat * DEG) * Math.sin(lat2 * DEG) - Math.sin(lat * DEG) * Math.cos(lat2 * DEG) * Math.cos((lon2 - lon) * DEG);
    var b = Math.atan2(y, x);
    return b < 0 ? b + TAU : b;
  }

  function run(o) {
    var pt = o.point;
    var reduce = !!o.still || !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var cv = null, ctx = null, raf = 0;
    var t0 = 0, res = null, endAt = Infinity, queue = [], found = 0, approxN = 0, finished = false, lastSent = 0;

    function post(msg) { try { o.send(msg); } catch (e) { /* e'tiborsiz */ } }
    function angle(now) { return (now - t0) / PERIOD * TAU; }

    function finish(ok) {
      if (finished) return;
      finished = true;
      cancelAnimationFrame(raf);
      queue.forEach(function (q) { o.reveal(q.p, q.approx); if (q.approx) approxN++; else found++; });
      queue = [];
      if (cv) {
        cv.style.opacity = "0";
        setTimeout(function () { if (cv && cv.parentNode) cv.parentNode.removeChild(cv); }, 380);
      }
      post({ type: "near_done", ok: ok !== false, exact: found, approx: approxN });
      if (o.onDone) o.onDone(ok !== false, res);
    }

    function schedule(d, a0) {
      var list = [];
      (d.exact || []).forEach(function (p) { list.push({ p: p, approx: false }); });
      (d.approx || []).forEach(function (p) { list.push({ p: p, approx: true }); });
      list.forEach(function (q) {
        var b = bearing(pt.lat, pt.lon, q.p.lat, q.p.lon);
        var head = ((a0 % TAU) + TAU) % TAU;
        q.at = a0 + ((b - head) % TAU + TAU) % TAU;
      });
      list.sort(function (x, y) { return x.at - y.at; });
      queue = list;
      endAt = a0 + TAU;   // natija kelgach — bitta to'liq aylanish
    }

    function draw(a) {
      var W = window.innerWidth, H = window.innerHeight, dpr = window.devicePixelRatio || 1;
      if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
        cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      var an = o.anchor();
      if (!an || !(an.r > 4)) return;
      var x = an.x, y = an.y, r = an.r;
      // radar ekrani: yengil fon, 500 m halqa, kesishgan chiziqlar
      ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fillStyle = "rgba(31,163,163,0.07)"; ctx.fill();
      ctx.lineWidth = 1; ctx.strokeStyle = "rgba(17,112,111,0.28)";
      ctx.beginPath(); ctx.arc(x, y, r * 0.5, 0, TAU); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x - r, y); ctx.lineTo(x + r, y); ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); ctx.stroke();
      // nur izi (konus gradient; eski brauzerda — bo'laklar)
      var head = a - Math.PI / 2;     // kanvasda 0 = sharq; shimol = -90°
      if (ctx.createConicGradient) {
        var g = ctx.createConicGradient(head - TRAIL, x, y);
        var f = TRAIL / TAU;
        g.addColorStop(0, "rgba(31,163,163,0)");
        g.addColorStop(f * 0.7, "rgba(31,163,163,0.22)");
        g.addColorStop(f, "rgba(31,163,163,0.46)");
        g.addColorStop(Math.min(1, f + 0.001), "rgba(31,163,163,0)");
        g.addColorStop(1, "rgba(31,163,163,0)");
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, head - TRAIL, head); ctx.closePath(); ctx.fill();
      } else {
        for (var i = 0; i < 24; i++) {
          ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, head - TRAIL * (i + 1) / 24, head - TRAIL * i / 24 + 0.01); ctx.closePath();
          ctx.fillStyle = "rgba(31,163,163," + (0.42 * Math.pow(1 - i / 24, 1.6)).toFixed(3) + ")";
          ctx.fill();
        }
      }
      // yetakchi chiziq
      ctx.lineWidth = 2.2; ctx.strokeStyle = "rgba(79,193,190,0.95)";
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + r * Math.cos(head), y + r * Math.sin(head)); ctx.stroke();
    }

    function frame(now) {
      if (finished) return;
      var a = angle(now);
      while (queue.length && queue[0].at <= a) {
        var q = queue.shift();
        o.reveal(q.p, q.approx);
        if (q.approx) approxN++; else found++;
      }
      if (now - lastSent > 90) { lastSent = now; post({ type: "near_found", n: found }); }
      if (a >= endAt) { finish(true); return; }
      if (!res && now - t0 > MAX_WAIT) { finish(false); return; }
      draw(a);
      raf = requestAnimationFrame(frame);
    }

    if (!reduce) {
      cv = document.createElement("canvas");
      cv.className = "nr-radar";
      cv.setAttribute("aria-hidden", "true");
      document.body.appendChild(cv);
      ctx = cv.getContext("2d");
      t0 = performance.now();
      post({ type: "near_start" });
      raf = requestAnimationFrame(frame);
    }

    fetch((o.api || "") + "/api/nearby", {
      method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store",
      body: JSON.stringify({ lat: pt.lat, lon: pt.lon, radius: 1000 })
    })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
      .then(function (d) {
        res = d;
        if (reduce) {
          (d.exact || []).forEach(function (p) { o.reveal(p, false); found++; });
          (d.approx || []).forEach(function (p) { o.reveal(p, true); approxN++; });
          finish(true);
        } else {
          schedule(d, angle(performance.now()));
        }
      })
      .catch(function () { finish(false); });
  }

  /** Masofa: 230 m / 1,2 km */
  function fmtDist(m, T) {
    return m < 1000 ? Math.round(m / 10) * 10 + " " + T.m : (Math.round(m / 100) / 10).toString().replace(".", ",") + " " + T.km;
  }

  window.NovdaNear = { parse: parse, run: run, bearing: bearing, fmtDist: fmtDist };
})();
