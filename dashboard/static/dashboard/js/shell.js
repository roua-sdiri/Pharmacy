(() => {
  const $ = s => document.querySelector(s);
  // --- popovers (alerts + account) -------------------------------------------------------
  const pairs = [['#bell', '#bell-pop'], ['#avatar', '#user-pop']];
  const closeAll = except => pairs.forEach(([b, p]) => { if (p !== except) { $(p)?.setAttribute('hidden', ''); $(b)?.setAttribute('aria-expanded', 'false'); } });
  pairs.forEach(([b, p]) => $(b)?.addEventListener('click', e => {
    e.stopPropagation();
    const pop = $(p), open = pop.hasAttribute('hidden');
    closeAll(p);
    pop.toggleAttribute('hidden', !open); $(b).setAttribute('aria-expanded', String(open));
  }));
  document.addEventListener('click', e => { if (!e.target.closest('.pop')) closeAll(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeAll(); });
  // --- toasts ------------------------------------------------------------------------------
  document.querySelectorAll('.toast').forEach((t, i) => setTimeout(() => t.classList.add('out'), 4200 + i * 400));
  // --- greeting + count-up numbers (home page) ---------------------------------------------
  const hello = $('[data-hello]');
  if (hello) { const h = new Date().getHours(); hello.textContent = h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'; }
  const fmt = {int: n => Math.round(n).toLocaleString('en-US'), k: n => n >= 1e6 ? (n / 1e6).toFixed(2) + ' M' : n >= 1e3 ? (n / 1e3).toFixed(1) + ' K' : Math.round(n),
               pct: n => (n >= 0 ? '+' : '−') + Math.abs(n).toFixed(1) + ' %', dec: n => n.toFixed(2)};
  document.querySelectorAll('[data-count]').forEach(el => {
    const to = parseFloat(el.dataset.count), f = fmt[el.dataset.format || 'int'], t0 = performance.now();
    if (Number.isNaN(to)) return;
    const step = t => { const p = Math.min(1, (t - t0) / 900); el.textContent = f(to * (1 - Math.pow(1 - p, 3))) + (el.dataset.suffix || ''); if (p < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
  // --- reveal on scroll ----------------------------------------------------------------------
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), {threshold: .12}) : null;
  document.querySelectorAll('.reveal').forEach(el => io ? io.observe(el) : el.classList.add('in'));
  // --- auto-refresh of the AI status while the models train in the background --------------
  const waiting = $('[data-await-ai]');
  if (waiting) {
    const poll = async () => {
      try { const s = await (await fetch('/ai/status/')).json(); if (s.has_results && s.state !== 'training') return location.reload(); } catch (e) {}
      setTimeout(poll, 2500);
    };
    setTimeout(poll, 2500);
  }
})();
