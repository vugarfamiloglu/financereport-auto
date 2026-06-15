/* FinanceReport Auto — UI behaviour: theme, sidebar, period picker,
   resizable tables, confirm modal, log polling. Dependency-free. */
(function () {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  /* ---- Theme ---- */
  const root = document.documentElement;
  function syncThemeIcon() {
    const dark = root.getAttribute('data-theme') === 'dark';
    const sun = $('.i-sun'), moon = $('.i-moon');
    if (sun && moon) { sun.style.display = dark ? '' : 'none'; moon.style.display = dark ? 'none' : ''; }
  }
  syncThemeIcon();
  const themeBtn = $('#themeToggle');
  if (themeBtn) themeBtn.addEventListener('click', () => {
    const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('fr-theme', next); } catch (e) {}
    syncThemeIcon();
    window.dispatchEvent(new CustomEvent('themechange', { detail: next }));
  });

  /* ---- Sidebar: compact (desktop) / drawer (mobile) ---- */
  const shell = $('#shell');
  if (shell && localStorage.getItem('fr-compact') === '1') shell.classList.add('compact');
  const compactBtn = $('#compactToggle');
  if (compactBtn) compactBtn.addEventListener('click', () => {
    if (window.innerWidth <= 860) { shell.classList.toggle('mobile-open'); return; }
    shell.classList.toggle('compact');
    try { localStorage.setItem('fr-compact', shell.classList.contains('compact') ? '1' : '0'); } catch (e) {}
  });

  /* ---- Period picker ---- */
  const form = $('#periodForm');
  if (form) {
    const kindInput = $('#periodKind'), yearInput = $('#periodYear'), indexInput = $('#periodIndex');
    const go = () => { form.action = form.dataset.path; form.submit(); };
    $$('.seg-btn', form).forEach((btn) => btn.addEventListener('click', () => {
      kindInput.value = btn.dataset.kind;
      indexInput.value = '0'; // server resolves to the latest period of this kind
      go();
    }));
    const sel = $('#periodSelect');
    if (sel) {
      const initial = sel.value;
      sel.addEventListener('change', () => {
        if (sel.value === initial) return; // ignore browser form-restore noise
        const [y, i] = sel.value.split(':');
        yearInput.value = y; indexInput.value = i;
        go();
      });
    }
  }

  /* ---- Resizable table columns ---- */
  $$('table.rt[data-rt]').forEach((table) => {
    const id = table.getAttribute('data-rt');
    const cols = $$('col', table);
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem('fr-cols-' + id) || 'null'); } catch (e) {}
    if (saved && saved.length === cols.length) cols.forEach((c, i) => (c.style.width = saved[i] + 'px'));

    let drag = null;
    $$('th', table).forEach((th, i) => {
      if (i >= cols.length - 1) return;
      const grip = document.createElement('span');
      grip.className = 'col-resizer';
      th.appendChild(grip);
      grip.addEventListener('mousedown', (e) => {
        drag = { i, x: e.clientX, w: cols[i].getBoundingClientRect().width };
        grip.classList.add('dragging');
        document.body.style.cursor = 'col-resize';
        e.preventDefault();
      });
    });
    window.addEventListener('mousemove', (e) => {
      if (!drag) return;
      cols[drag.i].style.width = Math.max(60, drag.w + e.clientX - drag.x) + 'px';
    });
    window.addEventListener('mouseup', () => {
      if (!drag) return;
      drag = null;
      document.body.style.cursor = '';
      $$('.col-resizer.dragging', table).forEach((g) => g.classList.remove('dragging'));
      try { localStorage.setItem('fr-cols-' + id, JSON.stringify(cols.map((c) => Math.round(c.getBoundingClientRect().width)))); } catch (e) {}
    });
  });

  /* ---- Confirm modal (replaces window.confirm for destructive forms) ---- */
  const overlay = $('#confirmModal');
  let pendingForm = null;
  $$('form.confirm').forEach((f) => f.addEventListener('submit', (e) => {
    if (f.dataset.confirmed) return;
    e.preventDefault();
    pendingForm = f;
    $('#confirmTitle').textContent = f.dataset.title || 'Are you sure?';
    $('#confirmText').textContent = f.dataset.text || 'This action cannot be undone.';
    overlay.classList.add('open');
  }));
  if (overlay) {
    $('#confirmCancel').addEventListener('click', () => { overlay.classList.remove('open'); pendingForm = null; });
    overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) { overlay.classList.remove('open'); pendingForm = null; } });
    $('#confirmOk').addEventListener('click', () => {
      if (pendingForm) { pendingForm.dataset.confirmed = '1'; pendingForm.submit(); }
      overlay.classList.remove('open');
    });
  }

  /* ---- Auto-dismiss toasts ---- */
  $$('#toasts .toast').forEach((t) => setTimeout(() => { t.style.transition = 'opacity .4s'; t.style.opacity = '0'; setTimeout(() => t.remove(), 400); }, 4200));

  /* ---- Log monitor polling ---- */
  const stream = $('#logStream');
  if (stream) {
    const levelSel = $('#logLevel');
    let live = true;
    const liveBtn = $('#logLive');
    if (liveBtn) liveBtn.addEventListener('click', () => {
      live = !live;
      liveBtn.classList.toggle('primary', live);
      liveBtn.textContent = live ? '● Live tail on' : '○ Live tail off';
    });
    async function poll() {
      try {
        const level = levelSel ? levelSel.value : 'all';
        const res = await fetch('/logs/feed/?level=' + encodeURIComponent(level));
        const data = await res.json();
        stream.innerHTML = data.logs.map((l) =>
          `<div class="log-line"><span class="log-time">${l.created_at}</span>` +
          `<span class="log-lvl ${l.level}">${l.level}</span>` +
          `<span class="log-msg"><span class="log-src">[${l.source}]</span> ${escapeHtml(l.message)}</span></div>`
        ).join('') || '<div class="empty">No log entries.</div>';
      } catch (e) {}
    }
    function escapeHtml(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }
    poll();
    if (levelSel) levelSel.addEventListener('change', poll);
    setInterval(() => { if (live) poll(); }, 3000);
  }
})();
