(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const D = JSON.parse($('#ai-data').textContent), F = D.forecast, S = D.stockout;
  const C = {blue: '#1E6FD9', sky: '#4FA3F7', cyan: '#22B8CF', indigo: '#5B6CF2', amber: '#F2A541', coral: '#FF6B57', green: '#1A9D78', ink: '#0B2A4A', muted: '#6B8099'};
  const nf = (n, d = 0) => Number(n).toLocaleString('en-US', {maximumFractionDigits: d, minimumFractionDigits: d});
  const money = n => n >= 1e6 ? nf(n / 1e6, 2) + ' M TND' : n >= 1e4 ? nf(n / 1e3, 1) + ' K TND' : nf(n) + ' TND';
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const dayName = iso => new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'short'});
  const shortDate = iso => new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', {day: 'numeric', month: 'short'});
  const kc = (label, value, sub, color, cls = '') => `<div class="kc" style="--c:${color}"><span>${label}</span><b class="${cls}">${value}</b><small>${sub}</small></div>`;
  const drawn = {};

  // ---------------- header: relative "trained x ago" + retrain ----------------
  const ago = iso => { const m = Math.round((Date.now() - new Date(iso)) / 60000); return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' days ago'; };
  const ta = $('#trained-at'); if (ta) ta.textContent = ago(ta.dataset.iso);
  const csrf = () => $('[name=csrfmiddlewaretoken]')?.value || '';
  $('#retrain').addEventListener('click', async e => {
    e.target.disabled = true; e.target.textContent = 'Training…';
    await fetch('/ai/retrain/', {method: 'POST', headers: {'X-CSRFToken': csrf()}});
    const poll = async () => { const s = await (await fetch('/ai/status/')).json(); s.state === 'training' ? setTimeout(poll, 1500) : location.reload(); };
    poll();
  });

  // ---------------- tabs ----------------
  const TABS = {forecast: () => forecastTab(), stockout: () => stockoutTab(), quality: () => qualityTab()};
  function show(tab) {
    if (!TABS[tab]) tab = 'forecast';
    $$('[data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
    $$('[data-pane]').forEach(p => p.hidden = p.dataset.pane !== tab);
    if (!drawn[tab]) { drawn[tab] = true; TABS[tab](); }
    history.replaceState(null, '', '#' + tab);
  }
  $$('[data-tab]').forEach(b => b.addEventListener('click', () => show(b.dataset.tab)));

  Chart.defaults.font.family = 'Poppins, system-ui, sans-serif'; Chart.defaults.color = C.muted; Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.display = false;
  Object.assign(Chart.defaults.plugins.tooltip, {backgroundColor: C.ink, padding: 10, cornerRadius: 10});
  const GRID = {color: '#e8eff8'};

  // ================= FORECAST =================
  function forecastTab() {
    const s = F.summary, mt = F.metrics.revenue;
    $('#f-kpis').innerHTML =
      kc('Expected revenue · next 30 days', money(s.next30_revenue), `after ${shortDate(F.last_date)}`, C.blue) +
      kc('Versus the last 30 days', (s.change_pct >= 0 ? '▲ ' : '▼ ') + nf(Math.abs(s.change_pct), 1) + ' %', `${money(s.prev30_revenue)} before`, C.cyan, s.change_pct >= 0 ? 'up' : 'down') +
      kc('Expected units sold', nf(s.next30_units), 'next 30 days', C.indigo) +
      kc('Busiest day expected', shortDate(s.peak_day), `≈ ${money(s.peak_revenue)}`, C.amber);
    let metric = 'revenue', chart;
    const build = () => {
      const u = metric === 'units', h = F.history[metric], f = F.forecast[metric];
      const labels = [...F.history.dates, ...F.forecast.dates].map(shortDate), pad = new Array(h.length - 1).fill(null);
      const band = !u;
      const ds = [
        {label: 'actual', data: [...h, ...new Array(f.length).fill(null)], borderColor: C.blue, backgroundColor: 'rgba(30,111,217,.10)', fill: true, borderWidth: 2.5, tension: .25, pointRadius: 0, pointHoverRadius: 5},
        {label: 'forecast', data: [...pad, h[h.length - 1], ...f], borderColor: C.cyan, borderDash: [7, 5], borderWidth: 2.5, tension: .25, pointRadius: 0, pointHoverRadius: 5}];
      if (band) ds.push({label: 'low', data: [...pad, h[h.length - 1], ...F.forecast.low], borderWidth: 0, pointRadius: 0, fill: false},
                        {label: '80% range', data: [...pad, h[h.length - 1], ...F.forecast.high], borderWidth: 0, pointRadius: 0, fill: '-1', backgroundColor: 'rgba(34,184,207,.18)'});
      chart?.destroy();
      chart = new Chart($('#f-chart'), {type: 'line', data: {labels, datasets: ds}, options: {interaction: {mode: 'index', intersect: false},
        scales: {x: {grid: {display: false}, ticks: {maxTicksLimit: 10}}, y: {grid: GRID, border: {display: false}, beginAtZero: true, ticks: {callback: v => nf(v)}}},
        plugins: {tooltip: {filter: i => i.dataset.label !== 'low', callbacks: {label: c => `${c.dataset.label}: ${nf(c.parsed.y)}${u ? ' units' : ' TND'}`}}}}});
      const m = F.metrics[metric];
      $('#f-hint').innerHTML = `How reliable is this? On days it had not seen, the forecast was off by about <b>${nf(m.mae[m.best], 0)}</b> ${u ? 'units' : 'TND'} per day, which is <b>${nf(m.gain_pct, 0)} %</b> better than simply using the average. Days with no sales (Sundays, holidays) are expected to be close to zero. Exceptional days above ${money(F.summary.outlier_cap)} are not counted, so one bulk order does not distort the forecast.`;
    };
    build();
    $$('#f-metric button').forEach(b => b.addEventListener('click', () => { metric = b.dataset.m; $$('#f-metric button').forEach(x => x.classList.toggle('on', x === b)); build(); }));
    new Chart($('#f-weekday'), {type: 'bar', data: {labels: F.weekday.labels, datasets: [{data: F.weekday.revenue, backgroundColor: F.weekday.revenue.map((v, i) => i === F.weekday.revenue.indexOf(Math.max(...F.weekday.revenue)) ? C.indigo : C.sky), borderRadius: 7}]},
      options: {scales: {x: {grid: {display: false}}, y: {grid: GRID, border: {display: false}, ticks: {callback: v => nf(v / 1000) + 'K'}}}, plugins: {tooltip: {callbacks: {label: c => money(c.parsed.y)}}}}});
    // calendar heat-map of the next 30 days
    const fr = F.forecast.revenue, mx = Math.max(...fr), first = new Date(F.forecast.dates[0] + 'T12:00:00'), lead = (first.getDay() + 6) % 7;
    $('#f-cal').innerHTML = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => `<b class="calh">${d}</b>`).join('') + '<i></i>'.repeat(lead) +
      F.forecast.dates.map((d, i) => { const v = fr[i], lv = v / mx, dt = new Date(d + 'T12:00:00');
        return v < 50 ? `<div class="cell closed" title="${dayName(d)}: closed"><span>${dt.getDate()}</span></div>` :
          `<div class="cell" style="background:rgba(30,111,217,${(.14 + .86 * lv).toFixed(2)});color:${lv > .5 ? '#fff' : '#0b2a4a'}" title="${dayName(d)}: ${nf(v)} TND"><span>${dt.getDate()}</span><em>${nf(v / 1000, 1)}K</em></div>`; }).join('');
    // auto-generated insights
    const lo = s.next30_low, hi = s.next30_high;
    const wmax = F.weekday.labels[F.weekday.revenue.indexOf(Math.max(...F.weekday.revenue))];
    const items = [
      [s.change_pct >= 0 ? '📈' : '📉', `Revenue is expected to ${s.change_pct >= 0 ? 'rise' : 'fall'} by <b>${nf(Math.abs(s.change_pct), 1)} %</b> over the next 30 days compared with the last 30 days.`],
      ['🎯', `Expect a wide range: the real total for the next 30 days could land anywhere between about <b>${money(lo)}</b> and <b>${money(hi)}</b>.`],
      ['🗓️', `<b>${wmax}</b> is the strongest weekday; the busiest day coming up is <b>${dayName(s.peak_day)}</b>.`],
      ...(s.prev30_revenue > 1.25 * s.typical30 ? [['⚠️', `The last 30 days were <b>${nf((s.prev30_revenue / s.typical30 - 1) * 100)} %</b> above a typical 30-day period (${money(s.typical30)}). The AI expects sales to return toward the usual level rather than repeat.`]] : []),
      ['🧪', `We tested the forecast on ${F.metrics.folds} past months the AI had not seen: it beat a simple average by <b>${nf(mt.gain_pct, 0)} %</b>.`]];
    $('#f-insights').innerHTML = items.map(([i, t]) => `<li><i>${i}</i><span>${t}</span></li>`).join('');
  }

  // ================= STOCKOUT =================
  const LV = {out: ['Out', C.coral], high: ['High', C.amber], medium: ['Medium', C.sky], low: ['Low', C.cyan]};
  const st = {q: '', level: 'all', lead: 7, cover: 14, page: 0, sort: 'prob', asc: false, size: 25};
  const qty = p => Math.max(0, Math.ceil(p.daily * (st.lead + st.cover) - Math.max(p.balance, 0)));
  function stockoutTab() {
    const c = S.counts, m = S.metrics;
    $('#s-kpis').innerHTML =
      kc('Out of stock now', nf(c.out), 'moving products with zero or negative stock', C.coral) +
      kc('Very likely to run out', nf(c.high), 'within the next 2 weeks', C.amber) +
      kc('Worth watching', nf(c.medium), 'some chance of running out', C.sky) +
      kc('Warnings that came true', nf(m.recall * 100, 0) + ' %', 'of the products that really ran out were flagged in advance', C.green);
    const inRange = $$('#s-levels button');
    $('#s-search').addEventListener('input', e => { st.q = e.target.value.trim().toLowerCase(); st.page = 0; render(); });
    inRange.forEach(b => b.addEventListener('click', () => { st.level = b.dataset.l; st.page = 0; inRange.forEach(x => x.classList.toggle('on', x === b)); render(); }));
    ['lead', 'cover'].forEach(k => $('#s-' + k).addEventListener('input', e => { st[k] = +e.target.value; $('#s-' + k + '-v').textContent = e.target.value; render(); }));
    $$('#s-table th').forEach(th => th.addEventListener('click', () => { const k = th.dataset.s; st.asc = st.sort === k ? !st.asc : (k === 'name'); st.sort = k; render(); }));
    $('#s-prev').onclick = () => { st.page--; render(); }; $('#s-next').onclick = () => { st.page++; render(); };
    render();
    new Chart($('#s-donut'), {type: 'doughnut', data: {labels: ['Out now', 'High', 'Medium', 'Low'], datasets: [{data: [c.out, c.high, c.medium, c.low], backgroundColor: [C.coral, C.amber, C.sky, C.cyan], borderWidth: 0}]},
      options: {cutout: '68%', plugins: {legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 8, font: {size: 11}}}}}});
    new Chart($('#s-imp'), {type: 'bar', data: {labels: S.importance.map(i => i.feature), datasets: [{data: S.importance.map(i => i.value), backgroundColor: C.indigo, borderRadius: 6}]},
      options: {indexAxis: 'y', scales: {x: {grid: GRID, ticks: {display: false}}, y: {grid: {display: false}, ticks: {font: {size: 10.5}}}}, plugins: {tooltip: {callbacks: {label: () => 'Influence on the alert'}}}}});
  }
  function render() {
    let rows = S.products.filter(p => (st.level === 'all' || p.level === st.level) && (!st.q || (p.name + ' ' + p.supplier).toLowerCase().includes(st.q)));
    const val = {name: p => p.name.toLowerCase(), balance: p => p.balance, daily: p => p.daily, cover: p => p.cover, prob: p => p.prob, qty};
    rows.sort((a, b) => { const x = val[st.sort](a), y = val[st.sort](b); return (x < y ? -1 : x > y ? 1 : 0) * (st.asc ? 1 : -1); });
    const pages = Math.max(1, Math.ceil(rows.length / st.size)); st.page = Math.min(Math.max(0, st.page), pages - 1);
    $('#s-table tbody').innerHTML = rows.slice(st.page * st.size, (st.page + 1) * st.size).map(p => {
      const [lab, col] = LV[p.level], pct = Math.round(p.prob * 100);
      return `<tr><td><b>${esc(p.name)}</b><small>${esc(p.supplier || 'no supplier on record')}</small></td><td class="r">${nf(p.balance)}</td><td class="r">${nf(p.daily, 1)}</td>
        <td class="r">${p.balance > 0 ? nf(p.cover, 1) : '0'}</td>
        <td><div class="riskbar"><div class="track"><i style="width:${pct}%;background:${col}"></i></div><span>${pct}%</span><em class="lv ${p.level}">${lab}</em></div></td>
        <td class="r"><b>${nf(qty(p))}</b></td></tr>`;
    }).join('') || '<tr><td colspan="6" style="text-align:center;padding:30px;color:#6b8099">No product matches these filters.</td></tr>';
    $$('#s-table th').forEach(th => { th.classList.toggle('sorted', th.dataset.s === st.sort); th.classList.toggle('asc', th.dataset.s === st.sort && st.asc); });
    $('#s-count').textContent = `${nf(rows.length)} products · page ${st.page + 1} / ${pages} · products with at least 2 units sold in 60 days`;
    $('#s-prev').disabled = st.page === 0; $('#s-next').disabled = st.page >= pages - 1;
    $('#s-dl').href = `/ai/reorder.csv?lead=${st.lead}&cover=${st.cover}&level=${st.level === 'medium' ? 'all' : 'risk'}`;
  }

  // ================= QUALITY =================
  function qualityTab() {
    const m = S.metrics, t = S.targets, fm = F.metrics.revenue, d = S.dataset;
    const badge = ok => `<span class="${ok ? 'pass' : 'fail'}">${ok ? '✓ target met' : 'below target'}</span>`;
    $('#q-kpis').innerHTML =
      kc('Recall (stockouts caught)', nf(m.recall, 2), `target ≥ ${t.recall}<br>${badge(m.recall >= t.recall)}`, C.green) + kc('Precision', nf(m.precision, 2), `${nf(m.flagged_pct, 0)} % of products flagged`, C.amber) +
      kc('F1 score', nf(m.f1, 2), `target ≥ ${t.f1}<br>${badge(m.f1 >= t.f1)}`, C.coral) + kc('MAE improvement vs average', nf(fm.gain_pct, 1) + ' %', `target ≥ 15 %<br>${badge(fm.gain_pct >= 15)}`, C.blue);
    const rows = (obj, best, f) => Object.entries(obj).map(([k, v]) => `<tr class="${k === best ? 'best' : ''}"><td>${esc(k)}${k === best ? ' ★' : ''}</td><td>${f(v)}</td></tr>`).join('');
    $('#q-forecast').innerHTML = `<thead><tr><th>Method (revenue)</th><th>MAE · TND/day</th></tr></thead><tbody>${rows(fm.mae, fm.best, v => nf(v))}</tbody>`;
    $('#q-stock').innerHTML = `<thead><tr><th>Model</th><th>Avg precision</th><th>AUC</th></tr></thead><tbody>${Object.entries(S.leaderboard).map(([k, v]) =>
      `<tr class="${k === S.model ? 'best' : ''}"><td>${esc(k)}${k === S.model ? ' ★' : ''}</td><td>${v.ap}</td><td>${v.auc}</td></tr>`).join('')}</tbody>`;
    $('#q-tech').textContent = `Forecast: rolling-origin test on ${fm.folds} windows of 30 days. Stock alerts: ${nf(d.rows)} product-week examples, time-based train/validation/test split, test AUC ${nf(m.auc, 2)}, alert threshold ${nf(S.threshold * 100, 1)} %. Customer and product groups use K-means; unusual activity uses DBSCAN.`;
    $('#q-note').textContent = `the sales history covers only about 7 months, so the forecast cannot know yearly seasons and its range is wide. The stock alerts catch ${nf(m.recall * 100)} % of real shortages, but only about 1 alert in ${Math.max(1, Math.round(1 / Math.max(m.precision, .01)))} is a real shortage: use the list as a watch-list to prioritise, not as a certainty. More months of data will make everything more accurate.`;
  }

  // shared helpers for the extra tabs (ai_extra.js), which also starts the page
  window.AI = {D, S, nf, money, esc, kc, C, GRID, shortDate, st, qty, TABS, start: () => show(location.hash.slice(1))};
})();
