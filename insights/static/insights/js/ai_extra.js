(() => {
  const {D, S, nf, money, esc, kc, C, GRID, TABS} = window.AI;
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const badge = ok => `<span class="${ok ? 'pass' : 'fail'}">${ok ? '✓ Good' : '⚠ Be careful'}</span>`;
  const SEG_COL = {'Champions': C.green, 'Regulars': C.sky, 'At risk / dormant': C.coral};

  // ====================== SUPPLIER ORDERS ======================
  const os = {lead: 7, cover: 14, medium: false};
  const ordQty = p => Math.max(0, Math.ceil(p.daily * (os.lead + os.cover) - Math.max(p.balance, 0)));
  function buildOrders() {
    const wanted = new Set(os.medium ? ['out', 'high', 'medium'] : ['out', 'high']), by = {};
    S.products.filter(p => wanted.has(p.level) && p.daily >= 0.1).forEach(p => {
      const q = ordQty(p); if (!q) return;
      const k = p.supplier || '— no supplier on record —';
      (by[k] ||= {name: k, email: p.email || '', lines: [], units: 0, cost: 0});
      by[k].lines.push({...p, q, line: q * (p.cost || 0)}); by[k].units += q; by[k].cost += q * (p.cost || 0);
    });
    return Object.values(by).sort((a, b) => b.cost - a.cost);
  }
  const orderText = o => `Hello,\n\nPlease prepare the following order:\n\n` + o.lines.slice(0, 60).map(l => `- ${l.name}: ${l.q} units`).join('\n') +
    (o.lines.length > 60 ? `\n... and ${o.lines.length - 60} more lines (see attached CSV)` : '') + `\n\nTotal: ${o.units} units.\nThank you.`;
  // ====================== CUSTOMER SEGMENTS ======================
  // ====================== PRODUCT SEGMENTS ======================
  const PCOL = ['#1A9D78', '#4FA3F7', '#F2A541', '#FF6B57', '#5B6CF2', '#22B8CF'];
  function productsTab() {
    const P = D.products, col = {}; P.segments.forEach((s, i) => col[s.name] = PCOL[i % PCOL.length]);
    const star = P.segments[0], fade = P.segments.find(s => s.name.startsWith('Fading'));
    $('#p-kpis').innerHTML = kc('Products analysed', nf(P.n_products), 'sold at least 3 times', C.blue) + kc('Groups found', nf(P.k), 'products that sell in a similar way', C.green) +
      kc(`${esc(star.name)}`, nf(star.share, 0) + ' % of revenue', `${nf(star.products)} products`, C.amber) + kc('Fading products', fade ? nf(fade.products) : '—', fade ? `no sale for about ${nf(fade.median_recency)} days` : '', C.coral);
    $('#p-lanes').innerHTML = P.segments.map(s => { const top = P.products.filter(p => p.segment === s.name).slice(0, 6);
      return `<div class="lane" style="--c:${col[s.name]}"><div class="lane-info"><h4>${esc(s.name)}</h4><p>${esc(s.text)}</p><div class="lane-bar"><i style="width:${Math.min(100, s.share)}%"></i></div>
        <small><b>${nf(s.products)}</b> products · <b>${nf(s.share, 0)}%</b> of revenue · median ${nf(s.median_qty)} units</small></div>
        <div class="lane-items">${top.map(p => `<figure>${miniBottle(p.name, 'sm')}<figcaption>${esc(p.name)}<small>${nf(p.qty)} units</small></figcaption></figure>`).join('')}</div><div class="lane-board"></div></div>`; }).join('');
    new Chart($('#p-scatter'), {type: 'scatter', data: {datasets: P.segments.map(s => ({label: s.name, data: P.points.filter(p => p[2] === s.name).map(p => ({x: p[0], y: p[1]})), backgroundColor: col[s.name] + '99', pointRadius: 3.5}))},
      options: {scales: {x: {grid: GRID, ticks: {display: false}}, y: {grid: GRID, ticks: {display: false}}}, plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 8}}}}});
    $('#p-note').textContent = 'Each dot is a product. Products that sell in a similar way (volume, number of selling days, recent activity) sit close together and share a colour.';
    let f = 'all', q = ''; const tb = $('#p-table tbody');
    $('#p-filter').innerHTML = ['all', ...P.segments.map(s => s.name)].map((n, i) => `<button data-s="${esc(n)}" class="${i ? '' : 'on'}">${i ? esc(n) : 'All'}</button>`).join('');
    const draw = () => { tb.innerHTML = P.products.filter(p => (f === 'all' || p.segment === f) && (!q || p.name.toLowerCase().includes(q))).slice(0, 150).map(p =>
      `<tr><td><b>${esc(p.name)}</b></td><td><span class="dotc" style="background:${col[p.segment]}"></span>${esc(p.segment)}</td><td class="r">${nf(p.qty)}</td><td class="r">${nf(p.days)}</td><td class="r">${nf(p.recency)}</td></tr>`).join(''); };
    $$('#p-filter button').forEach(b => b.addEventListener('click', () => { f = b.dataset.s; $$('#p-filter button').forEach(x => x.classList.toggle('on', x === b)); draw(); }));
    $('#p-search').addEventListener('input', e => { q = e.target.value.trim().toLowerCase(); draw(); });
    draw();
  }

  // ====================== RECOMMENDATIONS ======================
  const SHAPES = [[/CREME|CRÈME|CREAM|BAUME|MASQUE|POMMADE|ONGUENT|MOUSSE|SERUM|GEL /i, 'tube'], [/COMP|GELULE|CAPS|SIROP|AMP|SACHET|B\/|B\d\d|\*/i, 'pill'], [/SHAMP|LOTION|SPRAY|HUILE|EAU|SOL|DEO|MICELL|CONDITION/i, 'pump']];
  const BODY = [['#ffc062', '#d27a1f'], ['#7fc0ff', '#1e6fd9'], ['#6fe0d1', '#14a39a'], ['#ff9e8f', '#e0523f'], ['#a9b4ff', '#5b6cf2']];
  const hash = s => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
  function wrap(name, n = 11, max = 4) {
    const words = name.replace(/[^\w+%.\/ -]/g, '').split(/\s+/).filter(Boolean), lines = [''];
    for (const w of words) { const cur = lines[lines.length - 1]; if ((cur + ' ' + w).trim().length <= n || !cur) lines[lines.length - 1] = (cur + ' ' + w).trim(); else lines.push(w); }
    const out = lines.slice(0, max).map(l => l.length > n + 2 ? l.slice(0, n + 1) + '…' : l); if (lines.length > max) out[max - 1] = out[max - 1].replace(/…?$/, '…'); return out;
  }
  function bottleSVG(name) {
    const shape = (SHAPES.find(([re]) => re.test(name)) || [0, 'box'])[1], [c1, c2] = BODY[hash(name) % BODY.length], id = 'g' + hash(name + shape);
    const maxL = shape === 'tube' ? 3 : 4, t = wrap(name, shape === 'tube' ? 10 : 11, maxL), y0 = {tube: 88, pill: 97, pump: 99, box: 90}[shape];
    const text = t.map((l, i) => `<text x="60" y="${y0 + i * 10}" text-anchor="middle" font-size="8.8" font-weight="600" fill="#0b2a4a" font-family="Poppins,Arial,sans-serif">${esc(l.toUpperCase())}</text>`).join('');
    const defs = `<defs><linearGradient id="${id}" x1="0" x2="1"><stop offset="0" stop-color="${c2}"/><stop offset=".4" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>`;
    const cross = (y, col) => `<path d="M60 ${y - 8}v16M52 ${y}h16" stroke="${col}" stroke-width="5" stroke-linecap="round"/>`;
    let body = '';
    if (shape === 'pill') body = `<rect x="14" y="44" width="92" height="96" rx="16" fill="url(#${id})"/><rect x="22" y="14" width="76" height="34" rx="9" fill="#eef3fa"/><path d="M32 20v22M44 20v22M56 20v22M68 20v22M80 20v22M92 20v22" stroke="#b9c9e0" stroke-width="2.5"/><rect x="22" y="62" width="76" height="70" rx="8" fill="#fff"/>${cross(73, '#1e6fd9')}`;
    else if (shape === 'tube') body = `<path d="M24 36h72l-8 98H32z" fill="url(#${id})"/><rect x="40" y="8" width="40" height="30" rx="7" fill="#eef3fa"/><path d="M28 134h64" stroke="#fff" stroke-opacity=".6" stroke-width="5" stroke-dasharray="4 3"/><path d="M33 58h54l-3 52H36z" fill="#fff"/>${cross(68, '#1e6fd9').replace('stroke-width="5"', 'stroke-width="4"')}`;
    else if (shape === 'pump') body = `<rect x="52" y="6" width="26" height="14" rx="4" fill="#9db3d1"/><path d="M78 12h18v8H70" stroke="#9db3d1" stroke-width="5" fill="none"/><rect x="46" y="20" width="28" height="22" rx="5" fill="#eef3fa"/><rect x="18" y="40" width="84" height="100" rx="20" fill="url(#${id})"/><rect x="26" y="62" width="68" height="68" rx="8" fill="#fff"/>${cross(76, '#1e6fd9')}`;
    else body = `<path d="M96 30l14-8v104l-14 8z" fill="${c2}"/><rect x="12" y="30" width="84" height="104" rx="6" fill="url(#${id})"/><rect x="20" y="40" width="68" height="84" rx="6" fill="#fff"/><circle cx="54" cy="56" r="0"/>${cross(60, '#1e6fd9')}`;
    const tx = shape === 'box' ? text.replace(/x="60"/g, 'x="54"') : text;
    return `<svg viewBox="0 0 120 150" class="bottle" role="img" aria-label="${esc(name)}">${defs}<ellipse cx="60" cy="144" rx="42" ry="5" fill="#04122e" opacity=".15"/>${body}${tx}</svg>`;
  }
  function basketSVG(a, b) {
    const fit = (n, x, y, w) => bottleSVG(n).replace('class="bottle"', `x="${x}" y="${y}" width="${w}" height="${w * 1.25}"`);
    return `<svg viewBox="0 -24 380 294" class="basket" role="img" aria-label="Two products in a basket"><defs><linearGradient id="wk" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#e0b278"/><stop offset="1" stop-color="#a8743a"/></linearGradient></defs>
      <ellipse cx="190" cy="258" rx="150" ry="9" fill="#04122e" opacity=".18"/><path d="M78 160 C78 20 302 20 302 160" fill="none" stroke="#8a5a2b" stroke-width="9" stroke-linecap="round"/>
      ${fit(a, 48, -16, 132)}${fit(b, 200, -16, 132)}
      <path d="M36 150 H344 L318 250 H62 Z" fill="url(#wk)"/><rect x="28" y="140" width="324" height="20" rx="10" fill="#c58b4e"/>
      <g stroke="#8a5a2b" stroke-opacity=".35" stroke-width="3"><path d="M52 176 H328M58 200 H322M64 224 H316"/><path d="M100 160 L92 248M150 160 L146 248M200 160 V250M250 160 L254 248M300 160 L308 248"/></g></svg>`;
  }
  function recsTab() {
    const R = D.recs, rules = R.rules;
    const uniqPairs = rules.filter((r, i, arr) => arr.findIndex(x => [x.a, x.b].sort().join('|') === [r.a, r.b].sort().join('|')) === i);
    $('#r-kpis').innerHTML = [['🧺', nf(R.transactions), 'baskets studied'], ['🛍️', nf(R.multi_item), 'baskets with several products'], ['💡', nf(uniqPairs.length), 'product pairs worth suggesting']]
      .map(([i, n, t]) => `<div class="sc"><span>${i}</span><b>${n}</b><small>${t}</small></div>`).join('');
    const top = uniqPairs[0];
    if (top) $('#r-feature').innerHTML = `<div class="feat-text"><span class="ribbon">⭐ Pair of the moment</span><h3>${esc(top.a)} <em>+</em> ${esc(top.b)}</h3>
      <p><b>${nf(top.confidence * 100)}%</b> of the shoppers who buy the first product also take the second, seen in <b>${nf(top.count)}</b> baskets.</p>
      <div class="feat-tips"><span>💬 Suggest it at the counter</span><span>🎁 Make a bundle offer</span><span>🧲 Put them side by side</span></div></div><div class="feat-art">${basketSVG(top.a, top.b)}</div>`;
    // popular brands as quick filters
    const words = {}; rules.forEach(r => new Set([...r.a.split(/\s+/), ...r.b.split(/\s+/)]).forEach(w => { if (/^[A-Z]{4,}$/.test(w)) words[w] = (words[w] || 0) + 1; }));
    const brands = Object.entries(words).filter(([w, n]) => n >= 4 && !['COMPRIMES', 'GELULES', 'CREME', 'SHAMP', 'SHAMPOOING', 'MASQUE', 'LAIT', 'ROSE', 'BLEU', 'SERUM', 'SUPER', 'PURIFIANT', 'LISSANT', 'NETTOYANT', 'HYDRA', 'ACTIVE', 'ECRAN', 'SOIN', 'APRES', 'GENTLE', 'KIDS', 'MOUSSE', 'BAUME'].includes(w)).sort((a, b) => b[1] - a[1]).slice(0, 7).map(([w]) => w);
    const chips = $('#r-chips'); chips.innerHTML = brands.map(w => `<button data-b="${esc(w)}">${esc(w)}</button>`).join('');
    const tb = $('#r-table tbody'), cards = $('#r-cards'), box = $('#r-search'); let q = '';
    const draw = () => {
      const all = rules.filter(r => !q || (r.a + ' ' + r.b).toLowerCase().includes(q));
      const seen = new Set(), uniq = all.filter(r => { const k = [r.a, r.b].sort().join('|'); if (seen.has(k) && !q) return false; seen.add(k); return true; });
      cards.innerHTML = uniq.slice(q ? 0 : 1, q ? 12 : 13).map((r, i) => `<article class="rec"><span class="pick">${q ? '' : i < 3 ? '🔥 Top pick' : '👍 Good match'}</span><div class="rec-pair"><figure>${bottleSVG(r.a)}<figcaption>${esc(r.a)}</figcaption></figure><div class="rec-arrow"><span>also buy</span>➜</div><figure>${bottleSVG(r.b)}<figcaption>${esc(r.b)}</figcaption></figure></div>
        <div class="match"><div class="meter2"><i style="width:${r.confidence * 100}%"></i></div><p><b>${nf(r.confidence * 100)}%</b> of the shoppers who buy the first also take the second <span>· ${nf(r.count)} baskets</span></p></div>
        <button class="mini" data-offer="${esc(r.a)}|${esc(r.b)}">🎁 Copy bundle idea</button></article>`).join('') || '<div class="panel empty">No suggestion found for this product yet.</div>';
      $$('[data-offer]', cards).forEach(b => b.addEventListener('click', async () => { const [x, y] = b.dataset.offer.split('|');
        await navigator.clipboard?.writeText(`Bundle idea: ${x} + ${y}. Shoppers who buy the first very often take the second too.`); b.textContent = '✓ Copied'; setTimeout(() => b.textContent = '🎁 Copy bundle idea', 1500); }));
      tb.innerHTML = all.slice(0, q ? 60 : 40).map(r => `<tr><td><b>${esc(r.a)}</b></td><td>${esc(r.b)}</td><td class="r">${nf(r.count)} baskets</td><td class="r"><div class="riskbar" style="min-width:110px"><div class="track"><i style="width:${r.confidence * 100}%;background:${C.green}"></i></div><span>${nf(r.confidence * 100)}%</span></div></td></tr>`).join('');
    };
    box.addEventListener('input', e => { q = e.target.value.trim().toLowerCase(); $$('button', chips).forEach(b => b.classList.toggle('on', b.dataset.b.toLowerCase() === q)); draw(); });
    $$('button', chips).forEach(b => b.addEventListener('click', () => { const on = b.classList.contains('on'); box.value = on ? '' : b.dataset.b; box.dispatchEvent(new Event('input')); }));
    draw();
    $('#r-note').textContent = `These ideas come from ${nf(R.transactions)} past baskets. Most baskets hold a single product, so even the best pairs appear in only a small share of baskets: use them as helpful suggestions, not as rules. Pictures are illustrations made from the product name, not real photos.`;
  }

  // ====================== ANOMALIES (+ suspicious purchasing, + manual review) ======================
  function anomaliesTab() {
    const A = D.anomalies, X = D.suspicious, q = A.quantity, s = A.stopped;
    let cs = 'quantity', medOnly = false;
    const store = { get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} } };
    const WHY = {'quantity per purchase': 'Very large quantity per order', 'repeated same-day purchases': 'Bought several times the same day', 'very short intervals': 'Bought again very quickly', 'purchase frequency': 'Buys very often', 'total quantity': 'Very large total quantity'};
    const key = (c, r) => `review:${c}:${r.customer}|${r.product}`;
    const list = () => cs === 'suspicious' ? X.items.filter(r => !medOnly || r.medical) : A[cs].items;
    const kpis = () => {
      const rev = list().map(r => store.get(key(cs, r))).filter(Boolean), ok = rev.filter(v => v === 'y').length;
      $('#a-kpis').innerHTML = kc('Unusually large orders', nf(q.flagged), `${nf(q.rate, 1)} % of ${nf(q.points)} customer-product combinations`, C.amber) + kc('Customers who stopped', nf(s.flagged), `${nf(s.rate, 1)} % of ${nf(s.points)} regular combinations`, C.coral) +
        kc('Suspicious purchasing', nf(X.flagged), `${nf(X.rate, 1)} % of ${nf(X.points)} combinations · ${nf(X.medical_flagged)} on medicines`, C.indigo) +
        kc('Your review of this list', rev.length ? nf(ok / rev.length * 100, 0) + ' % confirmed' : 'Not reviewed yet', rev.length ? `${ok} confirmed out of ${rev.length} reviewed` : 'confirm or dismiss each case', C.green);
    };
    const box = $('#a-cases');
    const draw = () => {
      const it = list(), sus = cs === 'suspicious', mx = Math.max(...it.map(r => r.metric), 1);
      box.innerHTML = it.map((r, i) => { const v = store.get(key(cs, r)), pct = Math.max(8, r.metric / mx * 100), hot = pct > 66;
        return `<article class="case ${v === 'y' ? 'is-y' : v === 'n' ? 'is-n' : ''}" data-i="${i}"><div class="case-top"><span class="case-no">CASE ${String(i + 1).padStart(3, '0')}</span>${sus ? `<span class="rsn">${esc(WHY[r.reason] || r.reason)}</span>` : `<span class="rsn">${nf(r.metric, 1)}×</span>`}${r.medical ? '<span class="rsn med">medicine</span>' : ''}</div>
          <h4>${esc(r.customer)}</h4><p class="case-prod">${esc(r.product)}</p><p class="case-detail">${esc(r.detail)}</p>
          <div class="sevbar ${hot ? 'hot' : ''}"><i style="width:${pct}%"></i><span>severity</span></div>
          <div class="case-actions"><button data-v="y" class="${v === 'y' ? 'on' : ''}">✓ Real</button><button data-v="n" class="${v === 'n' ? 'on' : ''}">✗ False alarm</button></div></article>`; }).join('') || '<p class="muted" style="padding:20px">Nothing flagged.</p>';
      $$('.case-actions button', box).forEach(b => b.addEventListener('click', () => { const r = it[+b.closest('.case').dataset.i], k = key(cs, r); store.set(k, store.get(k) === b.dataset.v ? null : b.dataset.v); draw(); kpis(); }));
      $('#a-hint').textContent = cs === 'quantity' ? 'Severity compares this order size with the normal order size for that product.' :
        cs === 'stopped' ? 'Severity compares the silence with how often this customer normally buys the product.' :
        `These customers buy in a way that stands out from everyone else. ${X.excluded_note} “Medicine” is guessed from the product name. A flag is a reason to take a look, not proof of anything. Your choices are saved in this browser.`;
      $('#a-med-wrap').hidden = !sus;
    };
    $$('#a-case button').forEach(b => b.addEventListener('click', () => { cs = b.dataset.c; $$('#a-case button').forEach(x => x.classList.toggle('on', x === b)); draw(); kpis(); }));
    $('#a-med').addEventListener('change', e => { medOnly = e.target.checked; draw(); kpis(); });
    draw(); kpis();
  }


  // ====================== SHARED NEW-LOOK HELPERS ======================
  const miniBottle = (name, cls = 'sm') => bottleSVG(name).replace('class="bottle"', `class="bottle ${cls}"`);
  function gauge(v, max, target, label, sub, lower = false, fmt = x => nf(x, 2)) {
    const R = 58, L = Math.PI * R, fr = Math.max(0, Math.min(1, v / max)), ok = target == null ? true : (lower ? v < target : v >= target), col = ok ? C.green : C.amber;
    const ang = target == null ? null : Math.PI * (1 - Math.min(1, target / max)), tx = a => 80 + a * Math.cos(ang), ty = a => 82 - a * Math.sin(ang);
    return `<div class="gauge"><svg viewBox="0 0 160 100"><path d="M22 82 A${R} ${R} 0 0 1 138 82" fill="none" stroke="#e8eff8" stroke-width="13" stroke-linecap="round"/>
      <path d="M22 82 A${R} ${R} 0 0 1 138 82" fill="none" stroke="${col}" stroke-width="13" stroke-linecap="round" stroke-dasharray="${fr * L} ${L}" class="garc"/>
      ${ang === null ? '' : `<line x1="${tx(46)}" y1="${ty(46)}" x2="${tx(70)}" y2="${ty(70)}" stroke="#0b2a4a" stroke-width="2.5" stroke-linecap="round"/>`}
      <text x="80" y="76" text-anchor="middle" font-size="22" font-weight="700" fill="#0b2a4a" font-family="Poppins,sans-serif">${fmt(v)}</text></svg>
      <h4>${label}</h4><small>${sub}</small>${target == null ? '' : `<span class="${ok ? 'pass' : 'fail'}">${ok ? '✓ Good' : '⚠ Be careful'}</span>`}</div>`;
  }
  const origQuality = TABS.quality;
  TABS.quality = () => {
    origQuality();
    const m = S.metrics, F = D.forecast.metrics.revenue, A = D.anomalies, pct = x => nf(x * 100, 0) + '%';
    const worst = Math.max(A.quantity.rate, A.stopped.rate, D.suspicious.rate), word = x => x >= 0.5 ? 'Very clear' : x >= 0.4 ? 'Clear' : 'Fair';
    $('#q-gauges').innerHTML =
      gauge(F.gain_pct, 40, 15, 'Sales forecast', 'better than using a simple average', false, x => nf(x, 0) + '%') +
      gauge(m.recall, 1, S.targets.recall, 'Shortages caught', 'of real shortages were warned about', false, pct) +
      gauge(m.precision, 1, null, 'Alerts that were real', `about 1 alert in ${Math.max(1, Math.round(1 / Math.max(m.precision, .01)))} is a real shortage`, false, pct) +
      gauge(D.segments.silhouette, 1, D.segments.target_silhouette, 'Customer groups', 'how clearly customers separate', false, word) +
      gauge(D.products.silhouette, 1, null, 'Product groups', 'how clearly products separate', false, word) +
      gauge(worst, 10, A.target_rate, 'Orders flagged as unusual', 'only a small share is flagged on purpose', true, x => nf(x, 1) + '%');
  };

  // ====================== STOCKOUT: the critical shelf ======================
  const origStock = TABS.stockout;
  TABS.stockout = () => {
    origStock();
    const top = S.products.filter(p => (p.level === 'out' || p.level === 'high') && p.daily >= 1).sort((a, b) => b.daily - a.daily).slice(0, 10);
    $('#s-shelf').innerHTML = top.map(p => { const out = p.level === 'out', days = Math.min(14, p.cover || 0);
      return `<figure class="${out ? 'empty' : ''}">${out ? '<span class="tag out">EMPTY</span>' : `<span class="tag">${Math.round(p.prob * 100)}% risk</span>`}${miniBottle(p.name, 'md')}
        <div class="meter"><i style="width:${out ? 0 : Math.max(6, days / 14 * 100)}%"></i></div><figcaption><b>${esc(p.name)}</b><small>${out ? 'sells' : 'lasts ~' + nf(p.cover, 0) + ' days ·'} ${nf(p.daily, 1)}/day</small></figcaption></figure>`; }).join('') || '<p class="muted">Nothing critical right now.</p>';
  };

  // ====================== ORDERS: purchase slips ======================
  function ordersTab() {
    const body = $('#o-list'), today = new Date().toLocaleDateString('en-GB');
    const render = () => {
      const orders = buildOrders();
      const units = orders.reduce((a, o) => a + o.units, 0), cost = orders.reduce((a, o) => a + o.cost, 0), lines = orders.reduce((a, o) => a + o.lines.length, 0);
      $('#o-kpis').innerHTML = kc('Suppliers to contact', nf(orders.length), 'one order each', C.blue) + kc('Products to reorder', nf(lines), os.medium ? 'out + high + medium risk' : 'out of stock + high risk', C.coral) +
        kc('Units to order', nf(units), `covers ${os.lead + os.cover} days of demand`, C.indigo) + kc('Estimated cost', money(cost), 'estimated cost at the usual purchase price', C.green);
      const li = l => `<li><span>${esc(l.name)}</span><i></i><b>${nf(l.q)}</b></li>`;
      body.innerHTML = orders.map((o, i) => `<article class="receipt"><div class="rc-head"><span class="stamp">PURCHASE ORDER</span><b>N° ${String(i + 1).padStart(3, '0')}</b></div>
        <h4>🚚 ${esc(o.name)}</h4><small>${esc(o.email || 'no email on record')} · ${today}</small>
        <ul class="rc-lines">${o.lines.slice(0, 7).map(li).join('')}</ul>${o.lines.length > 7 ? `<details><summary>+ ${o.lines.length - 7} more lines</summary><ul class="rc-lines">${o.lines.slice(7).map(li).join('')}</ul></details>` : ''}
        <div class="rc-total"><span>${nf(o.units)} units · ${o.lines.length} lines</span><b>${money(o.cost)}</b></div>
        <div class="sup-actions"><a class="mini" href="/ai/reorder.csv?lead=${os.lead}&cover=${os.cover}&level=${os.medium ? 'all' : 'risk'}&supplier=${encodeURIComponent(o.name)}">⬇ CSV</a>
          <button class="mini" data-copy="${i}">📋 Copy</button><a class="mini" href="mailto:${encodeURIComponent(o.email)}?subject=${encodeURIComponent('Purchase order')}&body=${encodeURIComponent(orderText(o))}">✉ Email</a></div></article>`).join('')
        || '<div class="panel empty">Nothing to order with these settings.</div>';
      $$('[data-copy]', body).forEach(b => b.addEventListener('click', async () => {
        await navigator.clipboard?.writeText(orderText(orders[+b.dataset.copy])); b.textContent = '✓ Copied'; setTimeout(() => b.textContent = '📋 Copy', 1500); }));
    };
    ['lead', 'cover'].forEach(k => $('#o-' + k).addEventListener('input', e => { os[k] = +e.target.value; $('#o-' + k + '-v').textContent = e.target.value; render(); }));
    $('#o-medium').addEventListener('change', e => { os.medium = e.target.checked; render(); });
    $('#o-all').href = '/ai/reorder.csv?lead=7&cover=14&level=risk';
    $('#o-all').addEventListener('click', e => { e.currentTarget.href = `/ai/reorder.csv?lead=${os.lead}&cover=${os.cover}&level=${os.medium ? 'all' : 'risk'}`; });
    render();
  }

  // ====================== CUSTOMERS: persona cards + bubble map ======================
  const PERSONA = {'Champions': ['👑', 'The VIPs'], 'Regulars': ['🤝', 'The loyal middle'], 'At risk / dormant': ['💤', 'The sleepers']};
  function segmentsTab() {
    const G = D.segments, ch = G.segments.find(s => s.name === 'Champions'), dorm = G.segments.find(s => s.name === 'At risk / dormant');
    $('#g-kpis').innerHTML = kc('Customers analysed', nf(G.n_customers), 'identified customers (walk-in excluded)', C.blue) +
      kc('How clear the groups are', G.silhouette >= 0.5 ? 'Very clear' : G.silhouette >= 0.4 ? 'Clear' : 'Fairly clear', 'customers in a group behave alike', C.green) +
      kc('Champions revenue share', nf(ch.share, 0) + ' %', `${ch.customers} customers`, C.amber) + kc('At risk / dormant', nf(dorm.customers), `median silence ${nf(dorm.recency)} days`, C.coral);
    $('#g-cards').className = 'personas';
    $('#g-cards').innerHTML = G.segments.map(s => `<div class="persona" style="--c:${SEG_COL[s.name]};--p:${s.share}"><div class="pring"><span>${PERSONA[s.name][0]}</span></div>
      <small class="who">${PERSONA[s.name][1]}</small><h4>${esc(s.name)}</h4><p>${esc(s.text)}</p>
      <div class="pstats"><div><b>${nf(s.customers)}</b>customers</div><div><b>${nf(s.share, 0)}%</b>of revenue</div><div><b>${nf(s.recency)}d</b>since last order</div><div><b>${nf(s.frequency)}</b>orders</div></div></div>`).join('');
    const groups = G.segments.map(s => ({label: s.name, data: G.customers.filter(c => c.segment === s.name).map(c => ({x: c.x, y: c.y, r: Math.max(6, Math.min(32, Math.sqrt(c.revenue) / 16)), c})),
      backgroundColor: SEG_COL[s.name] + '88', borderColor: SEG_COL[s.name], borderWidth: 2}));
    new Chart($('#g-scatter'), {type: 'bubble', data: {datasets: groups}, options: {scales: {x: {grid: GRID, ticks: {display: false}}, y: {grid: GRID, ticks: {display: false}}},
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 8}}, tooltip: {callbacks: {label: c => { const k = c.raw.c; return [`${k.name} (${k.city})`, `${nf(k.frequency)} orders · ${money(k.revenue)}`, `last order ${nf(k.recency)} days before the latest data`]; }}}}}});
    let f = 'all'; const tb = $('#g-table tbody');
    const draw = () => { tb.innerHTML = G.customers.filter(c => f === 'all' || c.segment === f).map(c => `<tr><td><b>${esc(c.name)}</b><small>${esc(c.city)}</small></td><td><span class="dotc" style="background:${SEG_COL[c.segment]}"></span>${esc(c.segment)}</td>
      <td class="r">${nf(c.recency)}</td><td class="r">${nf(c.frequency)}</td><td class="r">${money(c.revenue)}</td></tr>`).join(''); };
    $$('#g-filter button').forEach(b => b.addEventListener('click', () => { f = b.dataset.s; $$('#g-filter button').forEach(x => x.classList.toggle('on', x === b)); draw(); }));
    draw();
    $('#g-note').textContent = 'Each bubble is a customer; a bigger bubble means more revenue. Customers who buy in a similar way sit close together. Three large wholesale-type customers bring in most of the revenue.';
  }

  TABS.orders = ordersTab; TABS.segments = segmentsTab; TABS.products = productsTab; TABS.recs = recsTab; TABS.anomalies = anomaliesTab;
  window.AI.start();
})();
