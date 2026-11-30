/* ============================================================
   拍照解題（圖像識別）
   選圖／拍照 → 本機預覽 → 自動上傳 → 原圖送華為雲 MaaS 視覺模型
   → 原圖下方顯示答案與步驟
   → 背景 OCR／題庫比對（收在「查看辨識文字」）
   依賴：i18n-snap.js、app.js 的 window.JunqiaoChat
   ============================================================ */
(function () {
  'use strict';

  var $ = function (s, c) { return (c || document).querySelector(s); };
  var modal = $('#snap-modal');
  var cameraInput = $('#camera-input');
  var galleryInput = $('#gallery-input');
  if (!modal) return;

  var t = function (key, vars) { return window.t ? window.t(key, vars) : key; };
  var clean = function (s) { return window.texToText ? window.texToText(s || '') : (s || ''); };
  var bridge = function () { return window.JunqiaoChat || null; };

  function conversationId() {
    try {
      if (window.JunqiaoDoc && window.JunqiaoDoc.conversationId) return window.JunqiaoDoc.conversationId();
    } catch (e) {}
    return '';
  }

  function exportMessage(messageId) {
    if (!messageId) return;
    var cid = conversationId();
    var url = '/api/export/message/' + encodeURIComponent(messageId) +
      (cid ? '?conversation_id=' + encodeURIComponent(cid) : '');
    window.location.href = url;
  }

  var els = {
    modal: modal,
    attachPanel: $('#attach-panel'), attachImg: $('#attach-img'),
    attachName: $('#attach-name'), attachStatus: $('#attach-status'),
    attachHint: $('#attach-hint'), attachRetake: $('#attach-retake'),
    attachChange: $('#attach-change'), attachRemove: $('#attach-remove'),
    attachUpload: $('#attach-upload'), attachRetry: $('#attach-retry'),
    attachView: $('#attach-view'), attachEdit: $('#attach-edit'), attachManual: $('#attach-manual'),
    close: $('#snap-close'), title: $('#snap-title'), sub: $('#snap-sub'), body: $('#snap-body'),
    previewWrap: $('#snap-preview-wrap'), preview: $('#snap-preview'),
    change: $('#snap-change'), cancel: $('#snap-cancel'), viewText: $('#snap-view-text'),
    picker: $('#snap-picker'), choose: $('#snap-choose'), manualStart: $('#snap-manual-start'),
    solve: $('#snap-solve'), solveLoading: $('#snap-solve-loading'),
    solveLoadingText: $('#snap-solve-loading-text'), solveError: $('#snap-solve-error'),
    solveErrorText: $('#snap-solve-error-text'), retrySolve: $('#snap-retry-solve'),
    solveViewText: $('#snap-solve-view-text'), solveResult: $('#snap-solve-result'),
    tools: $('#snap-tools'), backSolve: $('#snap-back-solve'), useOcr: $('#snap-use-ocr'),
    ocrLoading: $('#snap-ocr-loading'), ocrError: $('#snap-ocr-error'),
    ocrErrorText: $('#snap-ocr-error-text'), retryOcr: $('#snap-retry-ocr'),
    edit: $('#snap-edit'), warnings: $('#snap-warnings'), qlist: $('#snap-qlist'),
    text: $('#snap-text'), search: $('#snap-search'), editCancel: $('#snap-edit-cancel'),
    searching: $('#snap-searching'), searchError: $('#snap-search-error'),
    searchErrorText: $('#snap-search-error-text'), retrySearch: $('#snap-retry-search'),
    backEdit: $('#snap-back-edit'), results: $('#snap-results'),
    manual: $('#snap-manual'),
    hint: $('#snap-image-hint'), firstRun: $('.snap-first-run')
  };

  var canCamera = false;
  try {
    canCamera = navigator.maxTouchPoints > 0 &&
      window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
  } catch (e) {}

  var pipelineToken = 0;      // 換圖／移除時讓所有舊請求失效
  var solveToken = 0;         // 單次解題請求 token
  var searchToken = 0;
  var currentDataUrl = null;
  var currentFile = null;
  var currentUploadId = null;
  var lastOcr = null;
  var lastSolve = null;
  var lastSolveError = null;
  var lastQuestionIndex = null;
  var bankMatch = null;
  var ocrState = 'idle';      // idle / running / done / failed / unavailable / manual
  var ocrError = '';
  var solveState = 'idle';    // idle / uploading / solving / answered / need_selection / need_retake / not_question / raw / error
  var uploading = false;
  var solving = false;
  var retryMode = 'upload';
  var ocrAvailable = true;
  var visionConfigured = null;
  var maxMB = 8;
  var questions = [];
  var selectedIndex = 0;
  var lastFocus = null;
  var bankSlot = null;
  var ocrDraft = null;        // 使用者在辨識文字欄的修改，重開 modal 時保留
  var manualDraft = null;     // 手動輸入草稿
  var manualMode = false;     // 學生正在手動輸入，勿被晚到的 OCR 覆蓋
  var lastSearchResult = null; // 手動按「確認並搜題」的結果，重開工具時保留

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  function show(node) { if (node) node.classList.remove('hidden'); }
  function hide(node) { if (node) node.classList.add('hidden'); }
  function setText(node, text) { if (node) node.textContent = text; }
  function setSendDisabled(disabled) {
    var btn = document.querySelector('.btn-send');
    if (btn) btn.disabled = !!disabled;
  }

  function notify(msg) {
    var toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(notify.timer);
    notify.timer = setTimeout(function () { toast.classList.remove('show'); }, 3200);
  }

  function api(path, payload) {
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {})
    }).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok || !data || data.ok === false) {
          var err = new Error((data && data.error) || t('snap.error.network'));
          err.code = data && data.code;
          err.status = res.status;
          throw err;
        }
        return data.data;
      });
    }).catch(function (err) {
      if (err && err.code) throw err;
      var e = new Error(t('snap.error.network'));
      e.code = 'network';
      throw e;
    });
  }

  function errorText(err, fallbackKey) {
    var map = {
      unsupported_image_type: 'invalid_image',
      invalid_base64: 'invalid_image',
      image_empty: 'invalid_image',
      invalid_image: 'invalid_image',
      image_too_small: 'invalid_image',
      empty_image: 'invalid_image',
      image_too_large: 'image_too_large',
      upload_not_found: 'upload_expired',
      ocr_unavailable: 'ocr_unavailable',
      ocr_failed: 'ocr_failed',
      search_failed: 'search_failed',
      empty_query: 'empty_query',
      invalid_question_index: 'invalid_question_index',
      vision_not_configured: 'vision_not_configured',
      vision_unreachable: 'vision_unreachable',
      vision_timeout: 'vision_timeout',
      vision_auth_failed: 'vision_auth_failed',
      vision_endpoint_not_found: 'vision_endpoint_not_found',
      vision_rate_limited: 'vision_rate_limited',
      vision_failed: 'vision_failed',
      vision_bad_response: 'vision_bad_response',
      solve_failed: 'solve_failed'
    };
    var code = (err && err.code) ? (map[err.code] || err.code) : '';
    var key = 'snap.error.' + code;
    var msg = code ? t(key, { mb: maxMB }) : key;
    if (!code || msg === key) msg = t(fallbackKey, { mb: maxMB });
    return msg === fallbackKey ? t('snap.error.network') : msg;
  }

  /* ---------- 輸入框上方的附件狀態 ---------- */
  function panelShow(on) {
    var box = els.attachPanel ? els.attachPanel.closest('.chat-box') : null;
    if (on) {
      show(els.attachPanel);
      if (box) box.classList.add('has-attach');
    } else {
      hide(els.attachPanel);
      if (box) box.classList.remove('has-attach');
    }
  }

  function setStatus(text, kind) {
    if (!els.attachStatus) return;
    els.attachStatus.textContent = text;
    els.attachStatus.className = 'attach-status' + (kind ? ' ' + kind : '');
  }

  function setButtons(opts) {
    opts = opts || {};
    [els.attachRetake, els.attachChange, els.attachRemove, els.attachUpload,
     els.attachRetry, els.attachView, els.attachEdit, els.attachManual].forEach(function (n) { hide(n); });
    if (opts.retake && canCamera) show(els.attachRetake);
    if (opts.change) show(els.attachChange);
    if (opts.remove) show(els.attachRemove);
    if (opts.upload) show(els.attachUpload);
    if (opts.retry) {
      show(els.attachRetry);
      els.attachRetry.textContent = opts.retry === 'ocr' ? t('upload.retryOcr')
        : (opts.retry === 'solve' ? t('upload.retrySolve') : t('upload.retryUpload'));
    }
    if (opts.view) show(els.attachView);
    if (opts.edit) show(els.attachEdit);
    if (opts.manual) show(els.attachManual);
  }

  function stateUploading() {
    uploading = true; solving = false;
    setStatus(t('upload.uploading'), 'busy');
    setText(els.attachHint, t('upload.oneAtATime'));
    setButtons({ remove: true });
    setSendDisabled(true);
  }

  function stateSolving() {
    uploading = false; solving = true;
    setStatus(t('upload.solving'), 'busy');
    setText(els.attachHint, t('upload.solvingHint'));
    setButtons({ remove: true });
    setSendDisabled(true);
  }

  function stateSolved(kind) {
    uploading = false; solving = false;
    var status = kind === 'need_selection' ? t('upload.needSelect')
      : (kind === 'need_retake' ? t('upload.needRetake')
        : (kind === 'not_question' ? t('upload.notQuestion') : t('upload.solved')));
    setStatus(status, (kind === 'need_retake' || kind === 'not_question') ? 'error' : 'ok');
    setText(els.attachHint, t(kind === 'not_question' ? 'upload.notQuestionHint' : 'upload.solvedHint'));
    setButtons({ change: true, remove: true, view: true, edit: true });
    setSendDisabled(false);
  }

  function stateUploadError(msg) {
    uploading = false; solving = false; retryMode = 'upload';
    setStatus(t('upload.uploadFailed'), 'error');
    setText(els.attachHint, msg || t('upload.ocrErrorHint'));
    setButtons({ retake: true, change: true, remove: true, retry: 'upload' });
    setSendDisabled(false);
  }

  function stateSolveError(msg) {
    uploading = false; solving = false; retryMode = 'solve';
    setStatus(t('upload.solveFailed'), 'error');
    setText(els.attachHint, msg || t('upload.solveErrorHint'));
    setButtons({
      retake: true, change: true, remove: true, retry: 'solve',
      edit: ocrState === 'done', manual: true,
    });
    setSendDisabled(false);
  }

  function deleteUpload() {
    var uid = currentUploadId;
    currentUploadId = null;
    if (!uid) return;
    fetch('/api/snap/upload/delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ upload_id: uid })
    }).catch(function () {});
  }

  function resetAttachment(keepPanel) {
    pipelineToken++;
    solveToken++;
    searchToken++;
    deleteUpload();
    lastOcr = null;
    lastSolve = null;
    lastSolveError = null;
    lastQuestionIndex = null;
    bankMatch = null;
    bankSlot = null;
    questions = [];
    selectedIndex = 0;
    ocrState = 'idle';
    ocrError = '';
    solveState = 'idle';
    uploading = false;
    solving = false;
    ocrDraft = null;
    manualDraft = null;
    manualMode = false;
    lastSearchResult = null;
    currentDataUrl = null;
    currentFile = null;
    if (!keepPanel) {
      panelShow(false);
      if (els.attachImg) els.attachImg.removeAttribute('src');
      if (els.attachName) els.attachName.textContent = '';
      if (els.attachStatus) els.attachStatus.textContent = '';
      if (els.attachHint) els.attachHint.textContent = '';
      setSendDisabled(false);
    }
  }

  function onFile(file) {
    if (!file) return;
    var okTypes = ['image/jpeg', 'image/png', 'image/webp'];
    var name = file.name || '';
    var typeOK = okTypes.indexOf(file.type) !== -1 ||
      (!file.type && /\.(jpe?g|png|webp)$/i.test(name));
    if (!typeOK) { notify(t('snap.error.invalid_image')); return; }
    if (file.size > maxMB * 1024 * 1024) {
      notify(t('snap.error.image_too_large', { mb: maxMB }));
      return;
    }

    // 換新圖時，取消上一張尚未送出的「繼續追問」待附圖片。
    clearPendingImage();
    var my = ++pipelineToken;
    deleteUpload();
    lastOcr = null;
    lastSolve = null;
    lastSolveError = null;
    lastQuestionIndex = null;
    bankMatch = null;
    bankSlot = null;
    questions = [];
    selectedIndex = 0;
    ocrState = 'idle';
    ocrError = '';
    solveState = 'idle';
    uploading = false;
    solving = false;
    ocrDraft = null;
    manualDraft = null;
    manualMode = false;
    lastSearchResult = null;
    currentFile = file;

    var reader = new FileReader();
    reader.onload = function () {
      if (my !== pipelineToken) return;
      currentDataUrl = reader.result;
      panelShow(true);
      if (els.attachImg) els.attachImg.src = currentDataUrl;
      if (els.attachName) els.attachName.textContent = name || t('upload.selectedImage');
      openSolvingModal();
      startPipeline(my);
    };
    reader.onerror = function () {
      if (my !== pipelineToken) return;
      notify(t('snap.error.invalid_image'));
    };
    reader.readAsDataURL(file);
  }

  /* ---------- 上傳 → 視覺解題（OCR 在背景並行） ---------- */
  function startPipeline(my) {
    if (!currentDataUrl || uploading || solving) return;
    if (my === undefined) { my = ++pipelineToken; }
    stateUploading();
    showSolveLoading('upload');
    api('/api/snap/upload', { image: currentDataUrl }).then(function (data) {
      if (my !== pipelineToken) return;
      currentUploadId = data.upload_id;
      // OCR 只作輔助與題庫比對，不阻塞看圖解題；失敗也不影響 MaaS 結果。
      runOcr(my);
      runSolve(my, null);
    }).catch(function (err) {
      if (my !== pipelineToken) return;
      lastSolveError = err;
      solveState = 'error';
      stateUploadError(errorText(err, 'upload.uploadFailed'));
      showSolveError(err, 'upload');
    });
  }

  function runSolve(my, questionIndex) {
    if (my !== pipelineToken || !currentUploadId) return;
    if (solving) return;                 // 防止連按造成重複請求
    solving = true;
    lastQuestionIndex = (questionIndex === undefined ? null : questionIndex);
    solveState = 'solving';
    stateSolving();
    showSolveLoading(questionIndex ? 'question' : 'solve', questionIndex);
    var token = ++solveToken;

    api('/api/snap/solve', {
      upload_id: currentUploadId,
      question_index: (questionIndex === undefined ? null : questionIndex),
      conversation_id: conversationId()
    }).then(function (data) {
      if (my !== pipelineToken || token !== solveToken) return;
      solving = false;
      lastSolve = data;
      lastSolveError = null;
      solveState = data.status || 'answered';
      hide(els.solveLoading);
      hide(els.solveError);
      renderSolveResult(data);
      show(els.solveResult);
      stateSolved(solveState);
      window.dispatchEvent(new Event('junqiao:ai-answer'));
    }).catch(function (err) {
      if (my !== pipelineToken || token !== solveToken) return;
      solving = false;
      lastSolve = null;
      lastSolveError = err;
      solveState = 'error';
      stateSolveError(errorText(err, 'snap.error.solve_failed'));
      showSolveError(err, 'solve');
    });
  }

  function retrySolve() {
    if (solving) return;
    if (!currentUploadId) { startPipeline(); return; }
    runSolve(pipelineToken, lastQuestionIndex);
  }

  function showSolveLoading(kind, index) {
    show(els.body);
    show(els.solve);
    hide(els.solveError);
    hide(els.solveResult);
    show(els.solveLoading);
    var key = kind === 'upload' ? 'snap.solve.uploading'
      : (kind === 'question' ? 'snap.solve.selecting' : 'snap.solve.loading');
    setText(els.solveLoadingText, t(key, { n: index || '' }));
    solveState = kind === 'upload' ? 'uploading' : 'solving';
  }

  function showSolveError(err, stage) {
    show(els.body);
    show(els.solve);
    hide(els.solveLoading);
    hide(els.solveResult);
    show(els.solveError);
    var key = stage === 'upload' ? 'snap.error.upload_failed' : 'snap.error.solve_failed';
    setText(els.solveErrorText, errorText(err, key));
    if (err && err.message) els.solveErrorText.title = err.message;
  }

  /* ---------- 解題結果 ---------- */
  function renderSolveResult(data) {
    els.solveResult.innerHTML = '';
    bankSlot = null;
    var card = el('div', 'snap-card snap-solve-card');

    var head = el('div', 'snap-result-head');
    head.appendChild(el('h4', null, t('snap.solve.heading')));
    var badge = el('span', 'snap-source-badge ai', t('snap.solve.visionBadge'));
    if (data && data.model) badge.title = data.model;
    head.appendChild(badge);
    if (data && data.status === 'need_selection') {
      head.appendChild(el('span', 'snap-status ambiguous', t('snap.solve.needSelection')));
    } else if (data && data.status === 'need_retake') {
      head.appendChild(el('span', 'snap-status ambiguous', t('snap.solve.needRetake')));
    } else if (data && data.status === 'not_question') {
      head.appendChild(el('span', 'snap-status notfound', t('snap.solve.notQuestion')));
    } else if (data && data.status === 'raw') {
      head.appendChild(el('span', 'snap-status notfound', t('snap.solve.rawBadge')));
    }
    card.appendChild(head);

    if (data && data.question_text) {
      var q = el('div', 'snap-solve-question');
      q.appendChild(el('strong', null, t('snap.solve.questionRead')));
      q.appendChild(el('div', 'snap-qtext', clean(data.question_text)));
      card.appendChild(q);
    }

    if (data && data.status === 'need_selection') {
      if (data.message) card.appendChild(el('p', 'snap-hint', clean(data.message)));
      card.appendChild(el('div', 'snap-qlist-title', t('snap.solve.pickQuestion')));
      var picker = el('div', 'snap-qlist');
      (data.question_summaries || []).forEach(function (summary, i) {
        var b = el('button', 'snap-qitem', summary || t('snap.questionN', { n: i + 1 }));
        b.type = 'button';
        b.addEventListener('click', function () {
          if (solving) return;
          runSolve(pipelineToken, i + 1);
        });
        picker.appendChild(b);
      });
      card.appendChild(picker);
      card.appendChild(el('p', 'snap-hint', t('snap.solve.selectionHint')));
      els.solveResult.appendChild(card);
      return;
    }

    if (data && data.status === 'need_retake') {
      var missing = el('div', 'snap-warn snap-missing');
      missing.appendChild(el('strong', null, t('snap.solve.missingInfo')));
      missing.appendChild(document.createTextNode(clean(data.missing_info || data.message || '')));
      card.appendChild(missing);
    }

    if (data && data.status === 'not_question') {
      card.appendChild(el('p', 'snap-hint', clean(data.message || t('snap.solve.notQuestionHint'))));
    }

    if (data && data.status === 'raw') {
      card.appendChild(el('p', 'snap-hint', t('snap.solve.rawNote')));
      card.appendChild(el('div', 'snap-raw', clean(data.raw_text || '')));
    }

    // answered／need_retake 若已有內容，照樣先答案後步驟顯示；
    // need_retake 會在 above 先提示要補拍哪裡。
    if (data && (data.answer || (data.steps && data.steps.length))) {
      var answer = el('div', 'snap-answer');
      answer.appendChild(el('h5', null, t('snap.solve.answer')));
      answer.appendChild(el('div', 'snap-answer-text', clean(data.answer || '—')));
      if (data.selected_option) {
        answer.appendChild(el('div', 'snap-option', t('snap.solve.selectedOption') + '：' + data.selected_option));
      }
      card.appendChild(answer);

      if (data.steps && data.steps.length) {
        var steps = el('div', 'snap-steps-block');
        steps.appendChild(el('h5', null, t('snap.solve.steps')));
        var ol = el('ol', 'snap-steps');
        data.steps.forEach(function (s) { ol.appendChild(el('li', null, clean(s))); });
        steps.appendChild(ol);
        card.appendChild(steps);
      }
    }

    if (data && data.used_values) {
      var used = el('div', 'snap-used');
      used.appendChild(el('strong', null, t('snap.solve.usedValues')));
      used.appendChild(document.createTextNode(clean(data.used_values)));
      card.appendChild(used);
    }

    // 題庫原有答案獨立一塊，避免和本次 AI 看圖講解混在一起。
    bankSlot = el('div', 'snap-bank-slot');
    card.appendChild(bankSlot);

    var actions = el('div', 'snap-actions');
    actions.appendChild(actionBtn(t('snap.viewOcr'), 'btn btn-ghost btn-sm', openOcrTools));
    if (bridge()) {
      actions.appendChild(actionBtn(t('snap.solve.continueChat'), 'btn btn-ghost btn-sm', continueChat));
    }
    if (data && data.message_id && (data.answer || (data.steps && data.steps.length) || data.raw_text)) {
      var exportBtn = actionBtn(t('export.word'), 'btn btn-ghost btn-sm', function () {
        exportMessage(data.message_id);
      });
      exportBtn.title = t('export.wordHint');
      actions.appendChild(exportBtn);
    }
    card.appendChild(actions);
    card.appendChild(el('p', 'snap-hint', t('snap.solve.visionNote')));
    els.solveResult.appendChild(card);
    renderBankMatch();
  }

  function renderBankMatch() {
    if (!bankSlot) return;
    bankSlot.innerHTML = '';
    if (ocrState === 'running') {
      bankSlot.appendChild(el('p', 'snap-hint', t('snap.solve.bankPending')));
      return;
    }
    if (ocrState === 'failed' || ocrState === 'unavailable') {
      bankSlot.appendChild(el('p', 'snap-hint', t('snap.solve.bankNoOcr')));
      return;
    }
    if (!bankMatch) return;
    if (bankMatch.query && !(bankMatch.query.text || '').trim()) {
      bankSlot.appendChild(el('p', 'snap-hint', t('snap.solve.bankNoOcr')));
      return;
    }
    if (bankMatch.status === 'error') {
      bankSlot.appendChild(el('p', 'snap-hint', t('snap.solve.bankError')));
      return;
    }

    var original = bankMatch.original;
    var candidate = (bankMatch.candidates && bankMatch.candidates[0]) || null;
    if (bankMatch.status === 'found' && original) {
      bankSlot.appendChild(bankCard(original, 'bank', t('snap.solve.bankHit')));
    } else if (bankMatch.status === 'ambiguous' && candidate) {
      bankSlot.appendChild(bankCard(candidate, 'similar', t('snap.solve.bankCandidate')));
    } else {
      bankSlot.appendChild(el('p', 'snap-hint', t('snap.solve.bankMiss')));
    }
  }

  function bankCard(rec, cls, label) {
    var box = el('div', 'snap-bank-card');
    var head = el('div', 'snap-result-head');
    head.appendChild(el('span', 'snap-source-badge ' + cls, label));
    box.appendChild(head);
    if (rec.question) box.appendChild(el('div', 'snap-qtext', clean(rec.question)));
    if (rec.answer) {
      var a = el('div', 'snap-bank-line');
      a.appendChild(el('strong', null, t('snap.bankAnswer') + '：'));
      a.appendChild(document.createTextNode(clean(rec.answer)));
      box.appendChild(a);
    }
    if (rec.explanation) {
      var e = el('div', 'snap-bank-line');
      e.appendChild(el('strong', null, t('snap.bankExplanation') + '：'));
      e.appendChild(document.createTextNode(clean(rec.explanation)));
      box.appendChild(e);
    }
    return box;
  }

  function clearPendingImage() {
    var b = bridge();
    if (b && b.setPendingImage) b.setPendingImage(null);
  }

  function continueChat() {
    var b = bridge();
    if (!b || !b.setQuestionContext) return;
    var isNotQuestion = lastSolve && lastSolve.status === 'not_question';
    // 只有「看不出是題目」時，才把原圖附在下一則文字訊息上方；
    // 其他情況清掉舊的待附圖片，避免附錯圖。
    if (b.setPendingImage) {
      b.setPendingImage(isNotQuestion && currentDataUrl ? currentDataUrl : null);
    }
    var text = (lastSolve && lastSolve.question_text) || (lastOcr && lastOcr.text) || '';
    if (text) {
      b.setQuestionContext({
        text: text,
        options: [],
        question_id: null,
        subject: '',
        source: 'ocr',
        bank_answer: '',
        bank_explanation: '',
        is_original: false
      });
    }
    closeModal();
    var input = document.getElementById('chat-input');
    if (input) input.focus();
    notify(t(isNotQuestion && currentDataUrl ? 'snap.imageAttachedNext' : 'snap.contextSet'));
  }

  /* ---------- OCR／題庫工具（收起，點「查看辨識文字」才展開） ---------- */
  function runOcr(my) {
    if (!currentUploadId || ocrState === 'running') return;
    ocrState = 'running';
    ocrError = '';
    renderOcrTools();
    renderBankMatch();

    api('/api/snap/ocr', { upload_id: currentUploadId }).then(function (data) {
      if (my !== pipelineToken) return;
      lastOcr = data;
      questions = (data.questions && data.questions.length) ? data.questions : [];
      selectedIndex = 0;
      ocrState = 'done';
      if (manualMode) {
        // 學生已在手動輸入題目：保留他正在打的字，只用 OCR 結果更新狀態。
        renderOcrTools();
      } else {
        ocrDraft = null;
        fillEditor(data);
        renderOcrTools();
        autoBankSearch(data.text || '');
      }
    }).catch(function (err) {
      if (my !== pipelineToken) return;
      lastOcr = null;
      if (err && err.code === 'ocr_unavailable') ocrState = 'unavailable';
      else ocrState = 'failed';
      ocrError = errorText(err, 'snap.error.ocr_failed');
      renderOcrTools();
      renderBankMatch();
    });
  }

  function fillEditor(data) {
    els.warnings.innerHTML = '';
    els.qlist.innerHTML = '';
    renderWarnings((data && data.warnings) || []);
    els.text.value = questions.length ? questions[0].text : ((data && data.text) || '');
    els.text.disabled = false;
    els.search.disabled = false;
    renderQuestionList();
    if (ocrState === 'done') {
      hide(els.ocrLoading);
      hide(els.ocrError);
      show(els.edit);
    }
  }

  function autoBankSearch(text) {
    var my = ++searchToken;
    if (!(text || '').trim()) {
      bankMatch = { status: 'not_found', query: { text: '' }, candidates: [] };
      renderBankMatch();
      return;
    }
    api('/api/snap/search', { question: text }).then(function (data) {
      if (my !== searchToken) return;
      bankMatch = data;
      renderBankMatch();
    }).catch(function () {
      if (my !== searchToken) return;
      // 比對失敗不等於「題庫沒有這題」；不要誤導學生。
      bankMatch = { status: 'error', query: { text: text }, candidates: [] };
      renderBankMatch();
    });
  }

  function renderOcrTools() {
    hide(els.ocrLoading);
    hide(els.ocrError);
    hide(els.edit);
    if (ocrState === 'running') {
      show(els.ocrLoading);
    } else if (ocrState === 'unavailable') {
      setText(els.ocrErrorText, t('snap.error.ocr_unavailable'));
      show(els.ocrError);
    } else if (ocrState === 'failed') {
      setText(els.ocrErrorText, ocrError || t('snap.error.ocr_failed'));
      show(els.ocrError);
    } else if (ocrState === 'done' || ocrState === 'manual') {
      show(els.edit);
    }
    updateUseOcrButton();
  }

  function updateUseOcrButton() {
    if (!els.useOcr) return;
    if (manualMode && lastOcr && ocrState === 'done') show(els.useOcr);
    else hide(els.useOcr);
  }

  function useRecognizedText() {
    if (!lastOcr) return;
    manualMode = false;
    ocrDraft = null;
    lastSearchResult = null;
    ocrState = 'done';
    fillEditor(lastOcr);
    renderOcrTools();
    autoBankSearch(lastOcr.text || '');
  }

  function openOcrTools() {
    if (!currentUploadId && !currentDataUrl) return;
    if (!modal.classList.contains('open')) openSolvedModal();
    show(els.body);
    show(els.tools);
    if (!currentUploadId) {
      hide(els.ocrLoading);
      hide(els.edit);
      setText(els.ocrErrorText, t('snap.error.upload_failed'));
      show(els.ocrError);
      return;
    }
    if (ocrState === 'idle') runOcr(pipelineToken);
    else if (ocrState === 'done' && lastOcr) {
      if (manualMode) {
        els.text.value = manualDraft === null ? '' : manualDraft;
      } else {
        fillEditor(lastOcr);
        if (ocrDraft !== null) els.text.value = ocrDraft;
      }
    } else if (ocrState === 'manual') {
      els.text.value = manualDraft === null ? '' : manualDraft;
    }
    renderOcrTools();
    if (lastSearchResult && (ocrState === 'done' || ocrState === 'manual')) {
      renderResults(lastSearchResult);
      show(els.results);
    }
    if (els.tools.scrollIntoView) {
      els.tools.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }

  function openManualEditor() {
    if (!modal.classList.contains('open')) openSolvedModal();
    show(els.body);
    hide(els.solve);
    show(els.tools);
    hide(els.ocrLoading);
    hide(els.ocrError);
    hide(els.searching);
    hide(els.searchError);
    hide(els.results);
    show(els.edit);
    if (!manualMode) lastSearchResult = null;
    manualMode = true;
    ocrState = ocrState === 'running' ? 'running' : 'manual';
    els.text.value = manualDraft === null ? '' : manualDraft;
    els.text.disabled = false;
    els.search.disabled = false;
    els.warnings.innerHTML = '';
    els.qlist.innerHTML = '';
    updateUseOcrButton();
    if (els.title) els.title.textContent = t('upload.manualTitle');
    if (els.sub) els.sub.textContent = t('upload.manualSubtitle');
    setTimeout(function () { els.text.focus(); }, 40);
  }

  /* ---------- 題目編輯 / 搜尋（沿用原題庫流程） ---------- */
  function showModal() {
    lastFocus = document.activeElement;
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
  }

  function closeModal() {
    searchToken++;
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (els.preview) els.preview.removeAttribute('src');
    if (lastFocus && lastFocus.focus) {
      try { lastFocus.focus(); } catch (e) {}
    }
  }

  function resetModal() {
    [els.picker, els.body, els.solveLoading, els.solveError, els.solveResult,
     els.tools, els.ocrLoading, els.ocrError, els.edit, els.searching,
     els.searchError, els.results, els.qlist].forEach(hide);
    els.warnings.innerHTML = '';
    els.qlist.innerHTML = '';
    els.results.innerHTML = '';
    els.solveResult.innerHTML = '';
    els.text.value = '';
    els.text.disabled = false;
    els.search.disabled = false;
    els.searchErrorText.textContent = '';
    els.solveErrorText.textContent = '';
    if (els.preview) els.preview.removeAttribute('src');
    bankSlot = null;
  }

  function openSolvingModal() {
    resetModal();
    if (els.title) els.title.textContent = t('snap.solve.title');
    if (els.sub) els.sub.textContent = t('snap.solve.subtitle');
    if (els.preview && currentDataUrl) {
      els.preview.src = currentDataUrl;
      show(els.previewWrap);
    }
    show(els.body);
    show(els.solve);
    showModal();
  }

  function openSolvedModal() {
    if (!currentDataUrl && !currentUploadId) return;
    resetModal();
    if (els.title) els.title.textContent = t('snap.solve.title');
    if (els.sub) els.sub.textContent = t('snap.solve.subtitle');
    if (els.preview && currentDataUrl) {
      els.preview.src = currentDataUrl;
      show(els.previewWrap);
    }
    show(els.body);
    show(els.solve);
    if (solveState === 'error' && lastSolveError) {
      showSolveError(lastSolveError, 'solve');
    } else if (lastSolve) {
      hide(els.solveLoading);
      hide(els.solveError);
      renderSolveResult(lastSolve);
      show(els.solveResult);
    } else {
      showSolveLoading('solve');
    }
    showModal();
  }

  function renderWarnings(codes) {
    els.warnings.innerHTML = '';
    var seen = {};
    (codes || []).forEach(function (code) {
      if (!code || seen[code]) return;
      var key = 'snap.warn.' + code;
      var msg = t(key);
      if (!msg || msg === key) return;
      seen[code] = true;
      els.warnings.appendChild(el('div', 'snap-warn', msg));
    });
  }

  function renderQuestionList() {
    els.qlist.innerHTML = '';
    if (questions.length <= 1) { hide(els.qlist); return; }
    show(els.qlist);
    els.qlist.appendChild(el('div', 'snap-qlist-title', t('snap.pickQuestion')));
    questions.forEach(function (q, index) {
      var btn = el('button', 'snap-qitem' + (index === selectedIndex ? ' active' : ''),
        (q.preview || q.text || '').replace(/\s+/g, ' ').slice(0, 120));
      btn.type = 'button';
      btn.addEventListener('click', function () {
        selectedIndex = index;
        els.text.value = q.text || '';
        Array.prototype.forEach.call(els.qlist.querySelectorAll('.snap-qitem'), function (n) {
          n.classList.remove('active');
        });
        btn.classList.add('active');
        els.text.focus();
      });
      els.qlist.appendChild(btn);
    });
  }

  function confirmSearch() {
    var text = (els.text.value || '').trim();
    if (!text) {
      renderWarnings(['empty_query']);
      els.text.focus();
      return;
    }
    var my = ++searchToken;
    lastSearchResult = null;
    hide(els.searchError); hide(els.results);
    show(els.searching);
    els.text.disabled = true;
    els.search.disabled = true;
    api('/api/snap/search', { question: text }).then(function (data) {
      if (my !== searchToken) return;
      hide(els.searching);
      els.text.disabled = false;
      els.search.disabled = false;
      bankMatch = data;
      lastSearchResult = data;
      renderBankMatch();
      renderResults(data);
      show(els.results);
      if (els.results.scrollIntoView) {
        els.results.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
      afterSearch(data, text);
    }).catch(function (err) {
      if (my !== searchToken) return;
      hide(els.searching);
      els.text.disabled = false;
      els.search.disabled = false;
      show(els.searchError);
      els.searchErrorText.textContent = errorText(err, 'snap.error.search_failed');
      if (err && err.message) els.searchErrorText.title = err.message;
    });
  }

  function statusMeta(rec) {
    var wrap = el('div', 'snap-meta');
    [rec.subject, rec.grade, rec.type, rec.difficulty].forEach(function (v) {
      if (v) wrap.appendChild(el('span', 'badge', v));
    });
    return wrap;
  }

  function answerSection(rec) {
    if (!rec.answer && !rec.explanation) return null;
    var detail = el('div', 'snap-detail hidden');
    if (rec.answer) {
      var a = el('div');
      a.appendChild(el('strong', null, t('snap.bankAnswer')));
      a.appendChild(document.createTextNode(clean(rec.answer)));
      detail.appendChild(a);
    }
    if (rec.explanation) {
      var e = el('div');
      e.appendChild(el('strong', null, t('snap.bankExplanation')));
      e.appendChild(document.createTextNode(clean(rec.explanation)));
      detail.appendChild(e);
    }
    return detail;
  }

  function actionBtn(label, cls, fn) {
    var b = el('button', cls, label);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }

  function renderRecordCard(container, rec, kind) {
    var card = el('div', 'snap-card');
    var head = el('div', 'snap-result-head');
    head.appendChild(el('h4', null, kind === 'original' ? t('snap.originalLabel') : t('snap.candidateLabel')));
    if (kind !== 'original' && rec.score != null) {
      head.appendChild(el('span', 'snap-score', t('snap.score', { score: Math.round(rec.score * 100) })));
    }
    card.appendChild(head);
    card.appendChild(el('div', 'snap-qtext', clean(rec.question || '')));
    card.appendChild(statusMeta(rec));
    var detail = answerSection(rec);
    if (detail) card.appendChild(detail);

    var actions = el('div', 'snap-actions');
    if (kind === 'candidate') {
      actions.appendChild(actionBtn(t('snap.useCandidate'), 'btn btn-primary btn-sm', function () {
        chooseCandidate(rec);
      }));
      actions.appendChild(actionBtn(t('snap.explain'), 'btn btn-ghost btn-sm', function () {
        explainRecord(rec, 'qbank_candidate');
      }));
    } else if (kind === 'chosen') {
      actions.appendChild(actionBtn(t('snap.explain'), 'btn btn-primary btn-sm', function () {
        explainRecord(rec, 'qbank_candidate');
      }));
    } else {
      actions.appendChild(actionBtn(t('snap.explain'), 'btn btn-primary btn-sm', function () {
        explainRecord(rec, 'qbank');
      }));
    }
    actions.appendChild(actionBtn(t('snap.goPractice'), 'btn btn-ghost btn-sm', function () {
      goPractice(rec);
    }));
    if (detail) {
      actions.appendChild(actionBtn(t('snap.viewAnswer'), 'btn btn-ghost btn-sm', function () {
        var hidden = detail.classList.toggle('hidden');
        this.textContent = hidden ? t('snap.viewAnswer') : t('snap.hideAnswer');
      }));
    }
    card.appendChild(actions);
    container.appendChild(card);
  }

  function renderUnmatchedCard(container, query) {
    var card = el('div', 'snap-card');
    card.appendChild(el('div', 'snap-qtext', clean(query.text || query.stem || '')));
    card.appendChild(el('p', 'snap-hint', t('snap.followUpHint')));
    var actions = el('div', 'snap-actions');
    actions.appendChild(actionBtn(t('snap.explainDeepSeek'), 'btn btn-primary btn-sm', function () {
      explainRecord({ question: query.text || query.stem || '', options: query.options || [] }, 'ocr');
    }));
    card.appendChild(actions);
    container.appendChild(card);
  }

  function renderSimilar(container, list) {
    if (!list || !list.length) return;
    var card = el('div', 'snap-card');
    card.appendChild(el('h4', null, t('snap.similar')));
    card.appendChild(el('p', 'snap-hint', t('snap.similarHint')));
    var box = el('div', 'snap-similar-list');
    list.forEach(function (rec) {
      var item = el('div', 'snap-similar');
      item.appendChild(el('div', 'snap-similar-q', clean(rec.question || '')));
      item.appendChild(el('div', 'snap-similar-meta',
        [rec.subject, t('snap.score', { score: Math.round((rec.score || 0) * 100) })]
          .filter(Boolean).join(' · ')));
      item.appendChild(actionBtn(t('snap.extendPractice'), 'btn btn-ghost btn-sm', function () {
        goPractice(rec);
      }));
      box.appendChild(item);
    });
    card.appendChild(box);
    container.appendChild(card);
  }

  function renderResults(data) {
    els.results.innerHTML = '';
    var head = el('div', 'snap-result-head');
    var status = data.status || 'not_found';
    head.appendChild(el('span', 'snap-status ' +
      (status === 'found' ? 'found' : (status === 'ambiguous' ? 'ambiguous' : 'notfound')),
      status === 'found' ? t('snap.found') : (status === 'ambiguous' ? t('snap.ambiguous') : t('snap.notFound'))));
    els.results.appendChild(head);

    if (data.warnings && data.warnings.length) renderWarnings(data.warnings);
    var query = data.query || {};

    if (status === 'found' && data.original) {
      renderRecordCard(els.results, data.original, 'original');
    } else if (status === 'ambiguous' && data.candidates && data.candidates.length) {
      data.candidates.forEach(function (rec) { renderRecordCard(els.results, rec, 'candidate'); });
    } else {
      renderUnmatchedCard(els.results, query);
      if (data.candidates && data.candidates.length) {
        data.candidates.forEach(function (rec) { renderRecordCard(els.results, rec, 'candidate'); });
      }
    }
    if (status !== 'found') renderSimilar(els.results, data.similar);
  }

  /* ---------- 聊天卡片與上下文 ---------- */
  function contextFromRecord(rec, source) {
    return {
      text: rec.question || '',
      options: rec.options || [],
      question_id: source === 'qbank' ? rec.id : null,
      candidate_id: source === 'qbank_candidate' ? rec.id : null,
      subject: rec.subject || '',
      source: source,
      bank_answer: rec.answer || '',
      bank_explanation: rec.explanation || '',
      is_original: source === 'qbank'
    };
  }

  function afterSearch(data, text) {
    var b = bridge();
    var query = data.query || { text: text };
    var ctx;
    if (data.status === 'found' && data.original) {
      ctx = contextFromRecord(data.original, 'qbank');
    } else {
      ctx = {
        text: query.text || query.stem || text,
        options: query.options || [],
        question_id: null,
        subject: '',
        source: 'ocr',
        bank_answer: '',
        bank_explanation: '',
        is_original: false
      };
    }
    if (b && b.setQuestionContext) b.setQuestionContext(ctx);
    appendChatCard(data.status === 'ambiguous' ? 'ambiguous'
      : (data.status === 'found' ? 'found' : 'unmatched'),
      data.status === 'found' && data.original ? data.original
        : { question: query.text || query.stem || text, options: query.options || [] },
      data);
  }

  function appendChatCard(kind, rec, data) {
    var b = bridge();
    if (!b || !b.chatLog) return;
    var wrap = el('div', 'msg msg-ai snap-msg');
    wrap.appendChild(el('span', 'msg-avatar', '✦'));
    var body = el('div', 'msg-body');
    var card = el('div', 'snap-card');

    var head = el('div', 'snap-result-head');
    var badge;
    if (kind === 'found') {
      badge = el('span', 'snap-source-badge bank', t('snap.sourceBank'));
      head.appendChild(el('h4', null, t('snap.found')));
    } else if (kind === 'candidate') {
      badge = el('span', 'snap-source-badge similar', t('snap.sourceSimilar'));
      head.appendChild(el('h4', null, t('snap.selected')));
    } else if (kind === 'ambiguous') {
      badge = el('span', 'snap-source-badge ai', t('snap.notBank'));
      head.appendChild(el('h4', null, t('snap.ambiguous')));
    } else {
      badge = el('span', 'snap-source-badge ai', t('snap.sourceAI'));
      head.appendChild(el('h4', null, t('snap.notFound')));
    }
    head.appendChild(badge);
    card.appendChild(head);
    card.appendChild(el('div', 'snap-qtext', clean(rec.question || '')));
    if (kind !== 'unmatched' && kind !== 'ambiguous') card.appendChild(statusMeta(rec));

    var detail = (kind === 'found' || kind === 'candidate') ? answerSection(rec) : null;
    if (detail) card.appendChild(detail);

    var actions = el('div', 'snap-actions');
    if (kind === 'found') {
      actions.appendChild(actionBtn(t('snap.explain'), 'btn btn-primary btn-sm', function () {
        explainRecord(rec, 'qbank');
      }));
      actions.appendChild(actionBtn(t('snap.goPractice'), 'btn btn-ghost btn-sm', function () {
        goPractice(rec);
      }));
    } else if (kind === 'candidate') {
      actions.appendChild(actionBtn(t('snap.explain'), 'btn btn-primary btn-sm', function () {
        explainRecord(rec, 'qbank_candidate');
      }));
      actions.appendChild(actionBtn(t('snap.goPractice'), 'btn btn-ghost btn-sm', function () {
        goPractice(rec);
      }));
    } else {
      var q = (data && data.query) || { text: rec.question || '', options: rec.options || [] };
      actions.appendChild(actionBtn(t('snap.explainDeepSeek'), 'btn btn-primary btn-sm', function () {
        explainRecord({ question: q.text || q.stem || rec.question || '', options: q.options || [] }, 'ocr');
      }));
    }
    if (detail) {
      actions.appendChild(actionBtn(t('snap.viewAnswer'), 'btn btn-ghost btn-sm', function () {
        var hidden = detail.classList.toggle('hidden');
        this.textContent = hidden ? t('snap.viewAnswer') : t('snap.hideAnswer');
      }));
    }
    card.appendChild(actions);
    card.appendChild(el('p', 'snap-hint', t('snap.followUpHint')));
    if (data && data.similar && data.similar.length) {
      var list = el('div', 'snap-similar-list');
      data.similar.forEach(function (sim) {
        var item = el('div', 'snap-similar');
        item.appendChild(el('div', 'snap-similar-q', clean(sim.question || '')));
        item.appendChild(el('div', 'snap-similar-meta',
          [sim.subject, t('snap.score', { score: Math.round((sim.score || 0) * 100) })]
            .filter(Boolean).join(' · ')));
        item.appendChild(actionBtn(t('snap.extendPractice'), 'btn btn-ghost btn-sm', function () {
          goPractice(sim);
        }));
        list.appendChild(item);
      });
      card.appendChild(list);
    }
    body.appendChild(card);
    wrap.appendChild(body);
    b.chatLog.appendChild(wrap);
    b.chatLog.scrollTop = b.chatLog.scrollHeight;
  }

  function chooseCandidate(rec) {
    var b = bridge();
    var ctx = contextFromRecord(rec, 'qbank_candidate');
    if (b && b.setQuestionContext) b.setQuestionContext(ctx);
    els.text.value = rec.question || els.text.value;
    els.results.innerHTML = '';
    var head = el('div', 'snap-result-head');
    head.appendChild(el('span', 'snap-status ambiguous', t('snap.selected')));
    els.results.appendChild(head);
    renderRecordCard(els.results, rec, 'chosen');
    appendChatCard('candidate', rec, { similar: [] });
  }

  function explainRecord(rec, source) {
    var b = bridge();
    if (!b || !b.send) return;
    var ctx = contextFromRecord(rec, source);
    if (b.setQuestionContext) b.setQuestionContext(ctx);
    var prompt = source === 'ocr' ? t('snap.askExplainUnmatched') : t('snap.askExplain');
    closeModal();
    b.send(prompt, { questionContext: ctx, explainMode: source });
  }

  function goPractice(rec) {
    document.dispatchEvent(new CustomEvent('junqiao:practice', { detail: rec }));
    closeModal();
  }

  /* ---------- 事件 ---------- */
  if (cameraInput) cameraInput.addEventListener('change', function () {
    var f = cameraInput.files && cameraInput.files[0];
    cameraInput.value = '';
    if (f) onFile(f);
  });
  if (galleryInput) galleryInput.addEventListener('change', function () {
    var f = galleryInput.files && galleryInput.files[0];
    galleryInput.value = '';
    if (f) onFile(f);
  });

  if (els.attachUpload) els.attachUpload.addEventListener('click', function () { startPipeline(); });
  if (els.attachRetry) els.attachRetry.addEventListener('click', function () {
    if (retryMode === 'ocr') runOcr(pipelineToken);
    else if (retryMode === 'solve') retrySolve();
    else startPipeline();
  });
  if (els.attachView) els.attachView.addEventListener('click', openSolvedModal);
  if (els.attachEdit) els.attachEdit.addEventListener('click', openOcrTools);
  if (els.attachManual) els.attachManual.addEventListener('click', openManualEditor);
  if (els.attachRemove) els.attachRemove.addEventListener('click', removeAttachment);
  if (els.attachChange) els.attachChange.addEventListener('click', function () { if (galleryInput) galleryInput.click(); });
  if (els.attachRetake) els.attachRetake.addEventListener('click', function () { if (cameraInput && canCamera) cameraInput.click(); });

  if (els.close) els.close.addEventListener('click', closeModal);
  if (els.cancel) els.cancel.addEventListener('click', closeModal);
  if (els.editCancel) els.editCancel.addEventListener('click', closeModal);
  if (els.change) els.change.addEventListener('click', function () { if (galleryInput) galleryInput.click(); });
  if (els.viewText) els.viewText.addEventListener('click', openOcrTools);
  if (els.solveViewText) els.solveViewText.addEventListener('click', openOcrTools);
  if (els.retrySolve) els.retrySolve.addEventListener('click', retrySolve);
  if (els.retryOcr) els.retryOcr.addEventListener('click', function () {
    if (!currentUploadId) { startPipeline(); return; }
    runOcr(pipelineToken);
  });
  if (els.manual) els.manual.addEventListener('click', openManualEditor);
  if (els.manualStart) els.manualStart.addEventListener('click', openManualEditor);
  if (els.backSolve) els.backSolve.addEventListener('click', function () {
    hide(els.tools);
    show(els.solve);
    if (els.solve && els.solve.scrollIntoView) {
      els.solve.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  });
  if (els.text) els.text.addEventListener('input', function () {
    if (ocrState === 'manual' || manualMode) manualDraft = els.text.value;
    else ocrDraft = els.text.value;
  });
  if (els.useOcr) els.useOcr.addEventListener('click', useRecognizedText);
  if (els.search) els.search.addEventListener('click', confirmSearch);
  if (els.retrySearch) els.retrySearch.addEventListener('click', confirmSearch);
  if (els.backEdit) els.backEdit.addEventListener('click', function () {
    hide(els.searchError); hide(els.results); show(els.edit); els.text.focus();
  });
  if (els.choose) els.choose.addEventListener('click', function () {
    closeModal();
    if (galleryInput) galleryInput.click();
  });

  Array.prototype.forEach.call(document.querySelectorAll('[data-snap-close]'), function (n) {
    n.addEventListener('click', closeModal);
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape' && modal.classList.contains('open')) closeModal();
  });

  // 上傳／解題期間不讓 Enter 或重複點擊送出聊天
  var chatForm = document.getElementById('chat-form');
  if (chatForm) {
    chatForm.addEventListener('submit', function (ev) {
      if (uploading || solving) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
      }
    }, true);
  }

  function removeAttachment() {
    clearPendingImage();
    resetAttachment(false);
    closeModal();
  }

  // 狀態：限制、OCR 是否可用、視覺模型是否設定、相機能力
  fetch('/api/snap/status', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) {
    if (!j || !j.ok || !j.data) return;
    var limits = j.data.limits || {};
    maxMB = Number(limits.max_image_mb || 8);
    if (els.hint) els.hint.textContent = t('upload.imageHint', { mb: maxMB });
    var ocr = j.data.ocr || {};
    ocrAvailable = !!(ocr.enabled && ocr.installed);
    var vision = j.data.vision || {};
    visionConfigured = !!vision.configured;
    if (els.firstRun) {
      if (!visionConfigured) {
        els.firstRun.textContent = t('snap.solve.notConfiguredShort');
        els.firstRun.classList.add('snap-warn');
      } else if (!ocrAvailable) {
        els.firstRun.textContent = t('upload.ocrUnavailableHint');
        els.firstRun.classList.add('snap-warn');
      }
    }
    if (els.attachRetake) {
      if (canCamera) show(els.attachRetake); else hide(els.attachRetake);
    }
  }).catch(function () {});
})();
