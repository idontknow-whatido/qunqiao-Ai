/* ============================================================
   均穚 AI —— 前端互動邏輯
   主題 / 選單 / 本地化 modal / 學生端 / 教師端 / 圖片分析
   ============================================================ */
(function () {
  'use strict';

  const $ = (s, c) => (c || document).querySelector(s);
  const $$ = (s, c) => Array.from((c || document).querySelectorAll(s));
  const ROLE = document.body.getAttribute('data-role') || 'student';
  // 目前 UI 語言（由 i18n.js 決定）；所有 AI 請求都帶上，讓 AI 用同語言回答
  const uiLang = () => (window.I18N && window.I18N.getLang()) || 'en';

  /* ---------- Toast ---------- */
  let toastTimer;
  function toast(msg) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 3000);
  }

  /* ---------- 全域生成中提示（滾輪） ---------- */
  let busyTimer;
  function setBusy(on, message) {
    const el = $('#ai-busy');
    if (!el) return;
    clearTimeout(busyTimer);
    if (on) {
      const text = $('#ai-busy-text');
      if (text) text.textContent = message || t('common.working');
      el.classList.remove('hidden');
      requestAnimationFrame(() => el.classList.add('show'));
    } else {
      el.classList.remove('show');
      busyTimer = setTimeout(() => el.classList.add('hidden'), 180);
    }
  }
  window.JunqiaoUI = { busy: setBusy };

  /* ---------- 主題切換 ---------- */
  const themeToggle = $('#theme-toggle');
  if (themeToggle) {
    const applyLabel = () => {
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      themeToggle.setAttribute('aria-label', dark ? t('nav.lightMode') : t('nav.darkMode'));
    };
    applyLabel();
    themeToggle.addEventListener('click', () => {
      const root = document.documentElement;
      const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      applyLabel();
      try { localStorage.setItem('junqiao-theme', next); } catch (e) {}
    });
  }

  /* ---------- 行動版選單 ---------- */
  const menuToggle = $('#menu-toggle');
  const mainNav = $('#main-nav');
  if (menuToggle && mainNav) {
    menuToggle.addEventListener('click', () => {
      const open = mainNav.classList.toggle('open');
      menuToggle.setAttribute('aria-expanded', String(open));
      menuToggle.setAttribute('aria-label', open ? t('nav.closeMenu') : t('nav.openMenu'));
    });
    $$('.nav-link', mainNav).forEach((a) => a.addEventListener('click', () => {
      mainNav.classList.remove('open');
      menuToggle.setAttribute('aria-expanded', 'false');
    }));
  }

  /* ---------- 本地化設定 modal ---------- */
  const locModal = $('#loc-modal');
  const openLoc = () => { if (locModal) { locModal.classList.add('open'); locModal.setAttribute('aria-hidden', 'false'); } };
  const closeLoc = () => { if (locModal) { locModal.classList.remove('open'); locModal.setAttribute('aria-hidden', 'true'); } };
  const locToggle = $('#loc-toggle');
  if (locToggle) locToggle.addEventListener('click', openLoc);
  const locClose = $('#loc-close');
  if (locClose) locClose.addEventListener('click', closeLoc);
  if (locModal) {
    $$('[data-close]', locModal).forEach((el) => el.addEventListener('click', closeLoc));
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && locModal && locModal.classList.contains('open')) closeLoc();
  });

  /* ---------- 分頁切換＋藍磚指示線 ---------- */
  const tabBar = $('.tabs');
  let tabIndicator = null;
  function moveTabIndicator(tab) {
    if (!tabBar || !tabIndicator || !tab) return;
    const left = Math.max(0, tab.offsetLeft + (tab.offsetWidth - tabIndicator.offsetWidth) / 2);
    tabIndicator.style.transform = 'translateX(' + left + 'px)';
  }
  function activeTab() {
    return (tabBar && ($('.tab.active', tabBar) || $('.tab', tabBar))) || null;
  }
  if (tabBar) {
    tabIndicator = document.createElement('span');
    tabIndicator.className = 'tab-indicator';
    tabIndicator.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < 4; i += 1) tabIndicator.appendChild(document.createElement('i'));
    tabBar.appendChild(tabIndicator);
    requestAnimationFrame(() => moveTabIndicator(activeTab()));
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => moveTabIndicator(activeTab())).catch(() => {});
    }
    window.addEventListener('resize', () => moveTabIndicator(activeTab()));
  }
  $$('.tab').forEach((tab) => {
    // 初始選取狀態同步給螢幕閱讀器
    tab.setAttribute('aria-selected', tab.classList.contains('active') ? 'true' : 'false');
    tab.addEventListener('click', () => {
      $$('.tab').forEach((t) => {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      $$('.panel').forEach((p) => p.classList.remove('active'));
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      const panel = $('.panel[data-panel="' + tab.dataset.tab + '"]');
      if (panel) panel.classList.add('active');
      if (tabBar) {
        const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (tabBar.scrollTo) {
          tabBar.scrollTo({
            left: Math.max(0, tab.offsetLeft - 12),
            behavior: reduce ? 'auto' : 'smooth',
          });
        } else {
          tabBar.scrollLeft = Math.max(0, tab.offsetLeft - 12);
        }
      }
      moveTabIndicator(tab);
    });
  });

  /* ---------- 網路工具 ---------- */
  async function post(url, data, options) {
    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data || {}),
        signal: options && options.signal,
      });
      return await res.json();
    } catch (e) {
      if (e && e.name === 'AbortError') return { ok: false, cancelled: true };
      return { ok: false, error: t('common.networkError') };
    }
  }
  async function getJSON(url) {
    try { return await fetch(url).then((r) => r.json()); }
    catch (e) { return { ok: false }; }
  }
  // 下載 Word 檔：把教材/題目 POST 給後端產生 .docx，再用 Blob 觸發瀏覽器下載
  async function downloadDocx(type, payload, filename) {
    try {
      const res = await fetch('/api/export/docx', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({ type: type }, payload)),
      });
      if (!res.ok) { toast(t('common.downloadFailed')); return; }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename || (type === 'questions' ? 'questions.docx' : 'material.docx');
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast(t('common.downloadFailed'));
    }
  }

  function setLoading(btn, loading, loadingText) {
    if (!btn) return;
    if (loading) {
      btn.dataset.orig = btn.textContent;
      btn.textContent = loadingText || t('common.working');
      btn.disabled = true;
    } else {
      btn.textContent = btn.dataset.orig || btn.textContent;
      btn.disabled = false;
    }
  }

  /* ---------- 教師端登入 / 註冊 / 登出 ---------- */
  const authTabs = $$('.auth-tab');
  authTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      $$('.auth-tab').forEach((t) => t.classList.remove('active'));
      $$('.auth-panel').forEach((p) => p.classList.remove('active'));
      tab.classList.add('active');
      const panel = $('.auth-panel[data-auth-panel="' + tab.dataset.authTab + '"]');
      if (panel) panel.classList.add('active');
    });
  });

  function showAuthError(which, msg) {
    const el = $('[data-auth-error="' + which + '"]');
    if (el) { el.textContent = msg; el.classList.remove('hidden'); }
  }

  const loginForm = $('#login-form');
  if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const username = ($('#login-username') || {}).value || '';
      const password = ($('#login-password') || {}).value || '';
      if (!username.trim() || !password) { showAuthError('login', t('auth.required')); return; }
      const btn = $('#login-submit');
      setLoading(btn, true, t('auth.loggingIn'));
      const res = await post('/api/auth/login', { username: username.trim(), password });
      setLoading(btn, false);
      if (res && res.ok) { location.href = '/teacher'; }
      else { showAuthError('login', (res && res.error) || t('auth.wrong')); }
    });
  }

  const registerForm = $('#register-form');
  if (registerForm) {
    registerForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const username = ($('#reg-username') || {}).value || '';
      const password = ($('#reg-password') || {}).value || '';
      const displayName = ($('#reg-name') || {}).value || '';
      if (!username.trim() || !password) { showAuthError('register', t('auth.required')); return; }
      const btn = $('#register-submit');
      setLoading(btn, true, t('auth.registering'));
      const res = await post('/api/auth/register', {
        username: username.trim(), password, display_name: displayName.trim(),
      });
      setLoading(btn, false);
      if (res && res.ok) { location.href = '/teacher'; }
      else {
        const msg = (res && res.code === 'username_taken') ? t('auth.usernameTaken')
                  : ((res && res.error) || t('auth.wrong'));
        showAuthError('register', msg);
      }
    });
  }

  const logoutBtn = $('#logout-btn');
  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      await post('/api/auth/logout', {});
      location.href = '/login';
    });
  }

  /* ---------- 本地化設定（共享） ---------- */
  const LOC_KEY = 'junqiao-loc';
  function getLoc() {
    try { return JSON.parse(localStorage.getItem(LOC_KEY)) || {}; } catch (e) { return {}; }
  }
  function saveLoc(obj) {
    try { localStorage.setItem(LOC_KEY, JSON.stringify(obj)); } catch (e) {}
  }

  /* ---------- 題目卡片 ---------- */
  function baseProblem(p) {
    const card = document.createElement('div');
    card.className = 'card problem';
    const meta = document.createElement('div');
    meta.className = 'problem-meta';
    [p.subject, p.grade, p.type, p.difficulty].filter(Boolean).forEach((b) => {
      const s = document.createElement('span');
      s.className = 'badge';
      s.textContent = b;
      meta.appendChild(s);
    });
    card.appendChild(meta);
    const q = document.createElement('div');
    q.className = 'problem-question';
    q.textContent = texToText(p.question || '');
    card.appendChild(q);
    return card;
  }

  function addAnswerToggle(card, p) {
    if (!p.answer && !p.explanation) return;
    const detail = document.createElement('div');
    detail.className = 'problem-detail hidden';
    if (p.answer) {
      const a = document.createElement('div');
      a.className = 'ans';
      a.innerHTML = '<strong>' + t('common.answer') + '</strong>';
      a.appendChild(document.createTextNode(texToText(p.answer)));
      detail.appendChild(a);
    }
    if (p.explanation) {
      const e = document.createElement('div');
      e.innerHTML = '<strong>' + t('common.explanation') + '</strong>';
      e.appendChild(document.createTextNode(texToText(p.explanation)));
      detail.appendChild(e);
    }
    card.appendChild(detail);
    const toggle = document.createElement('button');
    toggle.className = 'btn btn-ghost btn-sm';
    toggle.type = 'button';
    toggle.textContent = t('common.showAnswer');
    toggle.addEventListener('click', () => {
      const hidden = detail.classList.toggle('hidden');
      toggle.textContent = hidden ? t('common.showAnswer') : t('common.hideAnswer');
    });
    card.appendChild(toggle);
  }

  function renderList(container, list) {
    if (!container) return;
    container.innerHTML = '';
    if (!list || !list.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = t('common.noMatching');
      container.appendChild(empty);
      return;
    }
    list.forEach((p) => {
      const card = baseProblem(p);
      addAnswerToggle(card, p);
      container.appendChild(card);
    });
  }

  /* ============================================================
     AI 對話（學生端／教師端共用，含 RAG 來源 + 圖片分析）
     ============================================================ */
  const chatForm = $('#chat-form');
  if (chatForm) {
    const chatLog = $('#chat-log');
    const chatInput = $('#chat-input');
    let history = [];
    let lastImage = null;
    // 由 snap.js 設定：下一次文字訊息要附帶的原圖（只附一次）
    let pendingImage = null;
    // 最近一次由「拍照搜題」確認的題目；之後每次追問都會帶給後端
    let lastQuestionContext = null;

    const SOURCE_LABEL = {
      knowledge_base: [t('chat.sourceKB'), 'kb'],
      web: [t('chat.sourceWeb'), 'web'],
      image: [t('chat.sourceImage'), 'image'],
      document: [t('chat.sourceDocument'), 'doc'],
      qbank: [t('snap.bankNotice'), 'qbank'],
      qbank_candidate: [t('snap.similarNotice'), 'qbank'],
      qbank_miss: [t('snap.aiNotice'), 'qbank-miss'],
    };

    // 語音輸出：把 AI 回覆唸出來（方便低資源地區、閱讀困難的學生用聽的）
    let speakingBtn = null;
    function speakReply(text, btn) {
      if (!('speechSynthesis' in window)) { toast(t('chat.noSpeech')); return; }
      if (speechSynthesis.speaking && speakingBtn === btn) { speechSynthesis.cancel(); return; }
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = voiceLang() || 'zh-CN';
      u.rate = 1.0;
      u.onend = u.onerror = () => { if (btn) btn.textContent = '🔊'; speakingBtn = null; };
      speechSynthesis.speak(u);
      speakingBtn = btn;
      if (btn) btn.textContent = '⏹';
    }

    function appendMsg(role, text, used, imageUrl, citations, messageId) {
      const wrap = document.createElement('div');
      wrap.className = 'msg ' + (role === 'user' ? 'msg-user' : 'msg-ai');

      if (role === 'ai') {
        const avatar = document.createElement('span');
        avatar.className = 'msg-avatar';
        avatar.textContent = '✦';
        wrap.appendChild(avatar);
      }

      const body = document.createElement('div');
      body.className = 'msg-body';
      const bubble = document.createElement('div');
      bubble.className = 'bubble';
      // 使用者訊息可附一張原圖（放在文字上方，方便辨認是哪張照片）
      if (role === 'user' && imageUrl) {
        const img = document.createElement('img');
        img.className = 'msg-image';
        img.src = imageUrl;
        img.alt = t('chat.uploadedImage');
        bubble.appendChild(img);
      }
      bubble.appendChild(document.createTextNode(text));
      body.appendChild(bubble);

      // AI 回覆加一顆「朗讀」按鈕（語音輸出）
      if (role === 'ai') {
        const listen = document.createElement('button');
        listen.type = 'button';
        listen.textContent = '🔊';
        listen.title = t('chat.listen');
        listen.style.cssText = 'margin-top:6px;background:none;border:1px solid var(--c-border,#e0e0e0);border-radius:999px;padding:3px 12px;font-size:.78rem;cursor:pointer;color:var(--c-text-muted,#666);';
        listen.addEventListener('click', () => speakReply(text, listen));
        body.appendChild(listen);
      }

      if (role === 'ai' && SOURCE_LABEL[used]) {
        const src = document.createElement('div');
        src.className = 'msg-source ' + SOURCE_LABEL[used][1];
        src.textContent = SOURCE_LABEL[used][0];
        body.appendChild(src);
      }
      if (role === 'ai' && citations && citations.length) {
        const row = document.createElement('div');
        row.className = 'msg-citations';
        const caption = document.createElement('span');
        caption.className = 'msg-citations-label';
        caption.textContent = t('chat.docCitations');
        row.appendChild(caption);
        const seen = new Set();
        citations.forEach((c) => {
          let label = '';
          if (c) {
            if (c.sheet && (c.range || (c.cells && c.cells.length))) {
              label = '「' + c.sheet + '」' + (c.range || (c.cells || []).join(', '));
            } else {
              label = c.text || c.range || (c.cells && c.cells.join(', ')) || '';
            }
          }
          if (!label || seen.has(label)) return;
          seen.add(label);
          const chip = document.createElement('span');
          chip.className = 'msg-citation';
          chip.textContent = label;
          row.appendChild(chip);
        });
        if (row.children.length > 1) body.appendChild(row);
      }
      if (role === 'ai' && messageId) {
        const exportBtn = document.createElement('button');
        exportBtn.type = 'button';
        exportBtn.className = 'msg-export';
        exportBtn.textContent = t('export.word');
        exportBtn.title = t('export.wordHint');
        exportBtn.addEventListener('click', () => {
          const cid = (window.JunqiaoDoc && window.JunqiaoDoc.conversationId)
            ? window.JunqiaoDoc.conversationId() : '';
          const url = '/api/export/message/' + encodeURIComponent(messageId) +
            (cid ? '?conversation_id=' + encodeURIComponent(cid) : '');
          window.location.href = url;
        });
        body.appendChild(exportBtn);
      }

      wrap.appendChild(body);
      chatLog.appendChild(wrap);
      chatLog.scrollTop = chatLog.scrollHeight;
      return wrap;
    }

    function showTyping(onCancel) {
      const wrap = document.createElement('div');
      wrap.className = 'msg msg-ai';
      const avatar = document.createElement('span');
      avatar.className = 'msg-avatar';
      avatar.textContent = '✦';
      wrap.appendChild(avatar);
      const body = document.createElement('div');
      body.className = 'msg-body';
      const bubble = document.createElement('div');
      bubble.className = 'bubble typing';
      bubble.setAttribute('role', 'status');
      bubble.setAttribute('aria-live', 'polite');
      const spinner = document.createElement('span');
      spinner.className = 'spinner spinner-sm';
      spinner.setAttribute('aria-hidden', 'true');
      const tiles = document.createElement('span');
      tiles.className = 'typing-tiles';
      tiles.setAttribute('aria-hidden', 'true');
      for (let i = 0; i < 3; i += 1) tiles.appendChild(document.createElement('i'));
      const label = document.createElement('span');
      label.className = 'typing-label';
      label.textContent = t('chat.thinking');
      bubble.append(spinner, tiles, label);
      if (onCancel) {
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'typing-cancel';
        cancel.textContent = t('chat.cancel');
        cancel.addEventListener('click', onCancel);
        bubble.appendChild(cancel);
      }
      body.appendChild(bubble);
      wrap.appendChild(body);
      chatLog.appendChild(wrap);
      chatLog.scrollTop = chatLog.scrollHeight;
      return wrap;
    }

    async function send(text, opts) {
      const value = (text || chatInput.value).trim();
      if (!value) return;
      opts = opts || {};
      // 拍照搜題按下「繼續追問」時，下一次文字訊息只附帶一次原圖
      const imageForMessage = pendingImage;
      pendingImage = null;
      // 拍照搜題按下講解時會明傳 context；一般輸入則沿用最近一次確認的題目
      if (Object.prototype.hasOwnProperty.call(opts, 'questionContext')) {
        lastQuestionContext = opts.questionContext || null;
      }
      appendMsg('user', value, null, imageForMessage);
      chatInput.value = '';
      history.push({ role: 'user', content: value });

      const payload = {
        message: value, history: history, role: ROLE,
        loc: getLoc(), lang: uiLang(), image: imageForMessage || null,
      };
      if (window.JunqiaoSearchMode && typeof window.JunqiaoSearchMode.get === 'function') {
        payload.search_mode = window.JunqiaoSearchMode.get();
      }
      // 文件閱讀：帶上目前對話的文件與（一次性的）選取段落。
      if (window.JunqiaoDoc && window.JunqiaoDoc.takeChatPayload) {
        Object.assign(payload, window.JunqiaoDoc.takeChatPayload());
      }
      if (lastQuestionContext) payload.question_context = lastQuestionContext;
      if (opts.explainMode) payload.explain_mode = opts.explainMode;

      const controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;
      const typing = showTyping(controller ? () => controller.abort() : null);
      let res;
      try {
        res = await post('/api/chat', payload, controller ? { signal: controller.signal } : null);
      } finally {
        typing.remove();
      }
      if (res && res.cancelled) { toast(t('chat.cancelled')); return; }
      if (res && res.ok) {
        history.push({ role: 'assistant', content: res.data.reply });
        const sourceKey = SOURCE_LABEL[res.data.notice] ? res.data.notice : res.data.used;
        appendMsg('ai', res.data.reply, sourceKey, null, res.data.doc_citations, res.data.message_id);
        window.dispatchEvent(new Event('junqiao:ai-answer'));
      } else {
        appendMsg('ai', t('chat.cantReach') + ' ' + ((res && res.error) || t('common.unknownError')));
      }
    }

    function sendImage(dataUrl) {
      // 記住這張圖，後續文字追問也能參考同一張圖
      lastImage = dataUrl;
      history.push({ role: 'user', content: '[Uploaded an image]' });

      // 在對話中顯示圖片
      const wrap = document.createElement('div');
      wrap.className = 'msg msg-user';
      const bubble = document.createElement('div');
      bubble.className = 'bubble';
      const img = document.createElement('img');
      img.className = 'msg-image';
      img.src = dataUrl;
      img.alt = t('chat.uploadedImage');
      bubble.appendChild(img);
      wrap.appendChild(bubble);
      chatLog.appendChild(wrap);
      chatLog.scrollTop = chatLog.scrollHeight;

      const controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;
      const typing = showTyping(controller ? () => controller.abort() : null);
      post('/api/chat', { message: 'Please analyze this image', image: dataUrl, history: history, role: ROLE, loc: getLoc(), lang: uiLang() }, controller ? { signal: controller.signal } : null)
        .then((res) => {
          typing.remove();
          if (res && res.cancelled) { toast(t('chat.cancelled')); return; }
          if (res && res.ok) {
            history.push({ role: 'assistant', content: res.data.reply });
            appendMsg('ai', res.data.reply, 'image', null, null, res.data.message_id);
            window.dispatchEvent(new Event('junqiao:ai-answer'));
          } else {
            appendMsg('ai', t('chat.imageFailed') + ' ' + ((res && res.error) || t('common.unknownError')));
          }
        });
    }

    chatForm.addEventListener('submit', (e) => { e.preventDefault(); send(); });

    // 手機鍵盤彈出後把輸入框帶回可視範圍，避免被聊天紀錄或頁尾遮住。
    chatInput.addEventListener('focus', () => {
      if (!window.matchMedia || !window.matchMedia('(max-width: 720px)').matches) return;
      setTimeout(() => {
        try { chatInput.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) {}
      }, 280);
    });

    /* 教師端 AI 助教：快速提問 */
    const chipsBox = $('#assistant-chips');
    if (chipsBox) {
      $$('.chip', chipsBox).forEach((chip) => {
        chip.addEventListener('click', () => send(chip.dataset.promptKey ? t(chip.dataset.promptKey) : chip.dataset.prompt));
      });
    }

    /* 學生端：語音提問 */
    const voiceBtn = $('#voice-btn');
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const VOICE_LANG = {
      '粵語（廣東話）': 'zh-HK', '粵語': 'zh-HK', '廣東話': 'zh-HK',
      '普通話': 'zh-CN', '简体中文': 'zh-CN', '繁體中文': 'zh-TW',
      '英文': 'en-US', '法語': 'fr-FR', '西班牙文': 'es-ES', '斯瓦希里語': 'sw-KE', '印地語': 'hi-IN',
    };
    const VOICE_LANG_CODE = {
      'en': 'en-US', 'zh': 'zh-CN', 'zh-TW': 'zh-TW', 'es': 'es-ES', 'fr': 'fr-FR',
      'ar': 'ar-SA', 'ru': 'ru-RU', 'de': 'de-DE', 'ja': 'ja-JP', 'pt': 'pt-BR',
      'ko': 'ko-KR', 'it': 'it-IT', 'hi': 'hi-IN', 'id': 'id-ID', 'vi': 'vi-VN',
      'th': 'th-TH', 'tr': 'tr-TR', 'pl': 'pl-PL', 'nl': 'nl-NL', 'sv': 'sv-SE',
      'da': 'da-DK', 'no': 'nb-NO', 'fi': 'fi-FI', 'cs': 'cs-CZ', 'el': 'el-GR',
      'ro': 'ro-RO', 'hu': 'hu-HU', 'he': 'he-IL', 'bn': 'bn-BD', 'ur': 'ur-PK',
      'ms': 'ms-MY', 'tl': 'tl-PH',
    };
    function voiceLang() {
      const code = uiLang();
      if (VOICE_LANG_CODE[code]) return VOICE_LANG_CODE[code];
      const lang = (getLoc().language || '').trim();
      if (VOICE_LANG[lang]) return VOICE_LANG[lang];
      if (/粵|廣東|广东|粤/.test(lang)) return 'zh-HK';
      if (/普通話|普通话|简体/.test(lang)) return 'zh-CN';
      if (/英文|english/i.test(lang)) return 'en-US';
      if (/法語|法文|french/i.test(lang)) return 'fr-FR';
      if (/西班牙/.test(lang)) return 'es-ES';
      return 'zh-CN';   // 預設普通話（中國內地）
    }
    let recognition = null;
    let finalTranscript = '';   // 累積已確定的辨識文字
    let listening = false;      // 是否正在聽
    let userStopped = false;    // 是否使用者主動停止
    let autoRestarts = 0;       // 瀏覽器自動停止後的重啟次數（防無限迴圈）
    function setVoiceRecording(on) {
      if (!voiceBtn) return;
      voiceBtn.classList.toggle('recording', !!on);
      voiceBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    if (voiceBtn && SpeechRecognition) {
      recognition = new SpeechRecognition();
      recognition.lang = voiceLang();
      recognition.onstart = () => { if (listening) setVoiceRecording(true); };
      recognition.continuous = true;      // 連續辨識：中間停頓不會中斷
      recognition.interimResults = true;  // 邊講邊顯示
      recognition.onresult = (ev) => {
        let interim = '';
        for (let i = 0; i < ev.results.length; i++) {
          const r = ev.results[i][0];
          if (ev.results[i].isFinal) finalTranscript += r.transcript;
          else interim += r.transcript;
        }
        chatInput.value = finalTranscript + interim;   // 即時回饋（可隨時編輯/刪除）
      };
      recognition.onerror = (ev) => {
        if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
          listening = false; userStopped = true;
          setVoiceRecording(false);
          toast(t('voice.denied'));
        } else if (ev.error === 'no-speech') {
          if (listening && !userStopped) {
            // 短暫靜音但仍在聽 → 等一下再重試，不中斷
            setTimeout(() => { try { recognition.start(); } catch (e) {} }, 300);
          } else {
            listening = false; setVoiceRecording(false);
            toast(t('voice.noSpeech'));
          }
        } else if (ev.error !== 'aborted') {
          listening = false; setVoiceRecording(false);
          toast(t('voice.failed') + ' ' + ev.error);
        }
      };
      recognition.onend = () => {
        if (userStopped) {
          // 使用者主動停止：不自動送出，只把結果留在輸入框讓使用者確認
          listening = false; userStopped = false;
          setVoiceRecording(false);
          if (finalTranscript.trim()) chatInput.value = finalTranscript.trim();
          finalTranscript = '';
          return;
        }
        // 瀏覽器自動停止（靜音逾時）→ 自動重啟繼續聽，最多 3 次
        if (listening && autoRestarts < 3) {
          autoRestarts++;
          try { recognition.start(); } catch (e) { listening = false; setVoiceRecording(false); }
        } else {
          listening = false; setVoiceRecording(false);
          if (finalTranscript.trim()) chatInput.value = finalTranscript.trim();
        }
      };
    }
    if (voiceBtn) {
      voiceBtn.addEventListener('click', () => {
        if (!recognition) { toast(t('voice.noSupport')); return; }
        if (listening) {
          userStopped = true;
          recognition.stop();   // 再按一次 = 停止，結果留在輸入框（不送出）
          return;
        }
        finalTranscript = '';
        userStopped = false;
        autoRestarts = 0;
        listening = true;
        recognition.lang = voiceLang();
        try {
          recognition.start();   // onstart 取得權限並開始收音後才顯示聲波
        } catch (e) {
          listening = false;
          setVoiceRecording(false);
          toast(t('voice.failed') + ' ' + e.message);
        }
      });
    }

    /* 學生端：圖片按鈕 → 拍照／從相簿選取（桌面顯示「選擇圖片」） */
    const imageBtn = $('#image-btn');
    const imgMenu = $('#img-menu');
    const imgMenuCamera = $('#img-menu-camera');
    const imgMenuGallery = $('#img-menu-gallery');
    const galleryLabel = $('#img-menu-gallery-label');
    const cameraInput = $('#camera-input');
    const galleryInput = $('#gallery-input');

    // 觸控 + 粗略指標才顯示「拍照」；桌機／無相機裝置只給「選擇圖片」
    let canCamera = false;
    try {
      canCamera = navigator.maxTouchPoints > 0 &&
        window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
    } catch (e) {}

    function applyImageMenuMode() {
      if (imgMenuCamera) imgMenuCamera.classList.toggle('hidden', !canCamera);
      if (galleryLabel) {
        const key = canCamera ? 'upload.gallery' : 'upload.chooseImage';
        galleryLabel.setAttribute('data-i18n', key);
        galleryLabel.textContent = t(key);
      }
    }

    function closeImgMenu() {
      if (!imgMenu) return;
      imgMenu.classList.add('hidden');
      if (imageBtn) imageBtn.setAttribute('aria-expanded', 'false');
    }
    function openImgMenu() {
      if (!imgMenu) return;
      imgMenu.classList.remove('hidden');
      if (imageBtn) imageBtn.setAttribute('aria-expanded', 'true');
    }

    if (imageBtn && imgMenu) {
      applyImageMenuMode();
      imageBtn.setAttribute('aria-haspopup', 'menu');
      imageBtn.setAttribute('aria-expanded', 'false');
      imageBtn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        if (imgMenu.classList.contains('hidden')) openImgMenu();
        else closeImgMenu();
      });
      if (imgMenuCamera && cameraInput) {
        imgMenuCamera.addEventListener('click', () => {
          closeImgMenu();
          cameraInput.value = '';
          cameraInput.click();     // capture="environment"：手機優先後置鏡頭
        });
      }
      if (imgMenuGallery && galleryInput) {
        imgMenuGallery.addEventListener('click', () => {
          closeImgMenu();
          galleryInput.value = '';
          galleryInput.click();
        });
      }
      document.addEventListener('click', (ev) => {
        if (!imgMenu.contains(ev.target) && ev.target !== imageBtn) closeImgMenu();
      });
      document.addEventListener('keydown', (ev) => {
        if (ev.key === 'Escape') closeImgMenu();
      });
    }

    // 讓 snap.js 能沿用同一個聊天紀錄、送出流程與題目上下文
    window.JunqiaoChat = {
      appendMsg: appendMsg,
      showTyping: showTyping,
      send: send,
      toast: toast,
      chatLog: chatLog,
      setQuestionContext: (ctx) => { lastQuestionContext = ctx || null; },
      getQuestionContext: () => lastQuestionContext,
      setPendingImage: (url) => { pendingImage = url || null; },
      getPendingImage: () => pendingImage,
    };
  }

  /* ============================================================
     學生端：教材學習（開源教材 ChinaTextbookStudyFree）
     年級 → 課本 → 課文聽讀 / 課外故事 / 知識點 / 單元小測
     ============================================================ */
  const tbGrades = $('#tb-grades');
  if (tbGrades) {
    const TYPE_NAME = { choice: 'tb.type.choice', true_false: 'tb.type.trueFalse', fill_blank: 'tb.type.fillBlank', fill_blank_text: 'tb.type.fillBlank', calculation: 'tb.type.calculation', matching: 'tb.type.matching', word_order: 'tb.type.wordOrder' };
    const KIND_NAME = { song: 'tb.kind.song', poem: 'tb.kind.poem', ancient_poem: 'tb.kind.ancientPoem', prose: 'tb.kind.prose', story: 'tb.kind.story', text: 'tb.kind.text', dialogue: 'tb.kind.dialogue', chant: 'tb.kind.chant', rhyme: 'tb.kind.rhyme' };
    const SUBJECT_META = {
      chinese: { emoji: '📕', color: '#e5484d' },
      english: { emoji: '📘', color: '#1a73e8' },
      math: { emoji: '📗', color: '#0f9d6a' },
      science: { emoji: '📙', color: '#ec7a12' },
      physics: { emoji: '🔭', color: '#7c4dff' },
      chemistry: { emoji: '⚗️', color: '#00bcd4' },
      biology: { emoji: '🧬', color: '#43a047' },
      history: { emoji: '🏛️', color: '#8d6e63' },
      geography: { emoji: '🌍', color: '#00897b' },
      politics: { emoji: '⚖️', color: '#d32f2f' },
    };
    const GRADE_EMOJI = { 1: '🐣', 2: '🐰', 3: '🦊', 4: '🐯', 5: '🦁', 6: '🦅', 7: '🏫', 8: '🏫', 9: '🏫' };
    const BAND_SUBJECT_META = {
      '语文': { emoji: '📕', color: '#e5484d' },
      '数学': { emoji: '📗', color: '#0f9d6a' },
      '英语': { emoji: '📘', color: '#1a73e8' },
      '物理': { emoji: '🔭', color: '#7c4dff' },
      '化学': { emoji: '⚗️', color: '#00bcd4' },
      '生物': { emoji: '🧬', color: '#43a047' },
      '地理': { emoji: '🌍', color: '#00897b' },
      '历史': { emoji: '🏛️', color: '#8d6e63' },
      '思政': { emoji: '⚖️', color: '#d32f2f' },
      '体育': { emoji: '🏃', color: '#ff7043' },
      '美术': { emoji: '🎨', color: '#ec407a' },
      '音乐': { emoji: '🎵', color: '#5c6bc0' },
      '科学': { emoji: '🔬', color: '#0f9d6a' },
      '艺术': { emoji: '🖼️', color: '#ec407a' },
      '通用': { emoji: '🛠️', color: '#78909c' },
    };
    // 後端知識點科目名稱多為繁體；同時接受繁簡兩種寫法，避免圖示全部掉回 fallback。
    const BAND_SUBJECT_ALIASES = {
      '語文': '语文', '數學': '数学', '英語': '英语', '物理': '物理',
      '化學': '化学', '生物': '生物', '地理': '地理', '歷史': '历史',
      '思政': '思政', '體育': '体育', '美術': '美术', '音樂': '音乐',
      '科學': '科学', '藝術': '艺术', '通用': '通用',
    };
    const bandSubjectMeta = (name) => BAND_SUBJECT_META[name] ||
      BAND_SUBJECT_META[BAND_SUBJECT_ALIASES[name]] ||
      { emoji: '📚', color: '#1a73e8' };
    const cleanTex = (s) => texToText(s);
    const speechOK = 'speechSynthesis' in window;

    let books = [];
    let book = null;
    let outline = null;

    /* ---------- 朗讀：優先播預錄語音，沒有才用瀏覽器 TTS ---------- */
    let currentAudio = null;
    let playingEl = null;

    function langOf(subject) {
      return subject === 'english' ? 'en-US' : 'zh-CN';
    }

    function markPlaying(el) {
      if (playingEl && playingEl !== el) playingEl.classList.remove('playing');
      playingEl = el || null;
      if (el) el.classList.add('playing');
    }

    function speakAsync(text, el, lang) {
      return new Promise((resolve) => {
        if (!speechOK || !text) { resolve(); return; }
        const u = new SpeechSynthesisUtterance(text);
        u.lang = lang || 'zh-CN';
        u.rate = 0.9;
        markPlaying(el);
        u.onend = u.onerror = resolve;
        window.speechSynthesis.speak(u);
      });
    }

    // 播一句：有預錄音檔就用音檔，讀不到才退回 TTS
    function playOne(url, el, fallbackText, lang) {
      return new Promise((resolve) => {
        const done = () => { if (el) el.classList.remove('playing'); resolve(); };
        if (!url) { speakAsync(fallbackText, el, lang).then(done); return; }
        const a = new Audio(url);
        currentAudio = a;
        markPlaying(el);
        a.onended = () => { currentAudio = null; done(); };
        a.onerror = () => { currentAudio = null; speakAsync(fallbackText, el, lang).then(done); };
        a.play().catch(() => { currentAudio = null; speakAsync(fallbackText, el, lang).then(done); });
      });
    }

    async function playSequence(items) {
      stopSpeak();
      for (const it of items) {
        await playOne(it.url, it.el, it.text, it.lang);
      }
      if (playingEl) { playingEl.classList.remove('playing'); playingEl = null; }
    }

    function speak(text, el, lang) {
      playOne('', el, text, lang);
    }

    function stopSpeak() {
      if (currentAudio) { currentAudio.pause(); currentAudio = null; }
      if (speechOK) window.speechSynthesis.cancel();
      if (playingEl) { playingEl.classList.remove('playing'); playingEl = null; }
    }

    /* ---------- 圖片放大 ---------- */
    function openLightbox(src, alt) {
      const box = document.createElement('div');
      box.className = 'lightbox';
      const img = document.createElement('img');
      img.src = src;
      img.alt = alt || '';
      box.appendChild(img);
      box.addEventListener('click', () => box.remove());
      document.addEventListener('keydown', function esc(e) {
        if (e.key === 'Escape') { box.remove(); document.removeEventListener('keydown', esc); }
      });
      document.body.appendChild(box);
    }

    /* ---------- 步驟一：年級 ---------- */
    async function loadBooks() {
      const res = await getJSON('/api/textbook/books');
      books = (res && res.ok && Array.isArray(res.data)) ? res.data : [];
      tbGrades.innerHTML = '';
      if (!books.length) {
        tbGrades.innerHTML = '<span class="muted">' + t('tb.textbookNotFound') + '</span>';
      }
      const grades = Array.from(new Set(books.map((b) => b.grade).filter(Boolean))).sort((a, b) => a - b);
      grades.forEach((g) => {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'grade-card';
        card.dataset.grade = g;

        const emoji = document.createElement('span');
        emoji.className = 'gc-emoji';
        emoji.textContent = GRADE_EMOJI[g] || '📚';
        const name = document.createElement('span');
        name.className = 'gc-name';
        name.textContent = t('tb.gradeFmt', { g: g });
        const sub = document.createElement('span');
        sub.className = 'gc-sub';
        sub.textContent = g <= 6 ? t('tb.primarySchool') : (g <= 9 ? t('tb.juniorHigh') : t('tb.seniorHigh'));

        card.append(emoji, name, sub);
        card.addEventListener('click', () => selectGrade(g));
        tbGrades.appendChild(card);
      });

      // 中學／高中／大學（知識點瀏覽）。dataset 用後端實際 band 值，
      // 顯示文字才用目前語言；不要拿翻譯字串當 API key。
      const BAND_CARD_META = {
        '初中': { labelKey: 'tb.juniorHigh', emoji: '🏫', subKey: 'tb.grades7to9' },
        '高中': { labelKey: 'tb.seniorHigh', emoji: '🎓', subKey: 'tb.grades10to12' },
        '大学': { labelKey: 'tb.university', emoji: '🎓', subKey: 'tb.gradesUniversity' },
        '大學': { labelKey: 'tb.university', emoji: '🎓', subKey: 'tb.gradesUniversity' },
      };
      let bands = [];
      const bandRes = await getJSON('/api/knowledge/bands');
      if (bandRes && bandRes.ok && Array.isArray(bandRes.data)) {
        bands = bandRes.data.map((b) => b && b.band).filter((b) => b && b !== '小学');
      }
      // API 失敗時仍保留兩個主要學段卡，避免整個入口消失。
      if (!bands.length) bands = ['初中', '高中'];
      bands.forEach((band) => {
        const meta = BAND_CARD_META[band] || { emoji: '📚', subKey: '' };
        const label = meta.labelKey ? t(meta.labelKey) : band;
        const sub = meta.subKey ? t(meta.subKey) : '';
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'grade-card';
        card.dataset.band = band;
        const e = document.createElement('span');
        e.className = 'gc-emoji';
        e.textContent = meta.emoji || '📚';
        const name = document.createElement('span');
        name.className = 'gc-name';
        name.textContent = label;
        const s = document.createElement('span');
        s.className = 'gc-sub';
        s.textContent = sub;
        card.append(e, name, s);
        card.addEventListener('click', () => selectBand(band));
        tbGrades.appendChild(card);
      });
    }

    function selectGrade(g) {
      $$('#tb-grades .grade-card').forEach((c) => c.classList.toggle('active', Number(c.dataset.grade) === g));
      book = null;
      outline = null;
      $('#tb-step-detail').classList.add('hidden');
      $('#tb-step-band').classList.add('hidden');
      stopSpeak();
      renderBooks(g);
      $('#tb-step-book').classList.remove('hidden');
    }

    /* ---------- 步驟二：課本 ---------- */
    function renderBooks(g) {
      const box = $('#tb-books');
      box.innerHTML = '';
      books.filter((b) => b.grade === g).forEach((b) => {
        const meta = SUBJECT_META[b.subject] || { emoji: '📚', color: '#1a73e8' };
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'book-card';
        card.style.setProperty('--bc', meta.color);
        card.dataset.bookId = b.book_id;

        const emoji = document.createElement('span');
        emoji.className = 'bc-emoji';
        emoji.textContent = meta.emoji;

        const body = document.createElement('span');
        body.className = 'bc-body';
        const nm = document.createElement('span');
        nm.className = 'bc-name';
        nm.textContent = b.subject_name + ' ' + b.volume_name;
        const mt = document.createElement('span');
        mt.className = 'bc-meta';
        mt.textContent = b.has_passages ? t('tb.passagesFmt', { n: b.passage_count }) : t('tb.kpAndQuiz');
        body.append(nm, mt);

        const tag = document.createElement('span');
        tag.className = 'bc-tag';
        tag.textContent = b.grade_name;

        card.append(emoji, body, tag);
        card.addEventListener('click', () => selectBook(b, meta));
        box.appendChild(card);
      });
    }

    function selectBook(b, meta) {
      book = b;
      $$('#tb-books .book-card').forEach((c) => c.classList.toggle('active', c.dataset.bookId === b.book_id));
      $('#tb-step-detail').classList.remove('hidden');
      $('#tb-detail-title').textContent = meta.emoji + ' ' + b.subject_name + ' ' + b.grade_name + b.volume_name;
      loadPassages();
      loadStories();
      loadOutline();
      $('#tb-step-detail').scrollIntoView({ block: 'nearest' });
    }

    /* ---------- 初中／高中：科目 → 知識點 ---------- */
    function selectBand(band) {
      $$('#tb-grades .grade-card').forEach((c) => c.classList.toggle('active', c.dataset.band === band));
      book = null;
      outline = null;
      $('#tb-step-book').classList.add('hidden');
      $('#tb-step-detail').classList.add('hidden');
      $('#tb-block-band-points').classList.add('hidden');
      stopSpeak();
      renderBandSubjects(band);
      $('#tb-step-band').classList.remove('hidden');
    }

    async function renderBandSubjects(band) {
      const box = $('#tb-band-subjects');
      box.innerHTML = '<span class="muted">' + t('common.loading') + '</span>';
      const res = await getJSON('/api/knowledge/bands');
      if (!res || !res.ok) { box.innerHTML = '<span class="muted">' + t('tb.kpNotFound') + '</span>'; return; }
      const info = (res.data || []).find((b) => b.band === band);
      const subjects = info ? info.subjects : [];
      box.innerHTML = '';
      if (!subjects.length) {
        box.innerHTML = '<div class="empty">' + t('tb.bandNotFound') + '</div>';
        return;
      }
      subjects.forEach((s) => {
        const meta = bandSubjectMeta(s.subject);
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'book-card';
        card.style.setProperty('--bc', meta.color);
        card.dataset.subject = s.subject;
        const emoji = document.createElement('span');
        emoji.className = 'bc-emoji';
        emoji.textContent = meta.emoji;
        const body = document.createElement('span');
        body.className = 'bc-body';
        const nm = document.createElement('span');
        nm.className = 'bc-name';
        nm.textContent = s.subject;
        const mt = document.createElement('span');
        mt.className = 'bc-meta';
        mt.textContent = t('tb.kpCountFmt', { n: s.count });
        body.append(nm, mt);
        card.append(emoji, body);
        card.addEventListener('click', () => selectBandSubject(band, s.subject));
        box.appendChild(card);
      });
    }

    async function selectBandSubject(band, subject) {
      $$('#tb-band-subjects .book-card').forEach((c) => c.classList.toggle('active', c.dataset.subject === subject));
      const box = $('#tb-band-points');
      box.innerHTML = '<div class="empty">' + t('common.loading') + '</div>';
      $('#tb-block-band-points').classList.remove('hidden');
      const res = await getJSON('/api/knowledge/points?band=' + encodeURIComponent(band) + '&subject=' + encodeURIComponent(subject));
      if (!res || !res.ok) { box.innerHTML = '<div class="empty">' + t('tb.noKpSubject') + '</div>'; return; }
      renderBandPoints(box, res.data.points || []);
    }

    function renderBandPoints(box, points) {
      box.innerHTML = '';
      if (!points.length) { box.innerHTML = '<div class="empty">' + t('tb.noKpSubject') + '</div>'; return; }
      points.forEach((kp) => {
        const card = document.createElement('div');
        card.className = 'card kp-card';
        const h = document.createElement('h4');
        h.textContent = kp.name;
        card.appendChild(h);
        if (kp.summary) {
          const p = document.createElement('p');
          p.textContent = kp.summary;
          card.appendChild(p);
        }
        if (kp.misconceptions && kp.misconceptions.length) {
          const m = document.createElement('div');
          m.className = 'kp-mis';
          const strong = document.createElement('strong');
          strong.textContent = t('tb.commonMisconceptions');
          m.appendChild(strong);
          kp.misconceptions.slice(0, 3).forEach((txt) => {
            const li = document.createElement('div');
            li.textContent = '· ' + txt;
            m.appendChild(li);
          });
          card.appendChild(m);
        }
        if (kp.objectives && kp.objectives.length) {
          const o = document.createElement('div');
          o.className = 'kp-obj';
          const strong = document.createElement('strong');
          strong.textContent = t('tb.learningObjectives');
          o.appendChild(strong);
          kp.objectives.slice(0, 3).forEach((txt) => {
            const li = document.createElement('div');
            li.textContent = '· ' + txt;
            o.appendChild(li);
          });
          card.appendChild(o);
        }
        box.appendChild(card);
      });
    }

    /* ---------- 課文聽讀 ---------- */
    async function loadPassages() {
      const block = $('#tb-block-read');
      const box = $('#tb-passages');
      const reader = $('#tb-reader');
      reader.classList.add('hidden');
      reader.innerHTML = '';
      box.innerHTML = '';

      if (!book.has_passages) {
        block.classList.add('hidden');
        return;
      }
      block.classList.remove('hidden');
      const res = await getJSON('/api/textbook/passages?book=' + encodeURIComponent(book.book_id));
      if (!res || !res.ok) { block.classList.add('hidden'); return; }
      const passages = res.data.passages || [];
      if (!passages.length) { block.classList.add('hidden'); return; }

      passages.forEach((p, i) => {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'passage-card';
        card.dataset.index = i;

        const kind = document.createElement('span');
        kind.className = 'pc-kind';
        kind.textContent = KIND_NAME[p.kind] ? t(KIND_NAME[p.kind]) : (p.kind || t('tb.kind.text'));
        const title = document.createElement('span');
        title.className = 'pc-title';
        title.textContent = (p.lessonNumber ? p.lessonNumber + '. ' : '') + p.title;

        card.append(kind, title);
        card.addEventListener('click', () => showPassage(p, i));
        box.appendChild(card);
      });
    }

    function showPassage(p, index) {
      $$('#tb-passages .passage-card').forEach((c) => c.classList.toggle('active', Number(c.dataset.index) === index));
      const reader = $('#tb-reader');
      reader.classList.remove('hidden');
      reader.innerHTML = '';
      stopSpeak();

      const tools = document.createElement('div');
      tools.className = 'reader-tools';

      const lang = langOf(book.subject);
      const audio = p.audio || [];
      const lines = (p.sentences || []).map((s, i) => ({ text: s, url: audio[i] || '', el: null, lang: lang }));
      const recorded = lines.filter((l) => l.url).length;

      const playAll = document.createElement('button');
      playAll.type = 'button';
      playAll.className = 'btn btn-primary btn-sm';
      playAll.textContent = t('tb.readAll');
      playAll.disabled = !speechOK && !recorded;
      playAll.addEventListener('click', () => playSequence(lines));
      tools.appendChild(playAll);

      const stop = document.createElement('button');
      stop.type = 'button';
      stop.className = 'btn btn-ghost btn-sm';
      stop.textContent = t('tb.stop');
      stop.addEventListener('click', stopSpeak);
      tools.appendChild(stop);

      const note = document.createElement('span');
      note.className = 'muted';
      note.textContent = recorded
        ? t('tb.recordedAudioFmt', { n: recorded, total: lines.length })
        : (speechOK ? t('tb.browserSpeech') : t('chat.noSpeech'));
      tools.appendChild(note);
      reader.appendChild(tools);

      const layout = document.createElement('div');
      layout.className = 'reader-layout';

      // 左：課本原頁
      if (p.page_url) {
        const wrap = document.createElement('div');
        wrap.className = 'reader-page';
        wrap.title = t('tb.clickEnlarge');
        const img = document.createElement('img');
        img.src = p.page_url;
        img.alt = p.title || t('tb.kind.text');
        img.loading = 'lazy';
        const cap = document.createElement('div');
        cap.className = 'reader-page-cap';
        cap.textContent = t('tb.pageCaptionFmt', { n: p.page_hint });
        wrap.append(img, cap);
        wrap.addEventListener('click', () => openLightbox(p.page_url, p.title));
        layout.appendChild(wrap);
      }

      // 右：逐句
      const right = document.createElement('div');
      const head = document.createElement('h4');
      head.className = 'tb-block-title';
      head.textContent = p.title + (p.author ? '（' + p.author + '）' : '');
      right.appendChild(head);

      const linesBox = document.createElement('div');
      linesBox.className = 'reader-lines';
      (p.sentences || []).forEach((s, i) => {
        const row = document.createElement('div');
        row.className = 'reader-line';
        const text = document.createElement('span');
        text.className = 'rl-text';
        text.textContent = s;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'rl-play';
        btn.textContent = lines[i] && lines[i].url ? '🎧' : '🔊';
        btn.setAttribute('aria-label', t('tb.readSentence'));
        btn.disabled = !speechOK && !(lines[i] && lines[i].url);
        row.append(text, btn);
        btn.addEventListener('click', () => {
          const it = lines[i] || { text: s, url: '', lang: lang };
          playOne(it.url, row, it.text, it.lang);
        });
        linesBox.appendChild(row);
      });
      right.appendChild(linesBox);
      layout.appendChild(right);

      reader.appendChild(layout);

      // 把每一句的節點接回 lines（供「全部朗讀」逐句高亮）
      const rows = linesBox.querySelectorAll('.reader-line');
      rows.forEach((r, i) => { if (lines[i]) lines[i].el = r; });
    }

    /* ---------- 課外故事 ---------- */
    async function loadStories() {
      const block = $('#tb-block-story');
      const box = $('#tb-stories');
      box.innerHTML = '';
      const res = await getJSON('/api/textbook/stories?book=' + encodeURIComponent(book.book_id));
      const stories = (res && res.ok && res.data.stories) || [];
      if (!stories.length) { block.classList.add('hidden'); return; }
      block.classList.remove('hidden');

      stories.forEach((s) => {
        const card = document.createElement('div');
        card.className = 'card story-card';

        if (s.image_url) {
          const img = document.createElement('img');
          img.src = s.image_url;
          img.alt = s.title || t('tb.kind.story');
          img.loading = 'lazy';
          img.addEventListener('click', () => openLightbox(s.image_url, s.title));
          card.appendChild(img);
        }

        const h = document.createElement('h3');
        h.textContent = '🌟 ' + (s.title || t('tb.kind.story'));
        card.appendChild(h);

        if (s.vocabulary_used && s.vocabulary_used.length) {
          const vocab = document.createElement('div');
          vocab.className = 'story-vocab';
          s.vocabulary_used.forEach((v) => {
            const b = document.createElement('span');
            b.className = 'badge';
            b.textContent = v;
            vocab.appendChild(b);
          });
          card.appendChild(vocab);
        }

        const lang = langOf(book.subject);
        const audio = s.audio || [];
        const body = document.createElement('div');
        body.className = 'story-sentences';
        const items = (s.sentences || []).map((line, i) => {
          const p = document.createElement('p');
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'rl-play';
          btn.textContent = audio[i] ? '🎧' : '🔊';
          btn.setAttribute('aria-label', t('tb.readSentence'));
          const it = { text: line, url: audio[i] || '', el: p, lang: lang };
          btn.addEventListener('click', () => playOne(it.url, p, it.text, it.lang));
          p.textContent = line;
          p.appendChild(btn);
          body.appendChild(p);
          return it;
        });
        card.appendChild(body);

        const play = document.createElement('button');
        play.type = 'button';
        play.className = 'btn btn-ghost btn-sm';
        play.textContent = t('tb.readStory');
        play.disabled = !speechOK && !items.some((it) => it.url);
        play.addEventListener('click', () => playSequence(items));
        card.appendChild(play);

        (s.questions || []).forEach((q) => card.appendChild(renderStoryQuestion(q)));
        box.appendChild(card);
      });
    }

    function renderStoryQuestion(q) {
      const wrap = document.createElement('div');
      wrap.className = 'card quiz-card';

      const qt = document.createElement('div');
      qt.className = 'problem-question';
      qt.textContent = cleanTex(q.question);
      wrap.appendChild(qt);

      if (q.options && q.options.length) {
        const opts = document.createElement('div');
        opts.className = 'quiz-options';
        q.options.forEach((o) => {
          const d = document.createElement('div');
          d.className = 'quiz-opt';
          d.textContent = cleanTex(o);
          opts.appendChild(d);
        });
        wrap.appendChild(opts);
      }

      const detail = document.createElement('div');
      detail.className = 'problem-detail hidden';
      const a = document.createElement('div');
      a.className = 'ans';
      a.innerHTML = '<strong>' + t('common.answer') + '</strong>';
      a.appendChild(document.createTextNode(cleanTex(q.answer || '')));
      detail.appendChild(a);
      if (q.explanation) {
        const e = document.createElement('div');
        e.innerHTML = '<strong>' + t('common.explanation') + '</strong>';
        e.appendChild(document.createTextNode(cleanTex(q.explanation)));
        detail.appendChild(e);
      }
      wrap.appendChild(detail);

      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'btn btn-ghost btn-sm';
      toggle.textContent = t('common.showAnswer');
      toggle.addEventListener('click', () => {
        const hidden = detail.classList.toggle('hidden');
        toggle.textContent = hidden ? t('common.showAnswer') : t('common.hideAnswer');
      });
      wrap.appendChild(toggle);

      return wrap;
    }

    /* ---------- 單元：知識點與小測 ---------- */
    async function loadOutline() {
      const res = await getJSON('/api/textbook/outline?subject=' + encodeURIComponent(book.subject) + '&textbook=' + encodeURIComponent(book.textbook));
      const box = $('#tb-units');
      const knowledge = $('#tb-knowledge');
      const quiz = $('#tb-quiz');
      box.innerHTML = '';
      knowledge.innerHTML = '';
      quiz.innerHTML = '';
      if (!res || !res.ok) {
        knowledge.innerHTML = '<div class="empty">' + t('tb.noKpTextbook') + '</div>';
        return;
      }
      outline = res.data;
      (outline.units || []).forEach((u) => {
        const chip = document.createElement('button');
        chip.className = 'chip';
        chip.type = 'button';
        chip.dataset.unit = u.unit_number;
        chip.textContent = t('tb.unitFmt', { n: u.unit_number }) + ' ' + u.title;
        chip.addEventListener('click', () => selectUnit(u.unit_number));
        box.appendChild(chip);
      });
      if (outline.units && outline.units.length) selectUnit(outline.units[0].unit_number);
    }

    function selectUnit(n) {
      $$('#tb-units .chip').forEach((c) => c.classList.toggle('active', Number(c.dataset.unit) === n));
      renderKnowledge(n);
      loadQuiz(n);
    }

    function renderKnowledge(unit) {
      const box = $('#tb-knowledge');
      box.innerHTML = '';
      const u = (outline.units || []).find((x) => x.unit_number === unit);
      if (!u) return;
      (u.knowledge_points || []).forEach((kp) => {
        const card = document.createElement('div');
        card.className = 'card kp-card';
        const h = document.createElement('h4');
        h.textContent = kp.name;
        card.appendChild(h);
        const p = document.createElement('p');
        p.textContent = kp.description || '';
        card.appendChild(p);
        const meta = document.createElement('div');
        meta.className = 'problem-meta';
        const d = document.createElement('span');
        d.className = 'badge';
        d.textContent = t('tb.difficulty') + ' ' + '★'.repeat(kp.difficulty || 1);
        meta.appendChild(d);
        (kp.question_types || []).forEach((t) => {
          const b = document.createElement('span');
          b.className = 'badge';
          b.textContent = t;
          meta.appendChild(b);
        });
        card.appendChild(meta);
        box.appendChild(card);
      });
    }

    async function loadQuiz(unit) {
      const box = $('#tb-quiz');
      box.innerHTML = '<div class="empty">' + t('tb.loadingQuiz') + '</div>';
      const res = await getJSON('/api/textbook/quiz?subject=' + encodeURIComponent(book.subject) + '&textbook=' + encodeURIComponent(book.textbook) + '&unit=' + unit);
      if (!res || !res.ok) { box.innerHTML = '<div class="empty">' + t('tb.noQuiz') + '</div>'; return; }
      renderQuiz(box, res.data);
    }

    function renderQuiz(box, quiz) {
      box.innerHTML = '';
      const unitTest = quiz.unit_test || {};
      if (unitTest.title) {
        const h = document.createElement('h3');
        h.className = 'tb-quiz-title';
        h.textContent = unitTest.title + ' (' + t('tb.scoreFmt', { n: (unitTest.total_score || 0) }) + ')';
        box.appendChild(h);
      }
      (unitTest.questions || []).forEach((q) => box.appendChild(renderQuestion(q)));
    }

    function renderQuestion(q) {
      const card = document.createElement('div');
      card.className = 'card quiz-card';

      const meta = document.createElement('div');
      meta.className = 'problem-meta';
      [(TYPE_NAME[q.type] ? t(TYPE_NAME[q.type]) : q.type), q.difficulty ? t('tb.difficulty') + ' ' + q.difficulty : '', q.score ? t('tb.scoreFmt', { n: q.score }) : ''].filter(Boolean).forEach((t) => {
        const b = document.createElement('span');
        b.className = 'badge';
        b.textContent = t;
        meta.appendChild(b);
      });
      card.appendChild(meta);

      const qt = document.createElement('div');
      qt.className = 'problem-question';
      qt.textContent = cleanTex(q.question);
      card.appendChild(qt);

      if (q.options && q.options.length) {
        const opts = document.createElement('div');
        opts.className = 'quiz-options';
        q.options.forEach((o) => {
          const d = document.createElement('div');
          d.className = 'quiz-opt';
          d.textContent = cleanTex(o);
          opts.appendChild(d);
        });
        card.appendChild(opts);
      }

      const detail = document.createElement('div');
      detail.className = 'problem-detail hidden';
      const a = document.createElement('div');
      a.className = 'ans';
      a.innerHTML = '<strong>' + t('common.answer') + '</strong>';
      a.appendChild(document.createTextNode(cleanTex(q.answer || '')));
      detail.appendChild(a);
      if (q.explanation) {
        const e = document.createElement('div');
        e.innerHTML = '<strong>' + t('common.explanation') + '</strong>';
        e.appendChild(document.createTextNode(cleanTex(q.explanation)));
        detail.appendChild(e);
      }
      card.appendChild(detail);

      const toggle = document.createElement('button');
      toggle.className = 'btn btn-ghost btn-sm';
      toggle.type = 'button';
      toggle.textContent = t('common.showAnswer');
      toggle.addEventListener('click', () => {
        const hidden = detail.classList.toggle('hidden');
        toggle.textContent = hidden ? t('common.showAnswer') : t('common.hideAnswer');
      });
      card.appendChild(toggle);

      return card;
    }

    const reset = $('#tb-reset');
    if (reset) {
      reset.addEventListener('click', () => {
        stopSpeak();
        book = null;
        outline = null;
        $('#tb-step-detail').classList.add('hidden');
        $('#tb-step-book').classList.add('hidden');
        $('#tb-step-band').classList.add('hidden');
        $$('#tb-grades .grade-card').forEach((c) => c.classList.remove('active'));
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }

    loadBooks();
  }

  /* ============================================================
     學生端：學習內容
     ============================================================ */
  const lcForm = $('#lc-form');
  if (lcForm) {
    let lcSubject = 'all';
    $$('#lc-subjects .chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        $$('#lc-subjects .chip').forEach((c) => c.classList.remove('active'));
        chip.classList.add('active');
        lcSubject = chip.dataset.subject;
        doSearch();
      });
    });
    async function doSearch() {
      const res = await post('/api/search', { query: $('#lc-input').value, subject: lcSubject });
      const hint = $('#lc-hint');
      if (hint) {
        hint.textContent = (!$('#lc-input').value && lcSubject !== 'all')
          ? t('lc.recommended', { subject: lcSubject })
          : t('lc.hint');
      }
      renderList($('#lc-results'), res && res.data);
    }
    lcForm.addEventListener('submit', (e) => { e.preventDefault(); doSearch(); });
    doSearch();
  }

  /* ============================================================
     學生端：練習
     ============================================================ */
  const practiceFilter = $('#practice-filter');
  if (practiceFilter) {
    const listBox = $('#practice-list');
    const panel = $('#practice-panel');
    let current = null;

    async function loadList() {
      const res = await post('/api/search', {
        query: '',
        subject: $('#practice-subject').value,
        difficulty: $('#practice-difficulty').value,
        type: $('#practice-type').value,
      });
      listBox.innerHTML = '';
      const list = res && res.data;
      if (!list || !list.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = t('practice.noMatch');
        listBox.appendChild(empty);
        return;
      }
      list.forEach((p) => {
        const card = baseProblem(p);
        const actions = document.createElement('div');
        actions.className = 'problem-actions';
        const btn = document.createElement('button');
        btn.className = 'btn btn-primary btn-sm';
        btn.type = 'button';
        btn.textContent = t('common.answer');
        btn.addEventListener('click', () => startPractice(p));
        actions.appendChild(btn);
        card.appendChild(actions);
        listBox.appendChild(card);
      });
    }

    function startPractice(p) {
      current = p;
      current.startedAt = Date.now();   // 記錄開始時間，用來算作答秒數
      $('#practice-question').textContent = texToText(p.question || '');
      $('#practice-answer').value = '';
      $('#practice-result').classList.add('hidden');
      panel.classList.remove('hidden');
      listBox.classList.add('hidden');
      $('#practice-answer').focus();
    }

    // 拍照搜題卡片按「前往練習」時，切到練習分頁並直接打開該題
    document.addEventListener('junqiao:practice', (ev) => {
      const p = ev.detail;
      if (!p || !p.question) return;
      const tab = document.querySelector('.tab[data-tab="practice"]');
      if (tab) tab.click();
      startPractice(p);
    });

    // 把批改結果的某一欄（標題 + 內文）加進結果框
    function appendSection(box, label, text) {
      if (!text) return;
      const sec = document.createElement('div');
      sec.className = 'ans';
      sec.innerHTML = '<strong>' + label + '</strong> ';
      sec.appendChild(document.createTextNode(text));
      box.appendChild(sec);
    }

    $('#practice-submit').addEventListener('click', async () => {
      const answer = $('#practice-answer').value.trim();
      if (!answer) { toast(t('practice.writeFirst')); return; }
      const btn = $('#practice-submit');
      setLoading(btn, true, t('practice.grading'));
      setBusy(true, t('practice.grading'));
      // 送出 question_id（而不是只送題目文字），後端才能把作答寫進資料庫
      const res = await post('/api/answer', {
        question_id: current.id,
        answer: answer,
        duration_sec: current.startedAt ? Math.round((Date.now() - current.startedAt) / 1000) : null,
        loc: getLoc(),
        lang: uiLang(),
      });
      setLoading(btn, false);
      setBusy(false);

      const box = $('#practice-result');
      box.innerHTML = '';
      box.classList.remove('hidden');
      if (!res || !res.ok) {
        const fb = document.createElement('div');
        fb.className = 'ans';
        fb.textContent = (res && res.error) || t('practice.gradingFailed');
        box.appendChild(fb);
        return;
      }
      const d = res.data || {};

      // 對／錯標示
      const verdict = document.createElement('div');
      verdict.className = 'ans';
      verdict.innerHTML = d.is_correct
        ? '<span style="color:#2e7d32">' + t('practice.correct') + '</span>'
        : '<span style="color:#c62828">' + t('practice.notQuite') + '</span>';
      box.appendChild(verdict);

      // 依序呈現 AI feedback、Correct answer、解析、Error analysis、類似題
      appendSection(box, t('practice.aiFeedback'), d.feedback);
      appendSection(box, t('practice.correctAnswer'), d.correct_answer);
      appendSection(box, t('common.explanation'), d.explanation);
      appendSection(box, t('practice.errorAnalysis'), d.error_analysis);

      const sim = d.similar_questions || [];
      if (sim.length) {
        const wrap = document.createElement('div');
        wrap.className = 'problem-detail';
        const h = document.createElement('div');
        h.innerHTML = '<strong>' + t('practice.similar') + '</strong>';
        wrap.appendChild(h);
        sim.forEach((s) => {
          const item = document.createElement('div');
          item.className = 'ans';
          item.textContent = t('practice.qLabel') + ' ' + (s.question || '');
          if (s.answer) {
            const a = document.createElement('div');
            a.textContent = t('practice.aLabel') + ' ' + s.answer;
            item.appendChild(a);
          }
          if (s.explanation) {
            const e = document.createElement('div');
            e.textContent = t('practice.eLabel') + ' ' + s.explanation;
            item.appendChild(e);
          }
          wrap.appendChild(item);
        });
        box.appendChild(wrap);
      }
    });

    $('#practice-back').addEventListener('click', () => {
      panel.classList.add('hidden');
      listBox.classList.remove('hidden');
    });

    practiceFilter.addEventListener('submit', (e) => { e.preventDefault(); loadList(); });
    loadList();
  }

  /* ============================================================
     教師端：AI 教材生成
     ============================================================ */
  const materialForm = $('#material-form');
  if (materialForm) {
    materialForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = materialForm.querySelector('button[type="submit"]');
      setLoading(btn, true, t('mat.generating'));
      setBusy(true, t('mat.generating'));
      const res = await post('/api/material', {
        subject: $('#material-subject').value,
        grade: $('#material-grade').value,
        topic: $('#material-topic').value,
        loc: getLoc(),
        lang: uiLang(),
      });
      setLoading(btn, false);
      setBusy(false);

      const box = $('#material-result');
      box.innerHTML = '';
      if (!res || !res.ok) { toast((res && res.error) || t('mat.failed')); return; }
      const m = res.data.material || {};
      const sections = [
        ['title', t('mat.topic')], ['objectives', t('mat.objectives')], ['content', t('mat.content')],
        ['examples', t('mat.examples')], ['exercises', t('mat.exercises')],
      ];
      sections.forEach(([key, label]) => {
        const val = (m[key] || '').toString().trim();
        if (!val) return;
        const sec = document.createElement('div');
        sec.className = 'card material-section';
        const h = document.createElement('h4');
        h.textContent = label;
        const body = document.createElement('div');
        body.className = 'body';
        body.textContent = val;
        sec.appendChild(h);
        sec.appendChild(body);
        box.appendChild(sec);
      });

      // 儲存按鈕：把這份教材寫進資料庫（generated_materials 表）
      const saveRow = document.createElement('div');
      saveRow.className = 'btn-row';
      const saveBtn = document.createElement('button');
      saveBtn.className = 'btn btn-ghost';
      saveBtn.type = 'button';
      saveBtn.textContent = t('mat.saveLibrary');
      saveBtn.addEventListener('click', async () => {
        setLoading(saveBtn, true, t('common.saving'));
        const r = await post('/api/materials', {
          subject: $('#material-subject').value,
          grade: $('#material-grade').value,
          topic: $('#material-topic').value,
          material_type: 'lesson_plan',
          material: m,
          prompt: 'Subject=' + $('#material-subject').value + '；Grade=' + $('#material-grade').value + '；Topic=' + $('#material-topic').value,
        });
        setLoading(saveBtn, false);
        if (r && r.ok) { saveBtn.textContent = t('mat.saved'); saveBtn.disabled = true; toast(t('mat.savedToast')); }
        else toast((r && r.error) || t('mat.saveFailed'));
      });
      // 下載 Word 檔：把這份教材匯出成 .docx
      const dlBtn = document.createElement('button');
      dlBtn.className = 'btn btn-ghost';
      dlBtn.type = 'button';
      dlBtn.textContent = t('mat.downloadWord');
      dlBtn.addEventListener('click', () => {
        downloadDocx('material', {
          material: m,
          subject: $('#material-subject').value,
          topic: $('#material-topic').value,
        }, ((m.title || $('#material-topic').value || 'material') + '.docx'));
      });
      saveRow.appendChild(saveBtn);
      saveRow.appendChild(dlBtn);
      box.appendChild(saveRow);
    });
  }

  /* ============================================================
     教師端：AI 自動出題
     ============================================================ */
  const generateForm = $('#generate-form');
  if (generateForm) {
    // 題數下拉的顯示文字（1/2/3 questions）依目前語言顯示
    $$('#gen-count option').forEach((o) => { o.textContent = t('gen.nQuestionsFmt', { n: o.value }); });
    generateForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = generateForm.querySelector('button[type="submit"]');
      setLoading(btn, true, t('gen.generating'));
      setBusy(true, t('gen.generating'));
      const res = await post('/api/generate', {
        subject: $('#gen-subject').value,
        topic: $('#gen-topic').value,
        grade: $('#gen-grade').value,
        type: $('#gen-type').value,
        difficulty: $('#gen-difficulty').value,
        count: parseInt($('#gen-count').value, 10) || 1,
        loc: getLoc(),
        lang: uiLang(),
      });
      setLoading(btn, false);
      setBusy(false);

      const box = $('#generate-result');
      box.innerHTML = '';
      if (!res || !res.ok) { toast((res && res.error) || t('mat.failed')); return; }
      const problems = (res.data.problems || []);
      problems.forEach((p) => { p.subject = $('#gen-subject').value; });

      // 下載 Word 檔：把這批題目一次匯出成 .docx
      if (problems.length) {
        const dlRow = document.createElement('div');
        dlRow.className = 'btn-row';
        const dlBtn = document.createElement('button');
        dlBtn.className = 'btn btn-ghost';
        dlBtn.type = 'button';
        dlBtn.textContent = t('gen.downloadWordFmt', { n: problems.length });
        dlBtn.addEventListener('click', () => {
          downloadDocx('questions', {
            subject: $('#gen-subject').value,
            problems: problems,
          }, (($('#gen-subject').value || 'questions') + '-questions.docx'));
        });
        dlRow.appendChild(dlBtn);
        box.appendChild(dlRow);
      }

      problems.forEach((p) => {
        const card = baseProblem(p);
        addAnswerToggle(card, p);
        const save = document.createElement('button');
        save.className = 'btn btn-primary btn-sm';
        save.type = 'button';
        save.textContent = t('gen.addToBank');
        save.addEventListener('click', async () => {
          setLoading(save, true, t('gen.adding'));
          const r = await post('/api/kb/add', {
            subject: p.subject || '數學',
            question: p.question || '',
            answer: p.answer || '',
            explanation: p.explanation || '',
            type: p.type || '',
            difficulty: p.difficulty || '',
            grade: $('#gen-grade').value,
            tags: 'AI-generated',
          });
          setLoading(save, false);
          if (r && r.ok) { save.textContent = t('gen.added'); save.disabled = true; toast(t('gen.addedToast')); }
          else toast((r && r.error) || t('gen.addFailed'));
        });
        card.appendChild(save);
        box.appendChild(card);
      });
    });
  }

  /* ============================================================
     教師端：題庫管理
     ============================================================ */
  const kbForm = $('#kb-form');
  if (kbForm) {
    const problemForm = $('#problem-form');

    async function loadStats() {
      const res = await getJSON('/api/kb/stats');
      if (!res || !res.ok) return;
      const box = $('#kb-stats');
      box.innerHTML = '';
      const total = document.createElement('span');
      total.className = 'stat-chip';
      total.innerHTML = t('kb.statsFmt', { n: '<b>' + res.data.total + '</b>' });
      box.appendChild(total);
      (res.data.by_subject || []).forEach((s) => {
        const chip = document.createElement('span');
        chip.className = 'stat-chip';
        chip.textContent = s.subject + ' ' + s.count;
        box.appendChild(chip);
      });
    }

    async function loadList() {
      const res = await post('/api/search', { query: $('#kb-input').value, subject: $('#kb-subject').value });
      const box = $('#kb-results');
      box.innerHTML = '';
      const list = res && res.data;
      if (!list || !list.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = t('kb.noMatch');
        box.appendChild(empty);
        return;
      }
      list.forEach((p) => {
        const card = baseProblem(p);
        addAnswerToggle(card, p);
        const actions = document.createElement('div');
        actions.className = 'problem-actions';

        const edit = document.createElement('button');
        edit.className = 'btn btn-ghost btn-sm';
        edit.type = 'button';
        edit.textContent = t('common.edit');
        edit.addEventListener('click', () => fillForm(p));
        actions.appendChild(edit);

        const del = document.createElement('button');
        del.className = 'btn btn-ghost btn-sm';
        del.type = 'button';
        del.textContent = t('common.delete');
        del.addEventListener('click', async () => {
          if (!confirm(t('kb.deleteConfirm'))) return;
          const r = await post('/api/kb/delete', { id: p.id });
          if (r && r.ok) { toast(t('kb.deleted')); loadList(); loadStats(); }
          else toast((r && r.error) || t('kb.deleteFailed'));
        });
        actions.appendChild(del);

        card.appendChild(actions);
        box.appendChild(card);
      });
    }

    function resetForm() {
      problemForm.reset();
      $('#problem-id').value = '';
      $('#problem-form-title').textContent = t('kb.addTitle');
      problemForm.classList.add('hidden');
    }
    function fillForm(p) {
      problemForm.classList.remove('hidden');
      $('#problem-form-title').textContent = t('kb.editTitle');
      $('#problem-id').value = p.id;
      $('#problem-subject').value = p.subject || '';
      $('#problem-grade').value = p.grade || '';
      $('#problem-type').value = p.type || '';
      $('#problem-difficulty').value = p.difficulty || '';
      $('#problem-tags').value = p.tags || '';
      $('#problem-question').value = p.question || '';
      $('#problem-answer').value = p.answer || '';
      $('#problem-explanation').value = p.explanation || '';
      problemForm.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    $('#add-toggle').addEventListener('click', () => {
      resetForm();
      problemForm.classList.remove('hidden');
      $('#problem-form-title').textContent = t('kb.addTitle');
    });
    $('#problem-cancel').addEventListener('click', resetForm);
    problemForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = $('#problem-id').value;
      const payload = {
        subject: $('#problem-subject').value,
        grade: $('#problem-grade').value,
        type: $('#problem-type').value,
        difficulty: $('#problem-difficulty').value,
        tags: $('#problem-tags').value,
        question: $('#problem-question').value,
        answer: $('#problem-answer').value,
        explanation: $('#problem-explanation').value,
      };
      const btn = $('#problem-submit');
      setLoading(btn, true, t('common.saving'));
      const r = id ? await post('/api/kb/update', Object.assign({ id: parseInt(id, 10) }, payload))
                   : await post('/api/kb/add', payload);
      setLoading(btn, false);
      if (r && r.ok) {
        toast(id ? t('kb.changesSaved') : t('kb.questionAdded'));
        resetForm();
        loadList();
        loadStats();
      } else {
        toast((r && r.error) || t('kb.saveFailed'));
      }
    });

    kbForm.addEventListener('submit', (e) => { e.preventDefault(); loadList(); });
    loadStats();
    loadList();
  }

  /* ============================================================
     教師端：教材庫（手動新增／瀏覽／刪除，存 generated_materials 表）
     ============================================================ */
  const matAddForm = $('#material-add-form');
  if (matAddForm) {
    async function loadMaterials() {
      const res = await getJSON('/api/materials');
      const box = $('#materials-list');
      box.innerHTML = '';
      const list = res && res.data;
      if (!list || !list.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = t('matLib.empty');
        box.appendChild(empty);
        return;
      }
      list.forEach((m) => {
        const mat = m.material || {};
        const card = document.createElement('div');
        card.className = 'card problem';

        const meta = document.createElement('div');
        meta.className = 'problem-meta';
        [m.subject, m.grade, m.topic].filter(Boolean).forEach((b) => {
          const s = document.createElement('span');
          s.className = 'badge';
          s.textContent = b;
          meta.appendChild(s);
        });
        card.appendChild(meta);

        const title = document.createElement('div');
        title.className = 'problem-question';
        title.textContent = texToText((mat.title || m.topic || t('matLib.untitled')).toString());
        card.appendChild(title);

        const detail = document.createElement('div');
        detail.className = 'problem-detail hidden';
        [['objectives', t('matLib.objectives')], ['content', t('matLib.content')],
         ['examples', t('matLib.examples')], ['exercises', t('matLib.exercises')]].forEach(([key, label]) => {
          const val = String(mat[key] || '').trim();
          if (!val) return;
          const sec = document.createElement('div');
          sec.className = 'ans';
          const h = document.createElement('strong');
          h.textContent = label;
          const body = document.createElement('div');
          body.textContent = texToText(val);
          sec.appendChild(h);
          sec.appendChild(document.createTextNode(' '));
          sec.appendChild(body);
          detail.appendChild(sec);
        });
        card.appendChild(detail);

        const actions = document.createElement('div');
        actions.className = 'problem-actions';

        const toggle = document.createElement('button');
        toggle.className = 'btn btn-ghost btn-sm';
        toggle.type = 'button';
        toggle.textContent = t('common.showAnswer');
        toggle.addEventListener('click', () => {
          const hidden = detail.classList.toggle('hidden');
          toggle.textContent = hidden ? t('common.showAnswer') : t('common.hideAnswer');
        });
        actions.appendChild(toggle);

        const del = document.createElement('button');
        del.className = 'btn btn-ghost btn-sm';
        del.type = 'button';
        del.textContent = t('common.delete');
        del.addEventListener('click', async () => {
          if (!confirm(t('matLib.deleteConfirm'))) return;
          const r = await post('/api/materials/delete', { id: m.id });
          if (r && r.ok) { toast(t('matLib.deleted')); loadMaterials(); }
          else toast((r && r.error) || t('matLib.deleteFailed'));
        });
        actions.appendChild(del);

        card.appendChild(actions);
        box.appendChild(card);
      });
    }

    function resetMaterialForm() {
      matAddForm.reset();
      matAddForm.classList.add('hidden');
    }

    $('#mat-add-toggle').addEventListener('click', () => {
      resetMaterialForm();
      matAddForm.classList.remove('hidden');
      matAddForm.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    $('#mat-cancel').addEventListener('click', resetMaterialForm);

    matAddForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const subject = $('#mat-subject').value;
      const content = $('#mat-content').value.trim();
      if (!subject || !content) { toast(t('matLib.required')); return; }
      const btn = $('#mat-submit');
      setLoading(btn, true, t('common.saving'));
      const r = await post('/api/materials', {
        subject: subject,
        grade: $('#mat-grade').value,
        topic: $('#mat-topic').value.trim(),
        material_type: 'lesson_plan',
        material: {
          title: $('#mat-title').value.trim() || $('#mat-topic').value.trim() || subject,
          objectives: $('#mat-objectives').value.trim(),
          content: content,
          examples: $('#mat-examples').value.trim(),
          exercises: $('#mat-exercises').value.trim(),
        },
      });
      setLoading(btn, false);
      if (r && r.ok) {
        toast(t('matLib.saved'));
        resetMaterialForm();
        loadMaterials();
      } else {
        toast((r && r.error) || t('matLib.saveFailed'));
      }
    });

    loadMaterials();
  }

  /* ============================================================
     教師端：多語言翻譯
     ============================================================ */
  const translateForm = $('#translate-form');
  if (translateForm) {
    // 用 32 種語言填滿「目標語言」下拉選單（值用英文名，AI 翻譯時最能正確辨識）
    const targetSel = $('#translate-target');
    if (targetSel && window.I18N && window.I18N.LANGS) {
      window.I18N.LANGS.forEach((l) => {
        const o = document.createElement('option');
        o.value = l[2]; // English name
        o.textContent = l[1] + ' · ' + l[2]; // native · english
        targetSel.appendChild(o);
      });
    }
    translateForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = translateForm.querySelector('button[type="submit"]');
      setLoading(btn, true, t('tr.translating'));
      setBusy(true, t('tr.translating'));
      const res = await post('/api/translate', {
        text: $('#translate-text').value,
        target: $('#translate-target').value,
        loc: getLoc(),
      });
      setLoading(btn, false);
      setBusy(false);
      const box = $('#translate-result');
      if (res && res.ok) {
        box.textContent = res.data.translated;
        box.classList.remove('hidden');
      } else {
        toast((res && res.error) || t('tr.failed'));
      }
    });
  }

  /* ============================================================
     本地化設定表單（在 modal 中）
     ============================================================ */
  const locForm = $('#loc-form');
  if (locForm) {
    const map = {
      region: '#loc-region', language: '#loc-language', grade: '#loc-grade',
      network: '#loc-network', system: '#loc-system', content: '#loc-content', context: '#loc-context',
    };
    const saved = getLoc();
    Object.keys(map).forEach((k) => {
      const el = $(map[k]);
      if (el) el.value = saved[k] || '';
    });
    locForm.addEventListener('submit', (e) => {
      e.preventDefault();
      saveLoc({
        region: $('#loc-region').value,
        language: $('#loc-language').value,
        grade: $('#loc-grade').value,
        network: $('#loc-network').value,
        system: $('#loc-system').value.trim(),
        content: $('#loc-content').value.trim(),
        context: $('#loc-context').value.trim(),
      });
      toast(t('loc.saved'));
      closeLoc();
    });
    $('#loc-reset').addEventListener('click', () => {
      saveLoc({});
      Object.keys(map).forEach((k) => { const el = $(map[k]); if (el) el.value = ''; });
      toast(t('loc.cleared'));
    });
  }
})();
