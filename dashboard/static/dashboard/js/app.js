(() => {
const $ = s => document.querySelector(s);
const C = {blue:'#1E6FD9',sky:'#4FA3F7',cyan:'#22B8CF',indigo:'#5B6CF2',amber:'#F2A541',coral:'#FF6B57',ink:'#0B2A4A',muted:'#6B8099'};
const ICONS = {
 home:'<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>', bars:'<path d="M6 20v-9M12 20V4M18 20v-6"/>', dashboard:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
 box:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 10h18"/>', user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
 alert:'<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/>', trend:'<path d="M3 17l6-6 4 4 8-9"/><path d="M15 6h6v6"/>',
 pct:'<circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/><path d="M19 5L5 19"/>', clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 coin:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.5"/>', cross:'<path d="M12 4v16M4 12h16"/>',
  ai:'<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
  bell:'<path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z"/><path d="M10 20a2 2 0 0 0 4 0"/>', logout:'<path d="M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4"/><path d="M16 8l4 4-4 4M20 12H9"/>'};
const svg = n => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[n]}</svg>`;
document.querySelectorAll('[data-icon]').forEach(e => e.insertAdjacentHTML('afterbegin', svg(e.dataset.icon)));

const page = document.body.dataset.page;
if (page === 'cover' || page === 'power_bi' || page === 'ai_lab') return;

if (typeof Chart === 'undefined') {
  const banner = document.querySelector('#banner');
  if (banner) {
    banner.hidden = false;
    banner.textContent = 'Charts are unavailable because the charting library did not load.';
  }
  return;
}

Chart.defaults.font.family = "Poppins, system-ui, sans-serif"; Chart.defaults.color = C.muted;
Chart.defaults.maintainAspectRatio = false; Chart.defaults.animation.duration = 800;
Chart.defaults.plugins.legend.display = false;
Object.assign(Chart.defaults.plugins.tooltip, {backgroundColor: C.ink, padding: 10, cornerRadius: 10, boxPadding: 4});

const nf = (n, d = 0) => Number(n).toLocaleString('en-US', {maximumFractionDigits: d, minimumFractionDigits: d});
const money = n => n >= 1e6 ? nf(n/1e6, 2) + ' M TND' : n >= 1e4 ? nf(n/1e3, 1) + ' K TND' : nf(n) + ' TND';
const short = n => n >= 1e6 ? nf(n/1e6, 1) + 'M' : n >= 1e3 ? nf(n/1e3, (n/1e3) % 1 ? 1 : 0) + 'K' : nf(n);
const FMT = {money, int: n => nf(n), pct: n => nf(n, 1) + ' %', days: n => nf(n, 1) + ' days', tnd: n => nf(n, 1) + ' TND',
             growth: n => (n >= 0 ? '▲ ' : '▼ ') + nf(Math.abs(n), 1) + ' %'};
function kpi(id, val, fmt, cls = '') {
  const el = document.getElementById(id); if (!el) return; el.className = cls;
  if (fmt === 'text') { el.textContent = val; return; }
  const t0 = performance.now();
  const step = t => { const p = Math.min(1, (t - t0) / 700); el.textContent = FMT[fmt](val * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
const charts = {};
const draw = (id, cfg) => { charts[id]?.destroy(); return charts[id] = new Chart(document.getElementById(id), cfg); };
const fade = (ctx, rgb, h) => { const g = ctx.createLinearGradient(0, 0, 0, h); g.addColorStop(0, `rgba(${rgb},.38)`); g.addColorStop(1, `rgba(${rgb},0)`); return g; };
const GRID = {color: '#e8eff8'}, NOGRID = {display: false};
const PAL = [C.blue, C.cyan, C.indigo, C.amber, C.coral, C.sky, '#8FA5C2', C.ink];
const pointer = (e, els) => { e.native.target.style.cursor = els.length ? 'pointer' : 'default'; };

const state = {months: 12, category: null, metric: 'sales', segment: null};
let last = null;

/* ---------------- renderers ---------------- */
function trend() {
  const t = last.trend, qty = state.metric === 'qty', col = qty ? '34,184,207' : '30,111,217';
  draw('c-trend', {type: 'line', data: {labels: t.labels, datasets: [{data: qty ? t.qty : t.sales, borderColor: `rgb(${col})`, borderWidth: 3, tension: .4, fill: true,
    backgroundColor: c => c.chart.chartArea ? fade(c.chart.ctx, col, c.chart.chartArea.bottom - c.chart.chartArea.top) : null,
    pointRadius: 0, pointHoverRadius: 7, pointHoverBackgroundColor: '#fff', pointHoverBorderWidth: 3, pointHoverBorderColor: `rgb(${col})`}]},
    options: {interaction: {mode: 'index', intersect: false}, scales: {x: {grid: NOGRID}, y: {grid: GRID, border: {display: false}, ticks: {callback: short}}},
      plugins: {tooltip: {callbacks: {label: c => qty ? nf(c.parsed.y) + ' units' : money(c.parsed.y)}}}}});
}
function sales(d) {
  last = d; const k = d.kpis;
  kpi('k-total', k.total, 'money'); kpi('k-qty', k.qty, 'int'); kpi('k-margin', k.margin, 'pct'); kpi('k-growth', k.growth, 'growth', k.growth >= 0 ? 'up' : 'down');
  trend();
  draw('c-top', {type: 'bar', data: {labels: d.top.labels, datasets: [{data: d.top.values, backgroundColor: C.cyan, borderRadius: 8, barThickness: 16}]},
    options: {indexAxis: 'y', scales: {x: {grid: GRID, border: {display: false}, ticks: {callback: short}}, y: {grid: NOGRID}}, plugins: {tooltip: {callbacks: {label: c => money(c.parsed.x)}}}}});
  const sel = state.category;
  draw('c-cat', {type: 'doughnut', data: {labels: d.bycat.labels, datasets: [{data: d.bycat.values, borderWidth: 3, borderColor: '#fff', hoverOffset: 8,
      backgroundColor: d.bycat.labels.map((l, i) => sel && l !== sel ? PAL[i % 8] + '40' : PAL[i % 8])}]},
    options: {cutout: '62%', onHover: pointer, onClick: (e, els) => { if (!els.length) return; const l = d.bycat.labels[els[0].index]; state.category = state.category === l ? null : l; run(); },
      plugins: {legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 8, font: {size: 11}}}, tooltip: {callbacks: {label: c => ' ' + money(c.parsed)}}}}});
  const chip = $('#chip'); chip.hidden = !sel; if (sel) chip.textContent = `${sel}  ✕`;
}
function stock(d) {
  const k = d.kpis; kpi('k-risk', k.at_risk, 'int'); kpi('k-days', k.avg_days, 'days'); kpi('k-value', k.value, 'money');
  const colr = {High: C.coral, Medium: C.amber, Low: C.cyan};
  $('#t-stock tbody').innerHTML = d.reorder.map(r => `<tr><td>${r.name}<small>${r.supplier}</small></td><td>${nf(r.stock)}</td>
    <td><span class="bar"><i style="width:${Math.min(100, r.days / 30 * 100)}%;background:${colr[r.risk]}"></i></span>${r.days}</td>
    <td><span class="pill ${r.risk.toLowerCase()}">${r.risk}</span></td></tr>`).join('');
  draw('c-risk', {type: 'doughnut', data: {labels: d.risk.labels, datasets: [{data: d.risk.values, backgroundColor: [C.coral, C.amber, C.cyan], borderWidth: 3, borderColor: '#fff', hoverOffset: 8}]},
    options: {cutout: '70%', plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 8}}}},
    plugins: [{id: 'center', afterDraw(ch) { const a = ch.getDatasetMeta(0).data[0]; if (!a) return; const x = ch.ctx;
      x.save(); x.textAlign = 'center'; x.fillStyle = C.ink; x.font = '600 30px Poppins'; x.fillText(d.risk.values[0], a.x, a.y + 8);
      x.fillStyle = C.muted; x.font = '400 11px Poppins'; x.fillText('high risk', a.x, a.y + 28); x.restore(); }}]});
  draw('c-sup', {type: 'bar', data: {labels: d.suppliers.labels, datasets: [{data: d.suppliers.values, backgroundColor: C.blue, borderRadius: 8, maxBarThickness: 34}]},
    options: {scales: {x: {grid: NOGRID, ticks: {font: {size: 10}}}, y: {grid: GRID, border: {display: false}, ticks: {callback: short}}}, plugins: {tooltip: {callbacks: {label: c => money(c.parsed.y)}}}}});
}
function customers(d) {
  const k = d.kpis; kpi('k-cust', k.customers, 'int'); kpi('k-basket', k.basket, 'tnd'); kpi('k-repeat', k.repeat, 'pct'); kpi('k-top', k.top, 'text');
  const colors = [C.blue, C.cyan, C.amber, C.indigo], names = d.segments.map(s => s.name);
  const ch = draw('c-seg', {type: 'scatter', data: {datasets: names.map((n, i) => ({label: n, data: d.points[n], backgroundColor: colors[i % 4] + 'cc', pointRadius: 4.5, pointHoverRadius: 8}))},
    options: {scales: {x: {grid: GRID, title: {display: true, text: 'Purchases'}}, y: {grid: GRID, border: {display: false}, title: {display: true, text: 'Spend (TND)'}, ticks: {callback: short}}},
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 8}},
        tooltip: {callbacks: {label: c => `${c.dataset.label}: ${c.parsed.x} purchases, ${nf(c.parsed.y)} TND`}}}}});
  $('#segs').innerHTML = d.segments.map((s, i) => `<div class="card seg" data-i="${i}" style="--c:${colors[i % 4]}"><h3>${s.name}</h3>
    <div class="seg-b"><div><b>${nf(s.count)}</b><span>customers</span></div><div><b>${nf(s.spend)}</b><span>avg spend TND</span></div><div><b>${nf(s.freq, 1)}</b><span>purchases</span></div></div><p>${s.note}</p></div>`).join('');
  document.querySelectorAll('.seg').forEach(el => el.onclick = () => {
    const i = +el.dataset.i; state.segment = state.segment === i ? null : i;
    names.forEach((_, j) => ch.setDatasetVisibility(j, state.segment === null || j === state.segment)); ch.update();
    document.querySelectorAll('.seg').forEach((s, j) => s.classList.toggle('dim', state.segment !== null && j !== state.segment));
  });
}
function anomalies(d) {
  const k = d.kpis; kpi('k-flag', k.flagged, 'int'); kpi('k-stop', k.stopped, 'int'); kpi('k-large', k.large, 'int');
  const cls = t => t.toLowerCase().startsWith('stop') ? 'stop' : 'large', tb = $('#t-case tbody');
  tb.innerHTML = d.cases.map((c, i) => `<tr data-i="${i}"><td><span class="pill ${cls(c.type)}">${c.type}</span></td><td>${c.customer}</td><td>${c.product}</td><td>${c.score}</td></tr>`).join('');
  const show = i => { const c = d.cases[i]; if (!c) return;
    tb.querySelectorAll('tr').forEach(r => r.classList.toggle('sel', +r.dataset.i === i));
    $('#detail').innerHTML = `<dl><dt>Type</dt><dd><span class="pill ${cls(c.type)}">${c.type}</span></dd><dt>Customer</dt><dd>${c.customer}</dd><dt>Product</dt><dd>${c.product}</dd>
      <dt>What happened</dt><dd>${c.detail}</dd><dt>Anomaly score</dt><dd>${c.score}<div class="meter"><i style="width:${Math.min(100, c.score * 100)}%"></i></div></dd></dl>`; };
  tb.querySelectorAll('tr').forEach(r => r.onclick = () => show(+r.dataset.i)); show(0);
  draw('c-type', {type: 'doughnut', data: {labels: d.by_type.labels, datasets: [{data: d.by_type.values, borderWidth: 3, borderColor: '#fff', hoverOffset: 6,
      backgroundColor: d.by_type.labels.map(l => cls(l) === 'stop' ? C.amber : C.blue)}]},
    options: {cutout: '60%', plugins: {legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 8}}}}});
}
const RENDER = {sales, stock, customers, anomalies};

if (page.startsWith('analytics_')) {
  const kind = page.replace('analytics_', '');
  const read = id => JSON.parse(document.getElementById(id).textContent);
  let payload = {
    kind,
    kpis: read('dashboard-kpis'),
    charts: read('dashboard-charts'),
    filters: read('dashboard-filters-data'),
    filter_controls: read('dashboard-controls'),
    active_filters: read('dashboard-active-filters')
  };
  let selectedKpi = null;
  let refreshVersion = 0;
  const axis = {grid: {color: '#e8eff8'}, border: {display: false}};
  const palette = [C.blue, '#264db8', C.cyan, '#71b9d1', C.indigo, '#8fc0eb', C.amber, C.coral];
  const shortValue = value => {
    const n = Number(value) || 0;
    if (Math.abs(n) >= 1000000) return (n / 1000000).toFixed(1) + 'M';
    if (Math.abs(n) >= 1000) return (n / 1000).toFixed(0) + 'K';
    return nf(n, 0);
  };
  const moneyValue = value => {
    const n = Number(value) || 0;
    if (Math.abs(n) >= 1000000) return (n / 1000000).toFixed(2) + 'M';
    if (Math.abs(n) >= 1000) return (n / 1000).toFixed(2) + 'K';
    return nf(n, 2);
  };
  const escapeHtml = value => String(value).replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
  const selectFilter = (key, value) => {
    if (!value) return;
    if (payload.filters[key] === value) delete payload.filters[key];
    else payload.filters[key] = value;
    refresh();
  };
  const clickOptions = (key, keys) => ({
    onHover: pointer,
    onClick: (event, elements) => {
      if (elements.length) selectFilter(key, keys[elements[0].index]);
    }
  });
  const onMonthClick = keys => clickOptions('month', keys);
  const centerLabel = (value, label) => ({
    id: 'center-label',
    afterDraw(chart) {
      const meta = chart.getDatasetMeta(0);
      if (!meta.data.length) return;
      const ctx = chart.ctx;
      const x = meta.data[0].x;
      const y = meta.data[0].y;
      ctx.save();
      ctx.textAlign = 'center';
      ctx.fillStyle = C.ink;
      ctx.font = '500 20px Poppins, sans-serif';
      ctx.fillText(moneyValue(value), x, y + 3);
      ctx.fillStyle = C.muted;
      ctx.font = '400 9px Poppins, sans-serif';
      ctx.fillText(label, x, y + 20);
      ctx.restore();
    }
  });
  const tooltipMoney = label => ({callbacks: {label: item => `${label}: ${moneyValue(item.parsed.y !== undefined ? item.parsed.y : item.parsed)}`}});
  const commonScales = () => ({
    x: {...axis, ticks: {font: {size: 9}, maxRotation: 45, minRotation: 0}},
    y: {...axis, beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}}
  });
  const chart = (id, type, data, options, plugins) => draw(id, {
    type,
    data,
    options: {responsive: true, maintainAspectRatio: false, ...options},
    plugins: plugins || []
  });

  function renderSales(d) {
    const c = d.charts;
    chart('chart-weekdays', 'bar', {
      labels: c.weekdays.labels,
      datasets: [{data: c.weekdays.values, backgroundColor: C.blue, borderRadius: 1, maxBarThickness: 34}]
    }, {
      ...clickOptions('weekday', c.weekdays.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Revenue')}
    });
    chart('chart-cumulative', 'line', {
      labels: c.cumulative.labels,
      datasets: [{data: c.cumulative.values, borderColor: '#8bbbd4', backgroundColor: 'rgba(139,187,212,.32)', fill: true, tension: .32, pointRadius: 0, pointHoverRadius: 5}]
    }, {
      ...onMonthClick(c.cumulative.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Cumulative revenue')}
    });
    chart('chart-cities', 'doughnut', {
      labels: c.cities.labels,
      datasets: [{data: c.cities.values, backgroundColor: palette, borderColor: '#fff', borderWidth: 2, hoverOffset: 6}]
    }, {
      ...clickOptions('city', c.cities.keys),
      cutout: '62%',
      plugins: {
        legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 7, font: {size: 9}}},
        tooltip: tooltipMoney('Revenue')
      }
    }, [centerLabel(d.kpis[0].value, 'excl. VAT')]);
    chart('chart-top-products', 'bar', {
      labels: c.top_products.labels,
      datasets: [{data: c.top_products.values, backgroundColor: palette, borderRadius: 1, barThickness: 9}]
    }, {
      ...clickOptions('product', c.top_products.keys),
      indexAxis: 'y',
      scales: {x: {...axis, beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}}, y: {...axis, ticks: {font: {size: 8}}}},
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Revenue')}
    });
    chart('chart-monthly', 'bar', {
      labels: c.monthly.labels,
      datasets: [
        {type: 'bar', label: "Revenue (excl. VAT)", data: c.monthly.revenue, backgroundColor: '#2b66ed', yAxisID: 'revenue'},
        {type: 'line', label: 'Units sold', data: c.monthly.quantity, borderColor: '#388fa7', backgroundColor: '#388fa7', pointRadius: 1, tension: .3, yAxisID: 'quantity'}
      ]
    }, {
      ...onMonthClick(c.monthly.keys),
      scales: {
        x: {...axis, ticks: {font: {size: 9}}},
        revenue: {...axis, position: 'left', beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}},
        quantity: {...axis, position: 'right', beginAtZero: true, grid: {drawOnChartArea: false}, ticks: {font: {size: 9}, callback: shortValue}}
      },
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 6, font: {size: 9}}}}
    });
  }

  function renderProducts(d) {
    const c = d.charts;
    chart('chart-monthly', 'bar', {
      labels: c.monthly.labels,
      datasets: [
        {label: 'Units sold', data: c.monthly.sales, backgroundColor: '#2448b7', borderRadius: 0, barPercentage: .72},
        {label: 'Units purchased', data: c.monthly.purchases, backgroundColor: '#3268ef', borderRadius: 0, barPercentage: .72}
      ]
    }, {
      ...onMonthClick(c.monthly.keys),
      scales: commonScales(),
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 6, font: {size: 9}}}}
    });
    chart('chart-quantity-trend', 'line', {
      labels: c.quantity_trend.labels,
      datasets: [{data: c.quantity_trend.values, borderColor: '#88bad2', backgroundColor: 'rgba(136,186,210,.35)', fill: true, tension: .35, pointRadius: 0}]
    }, {
      ...onMonthClick(c.quantity_trend.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: item => `${nf(item.parsed.y)} units`}}}
    });
    chart('chart-sale-types', 'doughnut', {
      labels: c.sale_types.labels,
      datasets: [{data: c.sale_types.values, backgroundColor: palette, borderColor: '#fff', borderWidth: 2, hoverOffset: 6}]
    }, {
      ...clickOptions('sale_type', c.sale_types.keys),
      cutout: '62%',
      plugins: {
        legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 7, font: {size: 8}}},
        tooltip: tooltipMoney('Revenue')
      }
    }, [centerLabel(c.center_revenue, 'Revenue (excl. VAT)')]);
    chart('chart-top-products', 'bar', {
      labels: c.top_products.labels,
      datasets: [{data: c.top_products.values, backgroundColor: palette, borderRadius: 1, barThickness: 9}]
    }, {
      ...clickOptions('product', c.top_products.keys),
      indexAxis: 'y',
      scales: {x: {...axis, beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}}, y: {...axis, ticks: {font: {size: 8}}}},
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: item => `${nf(item.parsed.x)} units`}}}
    });
    const points = c.profitability;
    chart('chart-profitability', 'scatter', {
      datasets: [{label: 'Products', data: points.map(point => ({x: point.x, y: point.y})), backgroundColor: 'rgba(37,76,184,.8)', pointRadius: 4, pointHoverRadius: 7}]
    }, {
      ...clickOptions('product', points.map(point => point.name)),
      scales: {
        x: {...axis, beginAtZero: true, title: {display: true, text: 'Units sold', font: {size: 9}}},
        y: {...axis, title: {display: true, text: 'Margin rate %', font: {size: 9}}, ticks: {callback: value => `${value}%`}}
      },
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: item => {
        const point = points[item.dataIndex];
        return `${point.name}: ${nf(point.x)} units, ${nf(point.y, 2)}% margin`;
      }}}}
    });
  }

  function renderCustomers(d) {
    const c = d.charts;
    chart('chart-city-revenue', 'bar', {
      labels: c.city_revenue.labels,
      datasets: [{data: c.city_revenue.values, backgroundColor: '#9bc7d5', borderRadius: 1, maxBarThickness: 32}]
    }, {
      ...clickOptions('city', c.city_revenue.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Revenue')}
    });
    chart('chart-monthly-revenue', 'line', {
      labels: c.monthly_revenue.labels,
      datasets: [{data: c.monthly_revenue.values, borderColor: '#244fc0', borderWidth: 2, pointRadius: 1, tension: .25}]
    }, {
      ...onMonthClick(c.monthly_revenue.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Revenue')}
    });
    chart('chart-city-customers', 'doughnut', {
      labels: c.city_customers.labels,
      datasets: [{data: c.city_customers.values, backgroundColor: palette, borderColor: '#fff', borderWidth: 2, hoverOffset: 6}]
    }, {
      ...clickOptions('city', c.city_customers.keys),
      cutout: '62%',
      plugins: {legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 7, font: {size: 9}}}}
    }, [centerLabel(d.kpis[0].value, 'Customers')]);
    chart('chart-customer-revenue', 'bar', {
      labels: c.customer_revenue.labels,
      datasets: [{data: c.customer_revenue.values, backgroundColor: '#0d7da6', borderRadius: 1, barThickness: 8}]
    }, {
      ...clickOptions('customer', c.customer_revenue.keys),
      indexAxis: 'y',
      scales: {x: {...axis, beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}}, y: {...axis, ticks: {font: {size: 8}}}},
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Revenue')}
    });
    chart('chart-monthly-orders', 'bar', {
      labels: c.monthly_orders.labels,
      datasets: [
        {type: 'bar', label: 'Revenue', data: c.monthly_orders.revenue, backgroundColor: '#9bc7d5', yAxisID: 'revenue'},
        {type: 'line', label: 'Orders', data: c.monthly_orders.orders, borderColor: C.blue, backgroundColor: C.blue, pointRadius: 2, yAxisID: 'orders'}
      ]
    }, {
      ...onMonthClick(c.monthly_orders.keys),
      scales: {
        x: {...axis, ticks: {font: {size: 9}}},
        revenue: {...axis, position: 'left', beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}},
        orders: {...axis, position: 'right', beginAtZero: true, grid: {drawOnChartArea: false}, ticks: {font: {size: 9}}}
      },
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 6, font: {size: 9}}}}
    });
  }

  function renderInventory(d) {
    const c = d.charts;
    chart('chart-month-stock', 'bar', {
      labels: c.month_stock.labels,
      datasets: [{data: c.month_stock.values, backgroundColor: '#4e7fea', borderRadius: 0, maxBarThickness: 28}]
    }, {
      ...clickOptions('month_name', c.month_stock.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: item => `${nf(item.parsed.y)} units`}}}
    });
    chart('chart-yearmonth-stock', 'line', {
      labels: c.yearmonth_stock.labels,
      datasets: [{data: c.yearmonth_stock.values, borderColor: '#244fc0', backgroundColor: 'rgba(36,79,192,.35)', fill: true, tension: .2, pointRadius: 0}]
    }, {
      ...onMonthClick(c.yearmonth_stock.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: item => `${nf(item.parsed.y)} units`}}}
    });
    chart('chart-stock-flow', 'doughnut', {
      labels: c.stock_flow.labels,
      datasets: [{data: c.stock_flow.values, backgroundColor: ['#2448b7', '#3268ef'], borderColor: '#fff', borderWidth: 2, hoverOffset: 6}]
    }, {
      ...clickOptions('movement_direction', c.stock_flow.keys),
      cutout: '68%',
      plugins: {legend: {display: true, position: 'right', labels: {usePointStyle: true, boxWidth: 7, font: {size: 10}}}}
    }, [centerLabel(c.stock_flow.center, 'Stock movements')]);
    $('#shortage-list').innerHTML = c.shortage_gap.labels.map((label, index) =>
      `<button class="shortage-row" type="button" role="listitem" data-month="${escapeHtml(c.shortage_gap.keys[index])}"><span>${escapeHtml(label)}</span><b>${nf(c.shortage_gap.values[index], 2)}</b></button>`
    ).join('');
    $('#shortage-list').onclick = event => {
      const row = event.target.closest('[data-month]');
      if (row) selectFilter('month', row.dataset.month);
    };
    chart('chart-stock-turnover', 'bar', {
      labels: c.stock_turnover.labels,
      datasets: [
        {type: 'bar', label: 'Stock In', data: c.stock_turnover.stock_in, backgroundColor: '#2448b7', yAxisID: 'stock'},
        {type: 'bar', label: 'Stock Out', data: c.stock_turnover.stock_out, backgroundColor: '#3268ef', yAxisID: 'stock'},
        {type: 'line', label: 'Inventory Turnover', data: c.stock_turnover.turnover, borderColor: '#168b45', pointRadius: 1, tension: .2, yAxisID: 'turnover'}
      ]
    }, {
      ...onMonthClick(c.stock_turnover.keys),
      scales: {
        x: {...axis, ticks: {font: {size: 9}}},
        stock: {...axis, position: 'left', beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}},
        turnover: {...axis, position: 'right', beginAtZero: true, grid: {drawOnChartArea: false}, ticks: {font: {size: 9}}}
      },
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 6, font: {size: 9}}}}
    });
  }

  function renderSuppliers(d) {
    const c = d.charts;
    chart('chart-city-volume', 'bar', {
      labels: c.city_volume.labels,
      datasets: [{data: c.city_volume.values, backgroundColor: '#9bc7d5', borderRadius: 1, maxBarThickness: 32}]
    }, {
      ...clickOptions('city', c.city_volume.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Purchase volume')}
    });
    chart('chart-cumulative-volume', 'line', {
      labels: c.cumulative_volume.labels,
      datasets: [{data: c.cumulative_volume.values, borderColor: '#244fc0', backgroundColor: 'rgba(36,79,192,.35)', fill: true, tension: .2, pointRadius: 0}]
    }, {
      ...onMonthClick(c.cumulative_volume.keys),
      scales: commonScales(),
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Cumulative volume')}
    });
    chart('chart-monthly-volume', 'bar', {
      labels: c.monthly_volume.labels,
      datasets: [
        {type: 'bar', label: 'Purchase volume (excl. VAT)', data: c.monthly_volume.volume, backgroundColor: '#9bc7d5', yAxisID: 'volume'},
        {type: 'line', label: 'Units purchased', data: c.monthly_volume.quantity, borderColor: C.blue, pointRadius: 1, tension: .2, yAxisID: 'quantity'}
      ]
    }, {
      ...onMonthClick(c.monthly_volume.keys),
      scales: {
        x: {...axis, ticks: {font: {size: 9}}},
        volume: {...axis, position: 'left', beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}},
        quantity: {...axis, position: 'right', beginAtZero: true, grid: {drawOnChartArea: false}, ticks: {font: {size: 9}, callback: shortValue}}
      },
      plugins: {legend: {display: true, position: 'bottom', labels: {usePointStyle: true, boxWidth: 6, font: {size: 9}}}}
    });
    chart('chart-top-suppliers', 'bar', {
      labels: c.top_suppliers.labels,
      datasets: [{data: c.top_suppliers.values, backgroundColor: '#0d7da6', borderRadius: 0, barThickness: 9}]
    }, {
      ...clickOptions('supplier', c.top_suppliers.keys),
      indexAxis: 'y',
      scales: {x: {...axis, beginAtZero: true, ticks: {font: {size: 9}, callback: shortValue}}, y: {...axis, ticks: {font: {size: 8}}}},
      plugins: {legend: {display: false}, tooltip: tooltipMoney('Purchase volume')}
    });
  }

  const renderers = {
    sales: renderSales,
    products: renderProducts,
    customers: renderCustomers,
    inventory: renderInventory,
    suppliers: renderSuppliers
  };
  function detailRows(item) {
    const source = payload.charts[item.detail];
    if (!source) return [];
    if (source.labels && source.values) {
      return source.labels.map((label, index) => ({label, value: source.values[index]}));
    }
    if (source.labels && source.revenue) {
      const values = source.turnover || source.revenue;
      return source.labels.map((label, index) => ({label, value: values[index]}));
    }
    if (source.labels && source.stock_in) {
      return source.labels.map((label, index) => ({
        label,
        value: `${shortValue(source.stock_in[index])} in / ${shortValue(source.stock_out[index])} out`
      }));
    }
    return [];
  }
  function renderAnalysis() {
    const panel = $('#analysis-panel');
    const title = $('#analysis-title');
    const results = $('#analysis-results');
    document.querySelectorAll('.dashboard-kpi').forEach(button => {
      button.classList.toggle('selected', Number(button.dataset.kpiIndex) === selectedKpi);
    });
    if (selectedKpi === null) {
      panel.hidden = true;
      return;
    }
    const item = payload.kpis[selectedKpi];
    if (!item) return;
    title.textContent = `${item.label} · ${item.display}`;
    const rows = detailRows(item).slice(0, 5);
    results.innerHTML = rows.map(row => {
      const value = typeof row.value === 'number' ? moneyValue(row.value) : row.value;
      return `<div class="analysis-result"><span>${escapeHtml(row.label)}</span><b>${escapeHtml(value)}</b></div>`;
    }).join('') || '<p>No breakdown is available for this selection.</p>';
    panel.hidden = false;
  }
  function renderActiveFilters() {
    const region = $('#active-filters');
    const filters = payload.active_filters || [];
    region.innerHTML = filters.map(item =>
      `<button class="filter-chip" type="button" data-remove-filter="${escapeHtml(item.key)}">${escapeHtml(item.label)}: ${escapeHtml(item.value)} <span aria-hidden="true">×</span></button>`
    ).join('');
    if (filters.length) region.insertAdjacentHTML('beforeend', '<button class="filter-reset" type="button" data-reset-filters>Reset filters</button>');
    region.hidden = filters.length === 0;
    region.querySelectorAll('[data-remove-filter]').forEach(button => button.addEventListener('click', () => {
      delete payload.filters[button.dataset.removeFilter];
      refresh();
    }));
    region.querySelector('[data-reset-filters]')?.addEventListener('click', () => {
      payload.filters = {};
      refresh();
    });
  }
  function renderControls() {
    document.querySelectorAll('select[data-filter]').forEach(control => {
      control.value = payload.filters[control.dataset.filter] || '';
    });
  }
  function render(d) {
    payload = d;
    renderControls();
    renderActiveFilters();
    payload.kpis.forEach((item, index) => {
      const button = document.querySelector(`[data-kpi-index="${index}"]`);
      if (!button) return;
      button.querySelector('[data-kpi-value]').textContent = item.display;
      button.dataset.kpiDetail = item.detail || '';
      button.setAttribute('aria-label', `${item.label}: ${item.display}. Click for breakdown.`);
    });
    renderers[kind](payload);
    renderAnalysis();
  }
  async function refresh() {
    const version = ++refreshVersion;
    const query = new URLSearchParams(payload.filters);
    const banner = $('#banner');
    try {
      const response = await fetch(`/api/analytics/${kind}/?${query.toString()}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || response.statusText);
      if (version !== refreshVersion) return;
      banner.hidden = true;
      render(data);
    } catch (error) {
      if (version !== refreshVersion) return;
      banner.hidden = false;
      banner.textContent = `Dashboard data could not be refreshed: ${error.message}`;
    }
  }
  $('#dashboard-filters').addEventListener('change', event => {
    const control = event.target.closest('[data-filter]');
    if (!control) return;
    if (control.value) payload.filters[control.dataset.filter] = control.value;
    else delete payload.filters[control.dataset.filter];
    refresh();
  });
  $('#dashboard-filters').addEventListener('submit', event => event.preventDefault());
  document.querySelectorAll('.dashboard-kpi').forEach(button => button.addEventListener('click', () => {
    const index = Number(button.dataset.kpiIndex);
    selectedKpi = selectedKpi === index ? null : index;
    renderAnalysis();
  }));
  $('#analysis-close').addEventListener('click', () => {
    selectedKpi = null;
    renderAnalysis();
  });
  render(payload);
  return;
}

/* ---------------- data ---------------- */
async function run() {
  const q = new URLSearchParams({months: state.months}); if (state.category) q.set('category', state.category);
  const banner = $('#banner');
  try {
    const r = await fetch(`/api/${page}/?${q}`); const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.statusText);
    banner.hidden = true; RENDER[page](d);
  } catch (err) { banner.hidden = false; banner.textContent = 'Could not load data. ' + err.message; }
}
$('#period')?.addEventListener('change', e => { state.months = +e.target.value; run(); });
$('#chip')?.addEventListener('click', () => { state.category = null; run(); });
document.querySelectorAll('#metric button').forEach(b => b.onclick = () => {
  state.metric = b.dataset.m; document.querySelectorAll('#metric button').forEach(x => x.classList.toggle('on', x === b)); if (last) trend(); });
run();
})();
