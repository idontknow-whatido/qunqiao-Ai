/* ============================================================
   辨識手寫數字
   選圖／拍照 → 原圖上框選單一數字 → 裁切預覽 → POST /api/digits/predict
   → 顯示模型實際預測 → 確認／修改／重新框選
   依賴：i18n-digit.js、app.js 的 toast（若存在）
   ============================================================ */
(function () {
  'use strict';

  var $ = function (s, c) { return (c || document).querySelector(s); };
  var modal = $('#digit-modal');
  if (!modal) return;

  var t = function (key, vars) { return window.t ? window.t(key, vars) : key; };
  var MAX_MB = 8;
  var MIN_CROP = 0.04;

  var els = {
    modal: modal,
    close: $('#digit-close'),
    picker: $('#digit-picker'),
    take: $('#digit-take'),
    gallery: $('#digit-gallery'),
    cameraInput: $('#digit-camera-input'),
    fileInput: $('#digit-file-input'),
    crop: $('#digit-crop'),
    wrap: $('#digit-image-wrap'),
    original: $('#digit-original'),
    box: $('#digit-crop-box'),
    preview: $('#digit-crop-preview'),
    predict: $('#digit-predict'),
    reselect: $('#digit-reselect'),
    change: $('#digit-change'),
    loading: $('#digit-loading'),
    error: $('#digit-error'),
    errorText: $('#digit-error-text'),
    retry: $('#digit-retry'),
    result: $('#digit-result'),
    prediction: $('#digit-prediction'),
    confidence: $('#digit-confidence'),
    correct: $('#digit-correct'),
    correctSelect: $('#digit-correct-select'),
    correctApply: $('#digit-correct-apply'),
    confirm: $('#digit-confirm'),
    modify: $('#digit-modify'),
    recrop: $('#digit-recrop'),
    menuItem: $('#img-menu-digit'),
    snapStart: $('#snap-digit-start')
  };

  var state = {
    dataUrl: '',
    crop: { x: 0.25, y: 0.12, w: 0.5, h: 0.76 },
    natural: null,
    imageReady: false,
    busy: false,
    result: null,
    corrected: null,
    request: 0,
    controller: null,
    lastFocus: null
  };
  var drag = null;
  var previewFrame = 0;

  function show(node) { if (node) node.classList.remove('hidden'); }
  function hide(node) { if (node) node.classList.add('hidden'); }
  function setText(node, text) { if (node) node.textContent = text; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function notify(msg) {
    var toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(notify.timer);
    notify.timer = setTimeout(function () { toast.classList.remove('show'); }, 3200);
  }

  function closeImageMenu() {
    var menu = $('#img-menu');
    var btn = $('#image-btn');
    if (menu) menu.classList.add('hidden');
    if (btn) btn.setAttribute('aria-expanded', 'false');
  }

  function closeSnapModal() {
    var snap = $('#snap-modal');
    if (snap && snap.classList.contains('open')) {
      var close = $('#snap-close');
      if (close) close.click();
    }
  }

  function resetCrop() {
    var nw = state.natural ? state.natural.w : 1;
    var nh = state.natural ? state.natural.h : 1;
    var side = Math.min(nw, nh) * 0.62;
    var w = side / nw;
    var h = side / nh;
    state.crop = { x: (1 - w) / 2, y: (1 - h) / 2, w: w, h: h };
    renderCrop();
  }

  function renderCrop() {
    if (!els.box) return;
    var c = state.crop;
    els.box.style.left = (c.x * 100) + '%';
    els.box.style.top = (c.y * 100) + '%';
    els.box.style.width = (c.w * 100) + '%';
    els.box.style.height = (c.h * 100) + '%';
    if (previewFrame) cancelAnimationFrame(previewFrame);
    previewFrame = requestAnimationFrame(function () {
      previewFrame = 0;
      renderPreview();
    });
  }

  function cropPixels(scale) {
    var nw = state.natural ? state.natural.w : 0;
    var nh = state.natural ? state.natural.h : 0;
    if (!nw || !nh) return null;
    var c = state.crop;
    var sx = clamp(Math.round(c.x * nw), 0, Math.max(0, nw - 1));
    var sy = clamp(Math.round(c.y * nh), 0, Math.max(0, nh - 1));
    var sw = clamp(Math.round(c.w * nw), 1, nw - sx);
    var sh = clamp(Math.round(c.h * nh), 1, nh - sy);
    return { sx: sx, sy: sy, sw: sw, sh: sh, scale: scale };
  }

  function renderPreview() {
    if (!state.imageReady || !els.preview) return;
    var box = cropPixels(240);
    if (!box) return;
    var canvas = document.createElement('canvas');
    canvas.width = box.scale;
    canvas.height = box.scale;
    var ctx = canvas.getContext('2d');
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = true;
    try {
      ctx.drawImage(els.original, box.sx, box.sy, box.sw, box.sh, 0, 0, canvas.width, canvas.height);
      els.preview.src = canvas.toDataURL('image/png');
    } catch (e) {
      els.preview.removeAttribute('src');
    }
  }

  function currentCropDataUrl() {
    if (!state.imageReady) return '';
    var box = cropPixels(320);
    if (!box) return '';
    var canvas = document.createElement('canvas');
    canvas.width = box.scale;
    canvas.height = box.scale;
    var ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(els.original, box.sx, box.sy, box.sw, box.sh, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/png');
  }

  function setBusy(on) {
    state.busy = !!on;
    if (els.predict) els.predict.disabled = !!on;
    if (els.reselect) els.reselect.disabled = !!on;
    if (els.change) els.change.disabled = !!on;
    if (els.predict) els.predict.textContent = t(on ? 'digit.recognizing' : 'digit.predict');
  }

  function showError(message) {
    hide(els.loading);
    setText(els.errorText, message);
    show(els.error);
  }

  function clearError() {
    hide(els.error);
    setText(els.errorText, '');
  }

  function showPicker() {
    if (state.controller) {
      try { state.controller.abort(); } catch (e) {}
      state.controller = null;
    }
    state.request++;
    state.dataUrl = '';
    state.natural = null;
    state.imageReady = false;
    state.result = null;
    state.corrected = null;
    if (els.original) els.original.removeAttribute('src');
    if (els.preview) els.preview.removeAttribute('src');
    if (els.cameraInput) els.cameraInput.value = '';
    if (els.fileInput) els.fileInput.value = '';
    setBusy(false);
    clearError();
    hide(els.crop);
    hide(els.result);
    hide(els.loading);
    hide(els.correct);
    show(els.picker);
  }

  function showCrop(dataUrl) {
    state.dataUrl = dataUrl;
    state.natural = null;
    state.imageReady = false;
    state.result = null;
    state.corrected = null;
    setBusy(false);
    clearError();
    hide(els.picker);
    hide(els.result);
    hide(els.loading);
    hide(els.correct);
    show(els.crop);
    if (!els.original) return;

    var loaded = function () {
      if (!els.original.naturalWidth || !els.original.naturalHeight) {
        showError(t('digit.error.invalid_image'));
        return;
      }
      state.natural = { w: els.original.naturalWidth, h: els.original.naturalHeight };
      state.imageReady = true;
      resetCrop();
    };
    els.original.onload = loaded;
    els.original.onerror = function () {
      showError(t('digit.error.invalid_image'));
    };
    els.original.src = dataUrl;
    if (els.original.complete && els.original.naturalWidth) {
      // 某些快取情況不會再觸發 onload。
      setTimeout(loaded, 0);
    }
  }

  function chooseFile(file) {
    if (!file) return;
    var type = (file.type || '').toLowerCase();
    if (type && ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'].indexOf(type) < 0) {
      notify(t('digit.error.invalid_image'));
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      notify(t('digit.error.image_too_large', { mb: MAX_MB }));
      return;
    }
    var reader = new FileReader();
    reader.onload = function () {
      if (typeof reader.result === 'string' && reader.result.indexOf('data:image/') === 0) {
        showCrop(reader.result);
      } else {
        notify(t('digit.error.invalid_image'));
      }
    };
    reader.onerror = function () { notify(t('digit.error.invalid_image')); };
    reader.readAsDataURL(file);
  }

  function errorMessage(err) {
    var code = err && err.code ? err.code : '';
    var key = 'digit.error.' + code;
    var msg = code ? t(key, { mb: MAX_MB }) : key;
    if (!code || msg === key) {
      if (err && err.message) return t('digit.error.generic', { message: err.message });
      return t('digit.error.network');
    }
    return msg;
  }

  function renderResult(result) {
    state.result = result;
    state.corrected = null;
    var label = String(result.prediction);
    setText(els.prediction, label);
    if (els.confidence) {
      var pct = Math.round((Number(result.confidence) || 0) * 1000) / 10;
      els.confidence.textContent = t('digit.confidenceFmt', {
        pct: pct,
        model: result.model || ''
      });
    }
    hide(els.correct);
    if (els.correctSelect) els.correctSelect.value = label;
    show(els.result);
    if (els.result && els.result.scrollIntoView) {
      try { els.result.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (e) {}
    }
  }

  function predict() {
    if (state.busy || !state.imageReady) return;
    if (!state.crop || state.crop.w < MIN_CROP || state.crop.h < MIN_CROP) {
      showError(t('digit.error.no_digit'));
      return;
    }
    var image = currentCropDataUrl();
    if (!image) {
      showError(t('digit.error.invalid_image'));
      return;
    }
    clearError();
    hide(els.result);
    hide(els.correct);
    setBusy(true);
    show(els.loading);
    var requestId = ++state.request;
    if (state.controller) {
      try { state.controller.abort(); } catch (e) {}
    }
    var controller = ('AbortController' in window) ? new AbortController() : null;
    state.controller = controller;

    fetch('/api/digits/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: image }),
      signal: controller ? controller.signal : undefined
    }).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok || !data || data.ok === false) {
          var err = new Error((data && data.error) || t('digit.error.network'));
          err.code = data && data.code;
          err.status = res.status;
          throw err;
        }
        return data.data;
      });
    }).then(function (data) {
      if (requestId !== state.request) return;
      hide(els.loading);
      setBusy(false);
      renderResult(data || {});
    }).catch(function (err) {
      if (requestId !== state.request) return;
      if (err && err.name === 'AbortError') return;
      hide(els.loading);
      setBusy(false);
      showError(errorMessage(err));
    });
  }

  function applyCorrection() {
    if (!els.correctSelect) return;
    var value = parseInt(els.correctSelect.value, 10);
    if (!(value >= 0 && value <= 9)) return;
    state.corrected = value;
    setText(els.prediction, String(value));
    if (els.confidence) {
      els.confidence.textContent = t('digit.correctedFmt', { n: value });
    }
    hide(els.correct);
  }

  function openModal() {
    closeImageMenu();
    closeSnapModal();
    state.lastFocus = document.activeElement;
    showPicker();
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    setTimeout(function () {
      if (els.take) els.take.focus();
    }, 40);
  }

  function closeModal() {
    if (state.controller) {
      try { state.controller.abort(); } catch (e) {}
      state.controller = null;
    }
    state.request++;
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (state.lastFocus && state.lastFocus.focus) {
      try { state.lastFocus.focus(); } catch (e) {}
    }
  }

  /* ---------- 框選拖曳 ---------- */
  function eventPoint(ev) {
    var rect = els.wrap.getBoundingClientRect();
    return {
      x: clamp((ev.clientX - rect.left) / rect.width, 0, 1),
      y: clamp((ev.clientY - rect.top) / rect.height, 0, 1),
      rect: rect
    };
  }

  function onPointerDown(ev) {
    if (!state.imageReady || state.busy) return;
    var point = eventPoint(ev);
    var handle = ev.target && ev.target.getAttribute ? ev.target.getAttribute('data-handle') : '';
    var boxRect = els.box.getBoundingClientRect();
    var inside = ev.clientX >= boxRect.left && ev.clientX <= boxRect.right &&
      ev.clientY >= boxRect.top && ev.clientY <= boxRect.bottom;
    var base = { x: state.crop.x, y: state.crop.y, w: state.crop.w, h: state.crop.h };
    if (!handle && !inside) {
      drag = {
        mode: 'new', startX: point.x, startY: point.y,
        minX: 12 / Math.max(1, point.rect.width),
        minY: 12 / Math.max(1, point.rect.height)
      };
      state.crop = { x: point.x, y: point.y, w: 0, h: 0 };
      renderCrop();
    } else {
      drag = {
        mode: handle ? 'resize-' + handle : 'move',
        startX: point.x, startY: point.y, base: base,
        minX: 12 / Math.max(1, point.rect.width),
        minY: 12 / Math.max(1, point.rect.height)
      };
    }
    try { els.wrap.setPointerCapture(ev.pointerId); } catch (e) {}
    ev.preventDefault();
    ev.stopPropagation();
  }

  function onPointerMove(ev) {
    if (!drag) return;
    var point = eventPoint(ev);
    var dx = point.x - drag.startX;
    var dy = point.y - drag.startY;
    if (drag.mode === 'new') {
      state.crop = {
        x: Math.min(drag.startX, point.x),
        y: Math.min(drag.startY, point.y),
        w: Math.abs(point.x - drag.startX),
        h: Math.abs(point.y - drag.startY)
      };
    } else if (drag.mode === 'move') {
      state.crop = {
        x: clamp(drag.base.x + dx, 0, 1 - drag.base.w),
        y: clamp(drag.base.y + dy, 0, 1 - drag.base.h),
        w: drag.base.w,
        h: drag.base.h
      };
    } else {
      var left = drag.base.x;
      var top = drag.base.y;
      var right = drag.base.x + drag.base.w;
      var bottom = drag.base.y + drag.base.h;
      var dir = drag.mode.slice('resize-'.length);
      if (dir.indexOf('w') >= 0) left = clamp(drag.base.x + dx, 0, right - drag.minX);
      if (dir.indexOf('e') >= 0) right = clamp(right + dx, left + drag.minX, 1);
      if (dir.indexOf('n') >= 0) top = clamp(drag.base.y + dy, 0, bottom - drag.minY);
      if (dir.indexOf('s') >= 0) bottom = clamp(bottom + dy, top + drag.minY, 1);
      state.crop = { x: left, y: top, w: right - left, h: bottom - top };
    }
    renderCrop();
    ev.preventDefault();
  }

  function onPointerUp(ev) {
    if (!drag) return;
    if (drag.mode === 'new') {
      if (state.crop.w < drag.minX || state.crop.h < drag.minY) {
        resetCrop();
      } else {
        state.crop = {
          x: clamp(state.crop.x, 0, 1 - state.crop.w),
          y: clamp(state.crop.y, 0, 1 - state.crop.h),
          w: state.crop.w,
          h: state.crop.h
        };
        renderCrop();
      }
    }
    drag = null;
    try { els.wrap.releasePointerCapture(ev.pointerId); } catch (e) {}
    ev.preventDefault();
  }

  /* ---------- 事件綁定 ---------- */
  if (els.take && els.cameraInput) {
    els.take.addEventListener('click', function () {
      els.cameraInput.value = '';
      els.cameraInput.click();
    });
  }
  if (els.gallery && els.fileInput) {
    els.gallery.addEventListener('click', function () {
      els.fileInput.value = '';
      els.fileInput.click();
    });
  }
  if (els.cameraInput) {
    els.cameraInput.addEventListener('change', function () {
      chooseFile(els.cameraInput.files && els.cameraInput.files[0]);
    });
  }
  if (els.fileInput) {
    els.fileInput.addEventListener('change', function () {
      chooseFile(els.fileInput.files && els.fileInput.files[0]);
    });
  }
  if (els.wrap) {
    els.wrap.addEventListener('pointerdown', onPointerDown);
    els.wrap.addEventListener('pointermove', onPointerMove);
    els.wrap.addEventListener('pointerup', onPointerUp);
    els.wrap.addEventListener('pointercancel', onPointerUp);
  }
  if (els.predict) els.predict.addEventListener('click', predict);
  if (els.retry) els.retry.addEventListener('click', predict);
  if (els.reselect) {
    els.reselect.addEventListener('click', function () {
      if (!state.imageReady) return;
      resetCrop();
      clearError();
    });
  }
  if (els.change) els.change.addEventListener('click', showPicker);
  if (els.modify) {
    els.modify.addEventListener('click', function () {
      if (!state.result) return;
      show(els.correct);
      if (els.correctSelect) {
        els.correctSelect.value = String(state.corrected != null ? state.corrected : state.result.prediction);
        els.correctSelect.focus();
      }
    });
  }
  if (els.correctApply) els.correctApply.addEventListener('click', applyCorrection);
  if (els.confirm) {
    els.confirm.addEventListener('click', function () {
      if (!state.result) return;
      var value = state.corrected != null ? state.corrected : state.result.prediction;
      notify(t('digit.confirmedFmt', { n: value }));
      closeModal();
    });
  }
  if (els.recrop) {
    els.recrop.addEventListener('click', function () {
      hide(els.result);
      hide(els.correct);
      clearError();
      show(els.crop);
      setBusy(false);
      if (els.predict) els.predict.focus();
    });
  }
  if (els.close) els.close.addEventListener('click', closeModal);
  var backdrop = modal.querySelector('[data-digit-close]');
  if (backdrop) backdrop.addEventListener('click', closeModal);
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape' && modal.classList.contains('open')) closeModal();
  });
  window.addEventListener('resize', function () {
    if (state.imageReady) renderCrop();
  });

  if (els.menuItem) els.menuItem.addEventListener('click', openModal);
  if (els.snapStart) {
    els.snapStart.addEventListener('click', function () {
      closeSnapModal();
      openModal();
    });
  }

  // 0–9 修正選單
  if (els.correctSelect) {
    for (var i = 0; i <= 9; i++) {
      var opt = document.createElement('option');
      opt.value = String(i);
      opt.textContent = String(i);
      els.correctSelect.appendChild(opt);
    }
  }

  window.JunqiaoDigit = {
    open: openModal,
    close: closeModal
  };
})();
