/**
 * AI Widget - Dashboard'da AI önerilerini gösterir
 * /api/ai/recommendations ve /api/ai/dashboard/overview endpoint'lerinden veri çeker
 */
(function () {
  'use strict';

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  async function fetchJSON(url) {
    try {
      const r = await fetch(url, { credentials: 'same-origin' });
      if (!r.ok) return null;
      return await r.json();
    } catch {
      return null;
    }
  }

  function renderRecommendations(container, data) {
    container.innerHTML = '';
    if (!data || !data.recommendations || !data.recommendations.length) {
      container.appendChild(el('p', 'ai-widget-empty', 'Şu an için AI önerisi yok.'));
      return;
    }
    data.recommendations.forEach((rec) => {
      const card = el('div', 'ai-widget-card');
      card.appendChild(el('div', 'ai-widget-card-title', rec.title || 'Öneri'));
      card.appendChild(el('div', 'ai-widget-card-body', rec.message || rec.detail || ''));
      if (rec.confidence != null) {
        const badge = el('span', 'ai-widget-badge', '%' + Math.round(rec.confidence * 100));
        card.appendChild(badge);
      }
      container.appendChild(card);
    });
  }

  function renderOverview(container, data) {
    container.innerHTML = '';
    if (!data) {
      container.appendChild(el('p', 'ai-widget-empty', 'AI verisi yüklenemedi.'));
      return;
    }
    const grid = el('div', 'ai-widget-grid');
    if (data.kpis) {
      Object.entries(data.kpis).forEach(([k, v]) => {
        const cell = el('div', 'ai-widget-kpi');
        cell.appendChild(el('div', 'ai-widget-kpi-label', k));
        cell.appendChild(el('div', 'ai-widget-kpi-value', v));
        grid.appendChild(cell);
      });
    }
    container.appendChild(grid);
  }

  async function init() {
    const recContainer = document.getElementById('ai-recommendations');
    const overviewContainer = document.getElementById('ai-overview');
    if (!recContainer && !overviewContainer) return;

    if (recContainer) {
      const recs = await fetchJSON('/api/ai/dashboard/recommendations');
      renderRecommendations(recContainer, recs);
    }
    if (overviewContainer) {
      const overview = await fetchJSON('/api/ai/dashboard/overview');
      renderOverview(overviewContainer, overview);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
