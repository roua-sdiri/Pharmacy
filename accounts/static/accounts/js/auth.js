(() => {
  document.querySelectorAll('[data-eye]').forEach(btn => btn.addEventListener('click', () => {
    const input = btn.parentElement.querySelector('input');
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    btn.textContent = show ? 'Hide' : 'Show';
  }));
  const meter = document.querySelector('[data-meter]');
  const pw = document.querySelector('input[name=password1]');
  if (meter && pw) {
    const bar = meter.querySelector('i'), txt = meter.querySelector('small');
    const labels = ['Too weak', 'Weak', 'Okay', 'Good', 'Strong'];
    pw.addEventListener('input', () => {
      const v = pw.value;
      let s = 0;
      if (v.length >= 8) s++;
      if (v.length >= 12) s++;
      if (/[a-z]/.test(v) && /[A-Z]/.test(v)) s++;
      if (/\d/.test(v)) s++;
      if (/[^A-Za-z0-9]/.test(v)) s++;
      s = Math.min(4, Math.max(v ? 0 : -1, s - (v.length < 8 ? 1 : 0)));
      meter.dataset.level = s;
      bar.style.width = v ? (s + 1) * 20 + '%' : '0';
      txt.textContent = v ? labels[Math.max(0, s)] : 'Use 8+ characters, mixing letters and numbers.';
    });
  }
  const confirm = document.querySelector('input[name=password2]');
  if (confirm && pw) confirm.addEventListener('input', () => confirm.classList.toggle('bad', confirm.value && confirm.value !== pw.value));
})();
