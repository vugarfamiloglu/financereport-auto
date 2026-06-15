/* Dashboard charts via Chart.js (vendored). Reads a JSON payload embedded in
   the page and re-renders on theme change. Hover tooltips are built in. */
(function () {
  'use strict';
  const dataEl = document.getElementById('charts-data');
  if (!dataEl || typeof Chart === 'undefined') return;

  let payload;
  try { payload = JSON.parse(dataEl.textContent); } catch (e) { return; }

  const charts = [];
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function palette() {
    return {
      green: css('--green'), gold: css('--gold'), neg: css('--neg'), pos: css('--pos'),
      ink: css('--ink'), muted: css('--muted'), grid: css('--grid'), surface: css('--surface'), faint: css('--faint'),
    };
  }
  const sym = (payload.symbol || '$');
  const money = (v) => sym + Number(v || 0).toLocaleString('en-US', { maximumFractionDigits: 0 });
  function tooltip(c) {
    return {
      backgroundColor: c.surface, titleColor: c.ink, bodyColor: c.muted, borderColor: c.grid, borderWidth: 1,
      padding: 10, cornerRadius: 8, displayColors: false,
      titleFont: { family: 'Fraunces', weight: '600', size: 13 }, bodyFont: { family: 'JetBrains Mono', size: 12 },
    };
  }

  function build() {
    const c = palette();

    const trend = document.getElementById('chartTrend');
    if (trend && payload.trend) {
      charts.push(new Chart(trend, {
        type: 'line',
        data: {
          labels: payload.trend.labels,
          datasets: [
            { label: 'Income', data: payload.trend.income, borderColor: c.green, backgroundColor: c.green, tension: 0.36, borderWidth: 2.4, pointRadius: 0, pointHoverRadius: 5 },
            { label: 'Expense', data: payload.trend.expense, borderColor: c.neg, backgroundColor: c.neg, tension: 0.36, borderWidth: 2.4, pointRadius: 0, pointHoverRadius: 5 },
            { label: 'Net', data: payload.trend.net, borderColor: c.gold, backgroundColor: c.gold, borderDash: [5, 4], tension: 0.36, borderWidth: 2, pointRadius: 0, pointHoverRadius: 5 },
          ],
        },
        options: {
          responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { labels: { color: c.muted, font: { family: 'Inter', size: 12 }, usePointStyle: true, boxWidth: 8, padding: 14 } },
            tooltip: { ...tooltip(c), callbacks: { label: (i) => `${i.dataset.label}: ${money(i.raw)}` } },
          },
          scales: {
            x: { grid: { display: false }, ticks: { color: c.muted, font: { family: 'JetBrains Mono', size: 10 } } },
            y: { grid: { color: c.grid }, ticks: { color: c.muted, font: { family: 'JetBrains Mono', size: 10 }, callback: (v) => money(v) } },
          },
        },
      }));
    }

    const expense = document.getElementById('chartExpense');
    if (expense && payload.expense_mix) {
      const colors = [c.neg, c.gold, c.green, c.muted, '#8a6d3b', '#5b7a8a', '#a85a4a', '#6b8a5b', '#7a5b8a'];
      charts.push(new Chart(expense, {
        type: 'doughnut',
        data: { labels: payload.expense_mix.labels, datasets: [{ data: payload.expense_mix.values, backgroundColor: colors, borderColor: c.surface, borderWidth: 3, hoverOffset: 6 }] },
        options: {
          responsive: true, maintainAspectRatio: false, cutout: '62%',
          plugins: {
            legend: { position: 'right', labels: { color: c.muted, font: { family: 'Inter', size: 11.5 }, usePointStyle: true, boxWidth: 9, padding: 9 } },
            tooltip: { ...tooltip(c), callbacks: { label: (i) => `${i.label}: ${money(i.raw)}` } },
          },
        },
      }));
    }

    const cash = document.getElementById('chartCash');
    if (cash && payload.cash) {
      charts.push(new Chart(cash, {
        type: 'bar',
        data: { labels: payload.cash.labels, datasets: [{ data: payload.cash.values, backgroundColor: payload.cash.values.map((v) => (v >= 0 ? c.green : c.neg)), borderRadius: 6, maxBarThickness: 54 }] },
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { legend: { display: false }, tooltip: { ...tooltip(c), callbacks: { label: (i) => money(i.raw) } } },
          scales: {
            x: { grid: { display: false }, ticks: { color: c.muted, font: { family: 'Inter', size: 11.5 } } },
            y: { grid: { color: c.grid }, ticks: { color: c.muted, font: { family: 'JetBrains Mono', size: 10 }, callback: (v) => money(v) } },
          },
        },
      }));
    }
  }

  function destroy() { while (charts.length) charts.pop().destroy(); }
  build();
  window.addEventListener('themechange', () => { destroy(); build(); });
})();
