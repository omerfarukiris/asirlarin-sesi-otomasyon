// Kodla çizilen sahne: senaryodaki "kod" alanından bir hyperframes projesi yazar (index.html + gsap).
// Kullanım: node sahne.mjs <spec.json> <proje_klasoru>
//   harita: {"tur":"harita","baslik":"YAVUZ'UN SEFERİ","alt":"1516 – 1517","sure":7,
//            "noktalar":[{"ad":"İSTANBUL","yil":"","lon":28.98,"lat":41.01}, ...]}
//   sayi:   {"tur":"sayi","ust":"TAHTTA KALDIĞI SÜRE","sayi":8,"birim":"YIL","alt":"1512 – 1520","alt2":"…","sure":4.5}
// Render sırasında ağ kullanılmaz: harita önceden projekte edilir, gsap yerel kopyadan gelir.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { geoMercator, geoPath, geoGraticule } from 'd3-geo';
import { feature } from 'topojson-client';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const W = 1080, H = 1920;
// Kanalın görünümü: altın + mürekkep, Georgia (bulutta DejaVu Serif)
const GOLD = '#F2C14E', INK = '#0F0A05', SERIF = 'Georgia, "DejaVu Serif", serif';
// Yazıların duracağı alan: üstte Instagram arayüzü ve kanal etiketi, altta alt yazı bandı (render.SUB_Y=1180)
const SAFE = { x0: 70, x1: 1010, y0: 470, y1: 1160 };

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const upper = s => String(s ?? '').replace(/i/g, 'İ').replace(/ı/g, 'I').toUpperCase();
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

function head(dur, css) {
  return `<!doctype html>
<html lang="tr" data-resolution="portrait"><head><meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<script src="gsap.min.js"></script>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  html, body { width:${W}px; height:${H}px; overflow:hidden; background:#070503; }
  .clip { position:absolute; inset:0; }
  svg { position:absolute; inset:0; width:${W}px; height:${H}px; }
${css}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="${dur}" data-width="${W}" data-height="${H}">`;
}
const tail = js => `</div>
<script>
  window.__timelines = window.__timelines || {};
  const tl = gsap.timeline({ paused: true });
${js}
  window.__timelines["main"] = tl;
  tl.seek(0);
</script></body></html>`;

// ---------------------------------------------------------------- harita
function harita(spec) {
  let pts = (spec.noktalar || []).filter(p => isFinite(p.lon) && isFinite(p.lat)).slice(0, 5);
  if (pts.length < 2) throw new Error('harita en az 2 nokta ister');
  const DUR = clamp(+spec.sure || 7, 4, 10);
  const topo = JSON.parse(fs.readFileSync(path.join(HERE, 'node_modules/world-atlas/land-50m.json'), 'utf8'));
  const land = feature(topo, topo.objects.land);
  // noktalar çok yakınsa haritayı fazla büyütme: kutuyu en az ~5 derece yap
  let lons = pts.map(p => +p.lon), lats = pts.map(p => +p.lat);
  const cx = (Math.min(...lons) + Math.max(...lons)) / 2, cy = (Math.min(...lats) + Math.max(...lats)) / 2;
  const half = Math.max(3.5, 1.25 * Math.max((Math.max(...lons) - Math.min(...lons)) / 2, (Math.max(...lats) - Math.min(...lats)) / 2));
  const box = { type: 'MultiPoint', coordinates: [...pts.map(p => [+p.lon, +p.lat]), [cx - half, cy - half], [cx + half, cy + half]] };
  const proj = geoMercator().fitExtent([[90, 570], [990, 1110]], box);
  const gp = geoPath(proj).digits(0);
  const inView = poly => { const b = geoPath(proj).bounds({ type: 'Polygon', coordinates: poly });
    return b[1][0] > -200 && b[0][0] < W + 200 && b[1][1] > -200 && b[0][1] < H + 200; };
  for (const f of (land.features || [land])) if (f.geometry.type === 'MultiPolygon') f.geometry.coordinates = f.geometry.coordinates.filter(inView);
  const landD = gp(land), gratD = gp(geoGraticule().step([2, 2])());
  let xy = pts.map(p => proj([+p.lon, +p.lat]));
  const keep = xy.map((q, i) => !xy.slice(0, i).some(o => Math.hypot(o[0] - q[0], o[1] - q[1]) < 70));
  pts.splice(0, pts.length, ...pts.filter((_, i) => keep[i])); xy = xy.filter((_, i) => keep[i]);
  if (pts.length < 2) throw new Error('harita noktaları birbirine çok yakın');

  // her ayak hafif kavisli bir yürüyüş yolu (Catmull-Rom -> Bezier)
  const curve = q => { let d = `M${q[0][0].toFixed(1)},${q[0][1].toFixed(1)}`;
    for (let i = 0; i < q.length - 1; i++) {
      const p0 = q[Math.max(0, i - 1)], p1 = q[i], p2 = q[i + 1], p3 = q[Math.min(q.length - 1, i + 2)];
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6], c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += ` C${c1.map(v => v.toFixed(1))} ${c2.map(v => v.toFixed(1))} ${p2.map(v => v.toFixed(1))}`;
    } return d; };
  const legs = [], samples = [];
  for (let i = 0; i < xy.length - 1; i++) {
    const a = xy[i], b = xy[i + 1], dx = b[0] - a[0], dy = b[1] - a[1];
    const s = (i % 2 ? -1 : 1) * 0.12;
    const mid = [a[0] + dx / 2 - dy * s, a[1] + dy / 2 + dx * s];
    legs.push(curve([a, mid, b]));
    for (let k = 0; k <= 12; k++) { const t = k / 12, u = 1 - t;  // kaba örnekleme (etiket yerleşimi için)
      samples.push([u * u * a[0] + 2 * u * t * mid[0] + t * t * b[0], u * u * a[1] + 2 * u * t * mid[1] + t * t * b[1]]); }
  }

  // etiket yerleşimi: dört aday konum, güvenli alanda kalan ve rotadan/diğer etiketlerden en uzak olan seçilir
  const placed = [];
  const labels = pts.map((p, i) => {
    const name = upper(p.ad), year = esc(p.yil || '');
    const w = Math.max(name.length * 37, year.length * 29), h = (year ? 50 : 0) + 50;
    const [x, y] = xy[i];
    const yr = year ? 50 : 0;
    // ly = ad satırının taban çizgisi (noktaya göre); kutu: büyük harf ~36 px yukarı, yıl satırı altta
    const cands = [
      { side: 'above', dx: 0, ly: -40 - yr, anchor: 'middle', bx: x - w / 2 },
      { side: 'right', dx: 30, ly: 14, anchor: 'start', bx: x + 26 },
      { side: 'left', dx: -30, ly: 14, anchor: 'end', bx: x - 26 - w },
      { side: 'below', dx: 0, ly: 70, anchor: 'middle', bx: x - w / 2 },
    ].map(c => ({ ...c, by: y + c.ly - 36 }));
    let best = null;
    for (const c of cands) {
      const r = { x0: c.bx, y0: c.by, x1: c.bx + w, y1: c.by + h };
      let score = 0;
      const out = Math.max(0, SAFE.x0 - r.x0) + Math.max(0, r.x1 - SAFE.x1) + Math.max(0, SAFE.y0 - r.y0) + Math.max(0, r.y1 - SAFE.y1);
      score -= out * 20;
      const dist = Math.min(1e4, ...samples.filter(([sx, sy]) => Math.hypot(sx - x, sy - y) > 50).map(([sx, sy]) => Math.hypot(Math.max(r.x0 - sx, 0, sx - r.x1), Math.max(r.y0 - sy, 0, sy - r.y1))));
      score += Math.min(dist, 60) * 3 + Math.min(dist, 200) * 0.2;
      for (const o of placed) if (r.x0 < o.x1 && r.x1 > o.x0 && r.y0 < o.y1 && r.y1 > o.y0) score -= 1000;
      for (let k = 0; k < xy.length; k++) if (k !== i) { const [px, py] = xy[k];
        if (px > r.x0 - 20 && px < r.x1 + 20 && py > r.y0 - 20 && py < r.y1 + 20) score -= 500; }
      if (!best || score > best.score) best = { ...c, score, r };
    }
    if (process.env.KOD_DEBUG) console.error(name, best.side, Math.round(best.score));
    placed.push(best.r);
    return { name: esc(name), year, ...best };
  });

  const ptsSvg = labels.map((l, i) => `<g class="pt" id="p${i}" transform="translate(${xy[i][0].toFixed(1)},${xy[i][1].toFixed(1)})">
    <circle class="ring" r="14" fill="none" stroke="${GOLD}" stroke-width="4" opacity="0"/>
    ${i ? '<circle class="burst" r="14" fill="none" stroke="#E4342C" stroke-width="6" opacity="0"/>' : ''}
    <circle class="dot" r="13" fill="${GOLD}" stroke="${INK}" stroke-width="4"/>
    <text class="lbl" x="${l.dx}" y="${l.ly}" text-anchor="${l.anchor}">${l.name}</text>
    ${l.year ? `<text class="yr" x="${l.dx}" y="${l.ly + 50}" text-anchor="${l.anchor}">${l.year}</text>` : ''}
  </g>`).join('\n');
  const routes = legs.map((d, i) => `<path class="route-glow" id="r${i}g" d="${d}"/><path class="route" id="r${i}" d="${d}"/>`).join('\n');

  // zamanlama: ilk nokta, sonra her ayak çizilir ve varılan nokta belirir; son etiket en az ~1,8 sn ekranda kalır
  const n = legs.length, t0 = 0.4, hold = 1.8;
  const leg = Math.max(0.9, (DUR - t0 - 0.4 - hold) / n), draw = leg * 0.78;
  const beats = legs.map((_, i) => ({ start: t0 + 0.4 + i * leg, draw }));

  const css = `
  #root { position:relative; width:${W}px; height:${H}px; overflow:hidden;
          background: radial-gradient(ellipse 85% 60% at 50% 42%, #173040 0%, #0c1c26 50%, #04090d 100%); }
  #cam { transform-origin: 50% 42%; }
  .land { fill:url(#landGrad); stroke:rgba(242,193,78,.8); stroke-width:2.6; filter:url(#paper); }
  .coast { fill:none; stroke:rgba(242,193,78,.28); stroke-width:14; filter:url(#blur); }
  .grat { fill:none; stroke:rgba(160,200,215,.10); stroke-width:1.4; }
  .route { fill:none; stroke:${GOLD}; stroke-width:9; stroke-linecap:round; }
  .route-glow { fill:none; stroke:rgba(242,193,78,.35); stroke-width:26; stroke-linecap:round; filter:url(#blur); }
  .lbl { font-family:${SERIF}; font-weight:700; font-size:50px; fill:#fff; stroke:${INK}; stroke-width:11px; paint-order:stroke; letter-spacing:1px; }
  .yr { font-family:${SERIF}; font-weight:700; font-size:44px; fill:${GOLD}; stroke:${INK}; stroke-width:10px; paint-order:stroke; }
  #head { fill:#fff7dc; filter:url(#blur2); }
  #vig { position:absolute; inset:0; background: radial-gradient(ellipse 80% 70% at 50% 42%, transparent 60%, rgba(0,0,0,.45) 100%); }
  #title { position:absolute; top:290px; left:60px; right:60px; text-align:center; font-family:${SERIF}; font-weight:700; }
  #title .t { font-size:66px; color:${GOLD}; letter-spacing:2px; -webkit-text-stroke:3px ${INK}; paint-order:stroke fill; text-shadow:0 6px 24px rgba(0,0,0,.8); }
  #title .s { margin-top:10px; font-size:36px; color:#fff; text-shadow:0 3px 12px #000; }`;
  const body = `
  <div id="map" class="clip" data-start="0" data-duration="${DUR}" data-track-index="0">
    <div id="cam" class="clip">
      <div id="vig"></div>
      <svg viewBox="0 0 ${W} ${H}">
        <defs>
          <radialGradient id="landGrad" cx="50%" cy="35%" r="70%"><stop offset="0" stop-color="#8a6c44"/><stop offset="1" stop-color="#4d3a22"/></radialGradient>
          <filter id="paper" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="7" result="n"/><feColorMatrix in="n" type="saturate" values="0" result="g"/><feComponentTransfer in="g" result="g2"><feFuncA type="linear" slope=".18"/></feComponentTransfer><feComposite in="g2" in2="SourceGraphic" operator="in" result="tex"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="tex"/></feMerge></filter>
          <filter id="blur"><feGaussianBlur stdDeviation="8"/></filter>
          <filter id="blur2"><feGaussianBlur stdDeviation="3"/></filter>
        </defs>
        <path class="grat" d="${gratD}"/>
        <path class="coast" d="${landD}"/>
        <path class="land" d="${landD}"/>
        ${routes}
        <circle id="head" r="12" cx="-50" cy="-50" opacity="0"/>
        ${ptsSvg}
      </svg>
    </div>
    <div id="title"><div class="t">${esc(upper(spec.baslik || ''))}</div><div class="s">${esc(spec.alt || '')}</div></div>
  </div>`;
  const js = `
  const B = ${JSON.stringify(beats)};
  tl.fromTo("#cam", {scale:1.16}, {scale:1.0, duration:${DUR}, ease:"sine.out"}, 0);
  tl.fromTo("svg", {opacity:0.85}, {opacity:1, duration:0.5, ease:"power2.out"}, 0);
  tl.fromTo("#title", {scale:1.04}, {scale:1, duration:0.8, ease:"power3.out"}, 0);
  gsap.set(".pt", {opacity:0});
  const head = document.getElementById("head");
  function pop(i, t, burst){
    const sel = "#p" + i;
    tl.fromTo(sel, {opacity:0, scale:0.4, transformOrigin:"0 0"}, {opacity:1, scale:1, duration:0.45, ease:"back.out(2.2)"}, t);
    tl.fromTo(sel+" .ring", {attr:{r:14}, opacity:0.9}, {immediateRender:false, attr:{r:70}, opacity:0, duration:1.1, ease:"power2.out"}, t);
    if (burst) tl.fromTo(sel+" .burst", {attr:{r:14}, opacity:1}, {immediateRender:false, attr:{r:110}, opacity:0, duration:0.9, ease:"expo.out"}, t);
  }
  pop(0, ${t0}, false);
  B.forEach((b, i) => {
    const p = document.getElementById("r"+i), pg = document.getElementById("r"+i+"g"), L = p.getTotalLength();
    [p,pg].forEach(e => gsap.set(e, {strokeDasharray:L, strokeDashoffset:L, opacity:0}));
    tl.set([p,pg], {opacity:1}, b.start);
    tl.to([p,pg], {strokeDashoffset:0, duration:b.draw, ease:"power1.inOut"}, b.start);
    const o = {k:0};
    tl.fromTo(o, {k:0}, {...(i ? {immediateRender:false} : {}), k:1, duration:b.draw, ease:"power1.inOut",
      onUpdate(){ const q = p.getPointAtLength(L*o.k); head.setAttribute("cx", q.x); head.setAttribute("cy", q.y); }}, b.start);
    tl.set(head, {opacity:1}, b.start); tl.to(head, {opacity:0, duration:0.25}, b.start + b.draw);
    pop(i+1, b.start + b.draw - 0.05, true);
  });
  tl.to({}, {duration:0.01}, ${DUR} - 0.01);`;
  return { html: head(DUR, css) + body + tail(js), dur: DUR };
}

// ---------------------------------------------------------------- sayı kartı
function sayi(spec) {
  const DUR = clamp(+spec.sure || 4.5, 3, 8);
  const to = +spec.sayi;
  if (!isFinite(to)) throw new Error('sayi alanı sayı olmalı');
  const isYear = Number.isInteger(to) && to >= 600 && to <= 2100;   // yıl: binlik ayıraç yok, yakından sayar
  const from = isYear ? to - 25 : 0;
  const countDur = clamp(DUR * 0.3, 0.9, 1.6);
  let s = 12345; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;   // sabit tohumlu altın tozu
  const dust = Array.from({ length: 46 }, () => ({ x: rnd() * W, y: 200 + rnd() * 1100, r: 1.5 + rnd() * 3.5, a: .25 + rnd() * .6, dy: -(40 + rnd() * 120) }));
  const dustSvg = dust.map((d, i) => `<circle id="d${i}" cx="${d.x.toFixed(0)}" cy="${d.y.toFixed(0)}" r="${d.r.toFixed(1)}" fill="${GOLD}" opacity="${d.a.toFixed(2)}"/>`).join('');
  const digits = String(Math.round(Math.abs(to))).length;
  const numSize = digits <= 2 ? 330 : digits === 3 ? 290 : digits === 4 ? 250 : digits <= 6 ? 190 : 150;
  const fmt = v => isYear ? String(Math.round(v)) : Math.round(v).toLocaleString('tr-TR');
  const css = `
  #root { position:relative; width:${W}px; height:${H}px; overflow:hidden;
          background: radial-gradient(ellipse 70% 45% at 50% 40%, #2b1d0e 0%, #120b05 60%, #050302 100%); }
  #wrap { position:absolute; left:60px; right:60px; top:380px; text-align:center; font-family:${SERIF}; font-weight:700; }
  #pre { font-size:42px; color:#fff; letter-spacing:6px; text-shadow:0 3px 14px #000; }
  #num { font-size:${numSize}px; line-height:1; margin-top:30px; color:${GOLD};
         text-shadow: 0 0 60px rgba(242,193,78,.45), 0 10px 30px rgba(0,0,0,.9); font-variant-numeric: lining-nums tabular-nums; }
  #unit { font-size:${String(spec.birim || '').length > 8 ? 64 : 96}px; color:${GOLD}; letter-spacing:10px; margin-top:6px; text-shadow:0 6px 22px #000; }
  .rule { width:520px; height:3px; margin:34px auto 0; background:linear-gradient(90deg,transparent,${GOLD},transparent); }
  #post { margin-top:30px; font-size:50px; color:#fff; text-shadow:0 3px 14px #000; }
  #post2 { margin-top:12px; font-size:36px; color:rgba(255,255,255,.78); text-shadow:0 3px 14px #000; }
  #vig { position:absolute; inset:0; background: radial-gradient(ellipse 80% 70% at 50% 40%, transparent 50%, rgba(0,0,0,.8) 100%); }`;
  const body = `
  <div id="scene" class="clip" data-start="0" data-duration="${DUR}" data-track-index="0">
    <div id="vig"></div>
    <svg viewBox="0 0 ${W} ${H}"><g>${dustSvg}</g></svg>
    <div id="wrap">
      <div id="pre">${esc(upper(spec.ust || ''))}</div>
      <div id="num">${fmt(from)}</div>
      <div id="unit">${esc(upper(spec.birim || ''))}</div>
      <div class="rule"></div>
      <div id="post">${esc(spec.alt || '')}</div>
      <div id="post2">${esc(spec.alt2 || '')}</div>
    </div>
  </div>`;
  const a = countDur + 0.25;
  const js = `
  ${JSON.stringify(dust.map(d => d.dy))}.forEach((dy,i) => tl.fromTo("#d"+i, {y:0}, {y:dy, duration:${DUR}, ease:"none"}, 0));
  tl.fromTo("#wrap", {scale:1.06}, {scale:1, duration:${DUR}, ease:"sine.out"}, 0);
  tl.fromTo("#pre", {opacity:0.25, y:-16}, {opacity:1, y:0, duration:0.7, ease:"power3.out"}, 0);
  const num = document.getElementById("num"), o = {v:${from}};
  const fmt = ${isYear ? 'v => String(Math.round(v))' : 'v => Math.round(v).toLocaleString("tr-TR")'};
  tl.fromTo(o, {v:${from}}, {v:${to}, duration:${countDur}, ease:"power2.out", onUpdate(){ num.textContent = fmt(o.v); }}, 0.25);
  tl.fromTo("#num", {scale:0.86, opacity:0.4}, {scale:1, opacity:1, duration:0.6, ease:"power3.out"}, 0.2);
  tl.fromTo("#num", {scale:1.08}, {immediateRender:false, scale:1, duration:0.35, ease:"back.out(3)"}, ${a});
  tl.fromTo("#unit", {opacity:0, y:24}, {opacity:1, y:0, duration:0.5, ease:"power3.out"}, ${a - 0.05});
  tl.fromTo(".rule", {scaleX:0}, {scaleX:1, duration:0.6, ease:"power2.out"}, ${a + 0.1});
  tl.fromTo("#post", {opacity:0, y:20}, {opacity:1, y:0, duration:0.5, ease:"power3.out"}, ${a + 0.25});
  tl.fromTo("#post2", {opacity:0, y:20}, {opacity:1, y:0, duration:0.5, ease:"power3.out"}, ${a + 0.4});`;
  return { html: head(DUR, css) + body + tail(js), dur: DUR };
}

// ---------------------------------------------------------------- giriş
const [, , specPath, outDir] = process.argv;
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const make = { harita, sayi }[spec.tur];
if (!make) throw new Error(`bilinmeyen kod sahnesi: ${spec.tur}`);
const { html, dur } = make(spec);
fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(path.join(outDir, 'index.html'), html);
fs.copyFileSync(path.join(HERE, 'node_modules/gsap/dist/gsap.min.js'), path.join(outDir, 'gsap.min.js'));
fs.writeFileSync(path.join(outDir, 'meta.json'), JSON.stringify({ id: 'kodsahne', name: 'kodsahne' }));
fs.writeFileSync(path.join(outDir, 'hyperframes.json'), JSON.stringify({ paths: { blocks: 'compositions', components: 'compositions/components', assets: 'assets' } }));
console.log(JSON.stringify({ ok: true, dur }));
