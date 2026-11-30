/* ============================================================
   學生端 AI 學習記錄
   - 側欄：最近 3 則 + 累計／本週／連續天數
   - Modal：篩選、統計、逐則展開完整回答
   資料來源：GET /api/learning-records（只取目前學生）
   ============================================================ */
(function () {
  'use strict';

  var $ = function (s, c) { return (c || document).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || document).querySelectorAll(s)); };
  var modal = $('#learning-modal');
  if (!modal) return;

  var t = function (key, vars) {
    return window.t ? window.t(key, vars) : key;
  };
  var state = {
    kind: 'all',
    open: false,
    loading: false,
    controller: null,
    data: null,
    focusId: null,
    loadToken: 0
  };
  var els = {
    modal: modal,
    close: $('#learning-close'),
    open: $('#learning-open'),
    openAll: $('#learning-view-all'),
    stats: $('#learning-stats'),
    miniStats: $('#learning-mini-stats'),
    miniList: $('#learning-mini-list'),
    list: $('#learning-list'),
    empty: $('#learning-empty'),
    loading: $('#learning-loading'),
    error: $('#learning-error'),
    errorText: $('#learning-error-text'),
    retry: $('#learning-retry'),
    refresh: $('#learning-refresh'),
    filters: $('#learning-filters')
  };
  var KIND_LABELS = {
    chat: 'learn.chat',
    image: 'learn.image',
    document: 'learn.document',
    photo: 'learn.photo'
  };
  var SOURCE_LABELS = {
    knowledge_base: 'learn.source.knowledge_base',
    web: 'learn.source.web',
    image: 'learn.source.image',
    document: 'learn.source.document',
    vision: 'learn.source.vision',
    none: 'learn.source.none'
  };

  function show(node) { if (node) node.classList.remove('hidden'); }
  function hide(node) { if (node) node.classList.add('hidden'); }
  function text(node, value) { if (node) node.textContent = value == null ? '' : String(value); }
  function clampText(value, limit) {
    var clean = String(value || '').replace(/\s+/g, ' ').trim();
    return clean.length > limit ? clean.slice(0, limit - 1) + '…' : clean;
  }
  function kindLabel(kind) { return t(KIND_LABELS[kind] || 'learn.chat'); }
  function sourceLabel(source) {
    if (!source) return t('learn.source.none');
    var key = SOURCE_LABELS[source];
    return key ? t(key) : source;
  }
  function uiLocale() {
    var lang = (window.I18N && window.I18N.getLang && window.I18N.getLang()) || 'en';
    if (lang === 'zh-TW') return 'zh-TW';
    if (lang === 'zh') return 'zh-CN';
    return lang || 'en';
  }
  function formatTime(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (isNaN(date.getTime())) return iso;
    try {
      return new Intl.DateTimeFormat(uiLocale(), {
        month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
      }).format(date);
    } catch (e) {
      return date.toLocaleString();
    }
  }
  function api(url) {
    return fetch(url).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (body) {
        if (!res.ok || !body || body.ok === false) {
          throw new Error((body && body.error) || t('learn.error'));
        }
        return body.data || {};
      });
    });
  }
  function endpoint(limit, kind) {
    var params = new URLSearchParams();
    params.set('limit', String(limit || 50));
    params.set('kind', kind || 'all');
    return '/api/learning-records?' + params.toString();
  }

  function statCard(label, value, suffix) {
    var card = document.createElement('div');
    card.className = 'learning-stat';
    var strong = document.createElement('strong');
    strong.textContent = String(value == null ? 0 : value);
    var span = document.createElement('span');
    span.textContent = label;
    card.appendChild(strong);
    if (suffix) {
      var small = document.createElement('small');
      small.textContent = suffix;
      card.appendChild(small);
    }
    card.appendChild(span);
    return card;
  }

  function renderStats(target, stats, mini) {
    if (!target) return;
    target.innerHTML = '';
    stats = stats || {};
    var cards = mini
      ? [
        statCard(t('learn.total'), stats.total || 0, t('learn.totalShort')),
        statCard(t('learn.thisWeek'), stats.week || 0, t('learn.weekShort')),
        statCard(t('learn.streak'), stats.streak || 0, t('learn.streakShort'))
      ]
      : [
        statCard(t('learn.total'), stats.total || 0),
        statCard(t('learn.thisWeek'), stats.week || 0),
        statCard(t('learn.activeDays'), stats.active_days || 0),
        statCard(t('learn.streak'), stats.streak || 0)
      ];
    cards.forEach(function (card) { target.appendChild(card); });
  }

  function buildRecord(record) {
    var details = document.createElement('details');
    details.className = 'learning-record';
    details.dataset.id = String(record.id || '');
    if (state.focusId && String(record.id) === String(state.focusId)) details.open = true;

    var summary = document.createElement('summary');
    var main = document.createElement('span');
    main.className = 'learning-record-main';
    var kind = document.createElement('span');
    kind.className = 'learning-kind learning-kind-' + (record.kind || 'chat');
    kind.textContent = kindLabel(record.kind);
    var question = document.createElement('strong');
    question.textContent = record.question || t('learn.questionFallback');
    var excerpt = document.createElement('span');
    excerpt.className = 'learning-excerpt';
    excerpt.textContent = clampText(record.answer, 150) || t('learn.answerLabel');
    main.appendChild(kind);
    main.appendChild(question);
    main.appendChild(excerpt);

    var meta = document.createElement('span');
    meta.className = 'learning-record-meta';
    var time = document.createElement('time');
    time.dateTime = record.created_at || '';
    time.textContent = formatTime(record.created_at);
    var source = document.createElement('span');
    source.className = 'learning-source';
    source.textContent = sourceLabel(record.source);
    meta.appendChild(time);
    meta.appendChild(source);
    summary.appendChild(main);
    summary.appendChild(meta);

    var answer = document.createElement('div');
    answer.className = 'learning-answer';
    var label = document.createElement('span');
    label.className = 'learning-answer-label';
    label.textContent = t('learn.answerLabel');
    var body = document.createElement('div');
    body.className = 'learning-answer-text';
    body.textContent = record.answer || '';
    answer.appendChild(label);
    answer.appendChild(body);

    details.appendChild(summary);
    details.appendChild(answer);
    return details;
  }

  function renderRecords(records, target, mini) {
    if (!target) return;
    target.innerHTML = '';
    records = records || [];
    if (!records.length) {
      if (!mini) return;
      var empty = document.createElement('p');
      empty.className = 'learning-mini-empty';
      empty.textContent = t('learn.emptyMini');
      target.appendChild(empty);
      return;
    }
    records.forEach(function (record) {
      if (!mini) {
        target.appendChild(buildRecord(record));
        return;
      }
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'learning-mini-item';
      var top = document.createElement('span');
      top.className = 'learning-mini-top';
      var kind = document.createElement('span');
      kind.className = 'learning-kind learning-kind-' + (record.kind || 'chat');
      kind.textContent = kindLabel(record.kind);
      var time = document.createElement('time');
      time.textContent = formatTime(record.created_at);
      top.appendChild(kind);
      top.appendChild(time);
      var question = document.createElement('strong');
      question.textContent = clampText(record.question || t('learn.questionFallback'), 72);
      button.appendChild(top);
      button.appendChild(question);
      button.addEventListener('click', function () {
        openModal('all', record.id);
      });
      target.appendChild(button);
    });
  }

  function setFilters(kind) {
    if (!els.filters) return;
    $$('[data-learn-kind]', els.filters).forEach(function (chip) {
      var active = chip.getAttribute('data-learn-kind') === kind;
      chip.classList.toggle('active', active);
      chip.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function loadMini() {
    return api(endpoint(4, 'all')).then(function (data) {
      renderStats(els.miniStats, data.stats || {}, true);
      renderRecords((data.records || []).slice(0, 3), els.miniList, true);
    }).catch(function () {
      if (els.miniList) {
        els.miniList.innerHTML = '';
        var p = document.createElement('p');
        p.className = 'learning-mini-empty';
        p.textContent = t('learn.emptyMini');
        els.miniList.appendChild(p);
      }
    });
  }

  function loadModal() {
    if (!state.open) return Promise.resolve();
    var token = ++state.loadToken;
    state.loading = true;
    hide(els.error);
    hide(els.empty);
    show(els.loading);
    if (els.list) els.list.innerHTML = '';
    return api(endpoint(100, state.kind)).then(function (data) {
      if (token !== state.loadToken) return;
      state.loading = false;
      state.data = data;
      hide(els.loading);
      renderStats(els.stats, data.stats || {}, false);
      renderRecords(data.records || [], els.list, false);
      if (!(data.records || []).length) {
        show(els.empty);
        text(els.empty.querySelector('strong'), t('learn.empty'));
        text(els.empty.querySelector('p'), t('learn.emptyHint'));
      } else {
        hide(els.empty);
      }
      if (state.focusId) {
        var target = els.list ? els.list.querySelector('[data-id="' + state.focusId + '"]') : null;
        if (target) {
          target.open = true;
          try { target.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) {}
        }
        state.focusId = null;
      }
    }).catch(function (err) {
      if (token !== state.loadToken) return;
      state.loading = false;
      hide(els.loading);
      show(els.error);
      text(els.errorText, (err && err.message) || t('learn.error'));
    });
  }

  function openModal(kind, focusId) {
    state.kind = kind || 'all';
    state.focusId = focusId || null;
    state.open = true;
    setFilters(state.kind);
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    show(els.loading);
    hide(els.error);
    hide(els.empty);
    loadModal();
    setTimeout(function () {
      if (els.close) els.close.focus();
    }, 40);
  }

  function closeModal() {
    state.open = false;
    state.loadToken++;
    if (state.controller) {
      try { state.controller.abort(); } catch (e) {}
      state.controller = null;
    }
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
  }

  function refresh() {
    loadMini();
    if (state.open) loadModal();
  }

  if (els.open) els.open.addEventListener('click', function () { openModal('all'); });
  if (els.openAll) els.openAll.addEventListener('click', function () { openModal('all'); });
  if (els.close) els.close.addEventListener('click', closeModal);
  var backdrop = modal.querySelector('[data-learning-close]');
  if (backdrop) backdrop.addEventListener('click', closeModal);
  if (els.retry) els.retry.addEventListener('click', loadModal);
  if (els.refresh) els.refresh.addEventListener('click', refresh);
  if (els.filters) {
    $$('[data-learn-kind]', els.filters).forEach(function (chip) {
      chip.setAttribute('aria-pressed', chip.classList.contains('active') ? 'true' : 'false');
      chip.addEventListener('click', function () {
        state.kind = chip.getAttribute('data-learn-kind') || 'all';
        setFilters(state.kind);
        loadModal();
      });
    });
  }
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && modal.classList.contains('open')) closeModal();
  });

  var refreshTimer = 0;
  window.addEventListener('junqiao:ai-answer', function () {
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(refresh, 500);
  });

  window.JunqiaoLearning = { refresh: refresh, open: openModal };
  loadMini();
})();
