/* ============================================================
   文件閱讀：匯入 PDF／Word／PowerPoint／Excel、彩色標註、下載與追問
   ============================================================ */
(function () {
  'use strict';

  const docBtn = document.getElementById('doc-btn');
  if (!docBtn) return;

  const $ = (s, c) => (c || document).querySelector(s);
  const $$ = (s, c) => Array.from((c || document).querySelectorAll(s));
  const CONV_KEY = 'junqiao-doc-conv';
  const MAX_MB = 30;

  const state = {
    doc: null,
    analysis: null,
    selected: null,
    activeLabel: '',
    busy: false,
  };

  function t(key, vars) {
    return window.t ? window.t(key, vars) : key;
  }

  function conversationId() {
    let value = '';
    try {
      value = sessionStorage.getItem(CONV_KEY) || '';
      if (!value) {
        const rand = (window.crypto && crypto.randomUUID)
          ? crypto.randomUUID().replace(/-/g, '')
          : String(Date.now()) + String(Math.random()).slice(2, 10);
        value = 'conv_' + rand;
        sessionStorage.setItem(CONV_KEY, value);
      }
    } catch (e) {
      value = 'conv_fallback00000000';
    }
    return value;
  }

  function modeName(mode) {
    return t('doc.mode.' + mode) || mode || '';
  }

  function modeOptions(meta) {
    const ext = (meta && meta.ext) || '';
    if (ext === 'xlsx') return ['spreadsheet'];
    if (ext === 'pptx') return ['slides'];
    if (ext === 'docx') return ['paper', 'article'];
    return ['paper', 'slides', 'article'];
  }

  function modeSelectOptions(select, meta, value) {
    if (!select) return;
    select.innerHTML = '';
    const modes = modeOptions(meta);
    modes.forEach((m) => {
      const option = document.createElement('option');
      option.value = m;
      option.textContent = modeName(m);
      select.appendChild(option);
    });
    const chosen = modes.indexOf(value) >= 0 ? value : modes[0];
    select.value = chosen;
    select.disabled = !meta || state.busy;
  }

  function apiUrl(path) {
    const sep = path.indexOf('?') >= 0 ? '&' : '?';
    return path + sep + 'conversation_id=' + encodeURIComponent(conversationId());
  }

  async function requestJSON(url, options) {
    const res = await fetch(url, options);
    let body = null;
    try {
      body = await res.json();
    } catch (e) {
      throw new Error(t('common.unknownError'));
    }
    if (!res.ok || !body || !body.ok) {
      throw new Error((body && body.error) || t('common.unknownError'));
    }
    return body.data;
  }

  function toastError(message) {
    if (window.JunqiaoChat && window.JunqiaoChat.toast) window.JunqiaoChat.toast(message);
  }

  function setDocBusy(on) {
    if (window.JunqiaoUI && window.JunqiaoUI.busy) {
      window.JunqiaoUI.busy(on, t('doc.analyzing'));
    }
  }

  /* ------------------------------------------------------------ dock */
  const dock = $('#doc-dock');
  const dockName = $('#doc-dock-name');
  const dockStatus = $('#doc-dock-status');
  const dockMode = $('#doc-dock-mode');
  const dockOpen = $('#doc-dock-open');
  const dockRemove = $('#doc-dock-remove');

  function setDockStatus(text, kind) {
    if (!dockStatus) return;
    dockStatus.textContent = text || '';
    dockStatus.className = 'doc-dock-status' + (kind ? ' doc-' + kind : '');
  }

  function showDock(meta) {
    if (!dock) return;
    dock.classList.remove('hidden');
    if (dockName) dockName.textContent = meta.filename || '';
    modeSelectOptions(dockMode, meta, meta.mode || meta.auto_mode);
    if (meta.status === 'error') {
      setDockStatus(t('doc.failed'), 'error');
    } else if (meta.status === 'ready') {
      setDockStatus(t('doc.statusReadyFmt', { mode: modeName(meta.mode) }), 'ready');
    } else if (meta.status === 'uploading') {
      setDockStatus(t('doc.uploading'), 'busy');
    } else {
      setDockStatus(state.busy ? t('doc.analyzing') : t('doc.uploading'), 'busy');
    }
    if (dockOpen) dockOpen.disabled = !state.analysis;
    if (dockRemove) dockRemove.disabled = state.busy;
    dock.classList.toggle('busy', state.busy);
  }

  function hideDock() {
    if (dock) dock.classList.add('hidden');
  }

  /* ------------------------------------------------------------ modal */
  const modal = $('#doc-modal');
  const modalFilename = $('#doc-modal-filename');
  const modalStatus = $('#doc-modal-status');
  const viewer = $('#doc-viewer');
  const legendBox = $('#doc-legend');
  const sectionsBox = $('#doc-sections');
  const unitsBox = $('#doc-units');
  const warningBox = $('#doc-warning');
  const selectionBar = $('#doc-selection');
  const selectionLabel = $('#doc-selection-label');
  const selectionBody = $('#doc-selection-body');
  const modeSelect = $('#doc-mode');
  const downloadPdf = $('#doc-download-pdf');
  const downloadDocx = $('#doc-download-docx');
  const downloadOriginal = $('#doc-download-original');
  const exportAnalysisBtn = $('#doc-export-analysis');
  const retryBtn = $('#doc-retry');

  function openModal() {
    if (!modal) return;
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    renderAll();
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
  }

  function isModalOpen() {
    return !!(modal && modal.classList.contains('open'));
  }

  /* ------------------------------------------------------------ upload */
  const docInput = $('#doc-input');

  docBtn.addEventListener('click', () => {
    if (state.busy) return;
    if (state.doc) {
      if (!confirm(t('doc.replaceConfirm'))) return;
    }
    docInput.value = '';
    docInput.click();
  });

  docInput.addEventListener('change', () => {
    const file = docInput.files && docInput.files[0];
    if (!file) return;
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    if (['pdf', 'docx', 'pptx', 'xlsx'].indexOf(ext) < 0) {
      toastError(t('doc.unsupported'));
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      toastError(t('doc.tooLarge', { mb: MAX_MB }));
      return;
    }
    upload(file);
  });

  async function upload(file) {
    const oldDocId = state.doc && state.doc.doc_id;
    state.busy = true;
    setDocBusy(true);
    state.selected = null;
    hideSelection(true);
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    showDock({ filename: file.name, ext: ext, status: 'uploading', mode: '', auto_mode: '' });
    setDockStatus(t('doc.analyzing'), 'busy');

    const form = new FormData();
    form.append('file', file);
    form.append('conversation_id', conversationId());
    try {
      const data = await requestJSON('/api/doc/upload', { method: 'POST', body: form });
      state.doc = data.doc;
      state.analysis = data.analysis || null;
      if (oldDocId && oldDocId !== data.doc.doc_id) {
        fetch('/api/doc/' + encodeURIComponent(oldDocId) + '/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ conversation_id: conversationId() }),
        }).catch(() => {});
      }
      state.busy = false;
      setDocBusy(false);
      showDock(state.doc);
      if (state.analysis) {
        showModalStatus();
        openModal();
      } else {
        showModalStatus();
        openModal();
        toastError(state.doc.error || t('doc.uploadFailed'));
      }
    } catch (error) {
      state.busy = false;
      setDocBusy(false);
      toastError((error && error.message) || t('doc.uploadFailed'));
      if (state.doc) {
        showDock(state.doc);
      } else {
        hideDock();
      }
    }
  }

  /* ------------------------------------------------------------ selection */
  function hideSelection(clear) {
    if (selectionBar) selectionBar.classList.add('hidden');
    if (clear) {
      state.selected = null;
      $$('.doc-unit.active, .doc-hl.active').forEach((el) => el.classList.remove('active'));
      if (selectionLabel) selectionLabel.textContent = '';
      if (selectionBody) selectionBody.textContent = '';
    }
  }

  function showSelection() {
    if (!state.selected || !selectionBar) {
      hideSelection(false);
      return;
    }
    selectionBar.classList.remove('hidden');
    if (selectionLabel) {
      selectionLabel.textContent = t('doc.selectionLabel') +
        (state.selected.label ? ' · ' + state.selected.label : '');
    }
    if (selectionBody) {
      const text = state.selected.text || '';
      selectionBody.textContent = text.length > 260 ? text.slice(0, 260) + '…' : text;
    }
  }

  function selectUnit(unit) {
    if (!unit) return;
    state.selected = {
      text: unit.text || '',
      label: (unit.labels || [unit.label || '']).join(' / '),
      location: unit.location || {},
      unit_id: unit.id || '',
      kind: unit.kind || 'sentence',
      label_raw: unit.label || '',
    };
    $$('.doc-unit.active, .doc-hl.active, .doc-slide-item.active').forEach((el) => el.classList.remove('active'));
    $$('[data-unit-id="' + String(state.selected.unit_id).replace(/"/g, '\\"') + '"]').forEach((el) => {
      if (el.classList.contains('doc-unit') || el.classList.contains('doc-hl') ||
          el.classList.contains('doc-slide-item')) el.classList.add('active');
    });
    showSelection();
  }

  function selectCustom(selection) {
    state.selected = selection || null;
    hideSelection(false);
    if (state.selected) showSelection();
  }

  function promptForSelection(selection, customPrompt) {
    if (!selection) return;
    state.selected = selection;
    const label = selection.label_raw || selection.label || '';
    let prompt = customPrompt;
    if (!prompt) {
      if (selection.location && selection.location.sheet && selection.location.cell) {
        prompt = t('doc.cellPrompt', {
          sheet: selection.location.sheet,
          cell: selection.location.cell,
          text: (selection.text || '').slice(0, 160),
        });
      } else if (/圖說|figure|caption/i.test(label) || selection.kind === 'figure') {
        prompt = t('doc.figurePrompt', { text: (selection.text || '').slice(0, 200) });
      } else {
        prompt = t('doc.askPrompt', { text: (selection.text || '').slice(0, 220) });
      }
    }
    if (window.JunqiaoChat && window.JunqiaoChat.send) {
      closeModal();
      window.JunqiaoChat.send(prompt);
      hideSelection(true);
    }
  }

  const selectionAsk = $('#doc-selection-ask');
  const selectionClear = $('#doc-selection-clear');
  if (selectionAsk) selectionAsk.addEventListener('click', () => promptForSelection(state.selected));
  if (selectionClear) selectionClear.addEventListener('click', () => hideSelection(true));

  /* ------------------------------------------------------------ mode / remove / download */
  async function changeMode(mode) {
    if (!state.doc || !mode || state.busy) return;
    state.busy = true;
    setDocBusy(true);
    setDockStatus(t('doc.analyzing'), 'busy');
    try {
      const data = await requestJSON(apiUrl('/api/doc/' + encodeURIComponent(state.doc.doc_id) + '/mode'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: mode, conversation_id: conversationId() }),
      });
      state.doc = data.doc;
      state.analysis = data.analysis;
      state.selected = null;
      hideSelection(true);
      state.busy = false;
      setDocBusy(false);
      showDock(state.doc);
      renderAll();
    } catch (error) {
      state.busy = false;
      setDocBusy(false);
      toastError((error && error.message) || t('doc.modeFailed'));
      if (dockMode) dockMode.value = state.doc.mode || '';
      if (modeSelect) modeSelect.value = state.doc.mode || '';
      showDock(state.doc);
    }
  }

  if (dockMode) dockMode.addEventListener('change', () => changeMode(dockMode.value));
  if (modeSelect) modeSelect.addEventListener('change', () => changeMode(modeSelect.value));

  async function removeDoc() {
    if (!state.doc) return;
    if (!confirm(t('doc.removeConfirm'))) return;
    const docId = state.doc.doc_id;
    try {
      await requestJSON('/api/doc/' + encodeURIComponent(docId) + '/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ conversation_id: conversationId() }),
      });
      state.doc = null;
      state.analysis = null;
      state.selected = null;
      hideSelection(true);
      hideDock();
      closeModal();
      renderAll();
    } catch (error) {
      toastError((error && error.message) || t('doc.deleteFailed'));
    }
  }
  if (dockRemove) dockRemove.addEventListener('click', removeDoc);

  function download(fmt) {
    if (!state.doc) return;
    const url = apiUrl('/api/doc/' + encodeURIComponent(state.doc.doc_id) + '/download/' + fmt);
    window.location.href = url;
  }
  if (downloadPdf) downloadPdf.addEventListener('click', () => download('pdf'));
  if (downloadDocx) downloadDocx.addEventListener('click', () => download('docx'));
  if (downloadOriginal) downloadOriginal.addEventListener('click', () => download('original'));

  function exportMessage(messageId) {
    if (!messageId) return;
    const url = apiUrl('/api/export/message/' + encodeURIComponent(messageId));
    window.location.href = url;
  }
  if (exportAnalysisBtn) {
    exportAnalysisBtn.addEventListener('click', () => {
      if (state.analysis && state.analysis.message_id) exportMessage(state.analysis.message_id);
    });
  }

  async function retryAnalysis() {
    if (!state.doc || state.busy) return;
    state.busy = true;
    setDocBusy(true);
    setDockStatus(t('doc.analyzing'), 'busy');
    try {
      const data = await requestJSON(apiUrl('/api/doc/' + encodeURIComponent(state.doc.doc_id) + '/retry'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ conversation_id: conversationId() }),
      });
      state.doc = data.doc;
      state.analysis = data.analysis;
      state.busy = false;
      setDocBusy(false);
      showDock(state.doc);
      renderAll();
    } catch (error) {
      state.busy = false;
      setDocBusy(false);
      toastError((error && error.message) || t('doc.uploadFailed'));
      showDock(state.doc);
    }
  }
  if (retryBtn) retryBtn.addEventListener('click', retryAnalysis);

  if (dockOpen) dockOpen.addEventListener('click', openModal);
  const closeBtn = $('#doc-close');
  if (closeBtn) closeBtn.addEventListener('click', closeModal);
  $$('[data-doc-close]').forEach((el) => el.addEventListener('click', closeModal));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && isModalOpen()) closeModal();
  });

  /* ------------------------------------------------------------ render helpers */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function labelText(unit) {
    const labels = unit.labels || [unit.label || ''];
    return labels.map((lab) => (lab === '其他' ? t('doc.other') : lab)).join(' · ');
  }

  function sectionKindName(kind) {
    if (!kind) return '';
    const key = 'doc.section.' + kind;
    const value = t(key);
    return value === key ? kind : value;
  }

  function unitLocation(unit) {
    const loc = unit.location || {};
    if (loc.page) return t('doc.pageFmt', { n: loc.page });
    if (loc.paragraph_number) return t('doc.paragraphFmt', { n: loc.paragraph_number });
    if (loc.slide) return t('doc.slideFmt', { n: loc.slide });
    if (loc.sheet) return t('doc.sheetFmt', { n: loc.sheet }) + (loc.range ? ' · ' + loc.range : '');
    return unit.section_label || '';
  }

  function showModalStatus() {
    const a = state.analysis;
    if (!modalStatus) return;
    if (!state.doc) {
      modalStatus.textContent = '';
      return;
    }
    if (state.busy) {
      modalStatus.textContent = t('doc.analyzing');
      modalStatus.className = 'doc-status-pill busy';
      return;
    }
    if (!a) {
      modalStatus.textContent = t('doc.failed');
      modalStatus.className = 'doc-status-pill error';
      return;
    }
    const count = (a.units || []).filter((u) => (u.labels || [u.label]).some((x) => x !== '其他')).length;
    const fig = (a.figures || []).filter((f) => f.kind === 'figure').length;
    modalStatus.textContent = modeName(a.mode) + ' · ' + t('doc.analysisStats', { n: count, fig: fig });
    modalStatus.className = 'doc-status-pill ready';
  }

  function renderAll() {
    if (!state.doc) {
      if (viewer) viewer.innerHTML = '';
      if (viewer) viewer.appendChild(el('div', 'doc-empty', t('doc.empty')));
      if (legendBox) legendBox.innerHTML = '';
      if (sectionsBox) sectionsBox.innerHTML = '';
      if (unitsBox) unitsBox.innerHTML = '';
      if (warningBox) warningBox.classList.add('hidden');
      [downloadPdf, downloadDocx, retryBtn, exportAnalysisBtn].forEach((b) => b && b.classList.add('hidden'));
      if (downloadOriginal) downloadOriginal.classList.add('hidden');
      return;
    }
    if (modalFilename) {
      const meta = state.doc;
      modalFilename.textContent = (meta.filename || '') +
        (state.analysis ? ' · ' + modeName(state.analysis.mode) : '');
    }
    modeSelectOptions(modeSelect, state.doc, state.doc.mode || state.doc.auto_mode);
    if (dockMode) modeSelectOptions(dockMode, state.doc, state.doc.mode || state.doc.auto_mode);
    showModalStatus();
    if (downloadPdf) {
      downloadPdf.classList.toggle('hidden', !(state.doc.downloads && state.doc.downloads.pdf) &&
        !(state.analysis && state.analysis.downloads && state.analysis.downloads.pdf));
    }
    if (downloadDocx) {
      downloadDocx.classList.toggle('hidden', !(state.doc.downloads && state.doc.downloads.docx) &&
        !(state.analysis && state.analysis.downloads && state.analysis.downloads.docx));
    }
    if (downloadOriginal) downloadOriginal.classList.remove('hidden');
    if (exportAnalysisBtn) exportAnalysisBtn.classList.toggle(
      'hidden', !(state.analysis && state.analysis.message_id));
    if (retryBtn) retryBtn.classList.toggle('hidden', state.doc.status !== 'error');

    const warnings = [];
    if (state.doc.status === 'error') warnings.push(state.doc.error || t('doc.errorHint'));
    if (state.analysis) {
      (state.analysis.warnings || []).forEach((w) => { if (w) warnings.push(w); });
      if (state.analysis.mode === 'paper' && state.analysis.model && state.analysis.model.training_note) {
        warnings.push(state.analysis.model.training_note);
      }
    }
    if (warningBox) {
      warningBox.textContent = warnings.join(' · ');
      warningBox.classList.toggle('hidden', !warnings.length);
    }

    if (!state.analysis) {
      if (viewer) {
        viewer.innerHTML = '';
        const empty = el('div', 'doc-empty');
        empty.appendChild(el('p', '', state.doc.status === 'error' ? (state.doc.error || t('doc.errorHint')) : t('doc.analyzing')));
        if (retryBtn) {
          const retry = el('button', 'btn btn-primary btn-sm', t('doc.retry'));
          retry.type = 'button';
          retry.addEventListener('click', retryAnalysis);
          empty.appendChild(retry);
        }
        viewer.appendChild(empty);
      }
      if (legendBox) legendBox.innerHTML = '';
      if (sectionsBox) sectionsBox.innerHTML = '';
      if (unitsBox) unitsBox.innerHTML = '';
      return;
    }

    renderLegend();
    renderSections();
    renderUnitsList();
    renderViewer();
  }

  function renderLegend() {
    if (!legendBox) return;
    legendBox.innerHTML = '';
    const legend = state.analysis.legend || [];
    legend.forEach((item) => {
      const button = el('button', 'doc-legend-item');
      button.type = 'button';
      button.dataset.label = item.label;
      const swatch = el('span', 'doc-swatch');
      if (item.color) swatch.style.background = item.color;
      else swatch.classList.add('doc-swatch-none');
      const name = el('span', 'doc-legend-name', item.label === '其他' ? t('doc.other') : (item.name || item.label));
      const count = el('span', 'doc-legend-count', String(item.count || 0));
      button.append(swatch, name, count);
      button.addEventListener('click', () => jumpToLabel(item.label));
      legendBox.appendChild(button);
    });
  }

  function jumpToLabel(label) {
    state.activeLabel = label;
    const unit = (state.analysis.units || []).find((u) => (u.labels || [u.label]).indexOf(label) >= 0);
    if (unit) {
      scrollToUnit(unit.id);
    } else {
      toastError(t('doc.noSentences'));
    }
    $$('.doc-legend-item').forEach((b) => b.classList.toggle('active', b.dataset.label === label));
    filterUnits(label);
  }

  function filterUnits(label) {
    $$('.doc-unit').forEach((card) => {
      const labels = (card.dataset.labels || '').split('|');
      card.classList.toggle('hidden', !!label && labels.indexOf(label) < 0);
    });
  }

  function renderSections() {
    if (!sectionsBox) return;
    sectionsBox.innerHTML = '';
    let items = state.analysis.sections || [];
    if (items.length) {
      items.forEach((section) => {
        const button = el('button', 'doc-section-item');
        button.type = 'button';
        const title = el('span', 'doc-section-name', section.title || '');
        const meta = el('span', 'doc-section-kind', sectionKindName(section.kind));
        button.append(title, meta);
        button.addEventListener('click', () => {
          if (state.analysis.mode === 'article' && section.start_index !== undefined) {
            scrollToParagraph(section.start_index);
          } else if (state.analysis.mode === 'paper' && state.analysis.pages && section.page_start) {
            scrollToPage(section.page_start);
          } else if (section.start_index !== undefined) {
            scrollToParagraph(section.start_index);
          }
        });
        sectionsBox.appendChild(button);
      });
    } else if (state.analysis.slides && state.analysis.slides.length) {
      state.analysis.slides.forEach((slide) => {
        const button = el('button', 'doc-section-item', slide.title || t('doc.slideFmt', { n: slide.number }));
        button.type = 'button';
        button.addEventListener('click', () => scrollToSlide(slide.number));
        sectionsBox.appendChild(button);
      });
    } else if (state.analysis.sheets && state.analysis.sheets.length) {
      state.analysis.sheets.forEach((sheet) => {
        const button = el('button', 'doc-section-item', sheet.name || '');
        button.type = 'button';
        button.addEventListener('click', () => scrollToSheet(sheet.name));
        sectionsBox.appendChild(button);
      });
    } else {
      sectionsBox.appendChild(el('span', 'muted', '—'));
    }
  }

  function renderUnitsList() {
    if (!unitsBox) return;
    unitsBox.innerHTML = '';
    const units = state.analysis.units || [];
    if (!units.length) {
      unitsBox.appendChild(el('div', 'empty', t('doc.noSentences')));
      return;
    }
    const fragment = document.createDocumentFragment();
    const ordered = units.slice(0, 240).sort((a, b) => {
      const ao = (a.label === '其他') ? 1 : 0;
      const bo = (b.label === '其他') ? 1 : 0;
      return ao - bo;
    });
    ordered.forEach((unit) => {
      const labels = unit.labels || [unit.label || ''];
      const card = el('div', 'doc-unit');
      card.dataset.unitId = unit.id || '';
      card.dataset.labels = labels.join('|');
      const head = el('div', 'doc-unit-head');
      const swatch = el('span', 'doc-swatch');
      const color = unit.color || '';
      if (color) swatch.style.background = color;
      else swatch.classList.add('doc-swatch-none');
      const tag = el('span', 'doc-unit-tag', labelText(unit));
      const where = el('span', 'doc-unit-where', unitLocation(unit));
      const ask = el('button', 'doc-unit-ask', t('doc.askAI'));
      ask.type = 'button';
      ask.addEventListener('click', (ev) => {
        ev.stopPropagation();
        promptForSelection({
          text: unit.text,
          label: labels.join(' / '),
          label_raw: unit.label,
          location: unit.location,
          unit_id: unit.id,
          kind: unit.kind,
        });
      });
      head.append(swatch, tag, where, ask);
      card.appendChild(head);
      card.appendChild(el('div', 'doc-unit-text', unit.text || ''));
      card.addEventListener('click', () => {
        selectUnit(unit);
        const target = viewer && viewer.querySelector('[data-unit-id="' + String(unit.id).replace(/"/g, '\\"') + '"]');
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
      fragment.appendChild(card);
    });
    unitsBox.appendChild(fragment);
  }

  /* ------------------------------------------------------------ viewer dispatcher */
  function renderViewer() {
    if (!viewer) return;
    viewer.innerHTML = '';
    if (state.analysis.mode === 'slides' && (state.analysis.slides || []).length) {
      renderSlidesViewer();
    } else if (state.analysis.mode === 'paper' && state.analysis.pages && state.analysis.pages.length) {
      renderPdfViewer();
    } else if (state.analysis.mode === 'article') {
      renderDocxViewer();
    } else if (state.analysis.mode === 'spreadsheet') {
      renderSpreadsheetViewer();
    } else if (state.analysis.pages && state.analysis.pages.length) {
      renderPdfViewer();
    }
    renderFiguresBlock();
  }

  function scrollToPage(n) {
    const node = $('#doc-page-' + n);
    if (node) {
      node.scrollIntoView({ behavior: 'smooth', block: 'start' });
      node.classList.add('doc-flash');
      setTimeout(() => node.classList.remove('doc-flash'), 1200);
    }
  }
  function scrollToParagraph(index) {
    const node = viewer && viewer.querySelector('[data-para-index="' + index + '"]');
    if (node) {
      node.scrollIntoView({ behavior: 'smooth', block: 'center' });
      node.classList.add('doc-flash');
      setTimeout(() => node.classList.remove('doc-flash'), 1200);
    }
  }
  function scrollToSlide(n) {
    const node = $('#doc-slide-' + n);
    if (node) node.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function scrollToSheet(name) {
    const node = viewer && viewer.querySelector('[data-sheet="' + String(name).replace(/"/g, '\\"') + '"]');
    if (node) node.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function scrollToUnit(id) {
    const node = viewer && viewer.querySelector('[data-unit-id="' + String(id).replace(/"/g, '\\"') + '"]');
    if (node) {
      node.scrollIntoView({ behavior: 'smooth', block: 'center' });
      node.classList.add('doc-flash');
      setTimeout(() => node.classList.remove('doc-flash'), 1400);
    }
    const card = unitsBox && unitsBox.querySelector('[data-unit-id="' + String(id).replace(/"/g, '\\"') + '"]');
    if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  /* ------------------------------------------------------------ PDF viewer */
  function renderPdfViewer() {
    const pages = state.analysis.pages || [];
    const units = state.analysis.units || [];
    const figures = state.analysis.figures || [];
    const jump = el('div', 'doc-page-jump');
    pages.forEach((page) => {
      const button = el('button', 'chip doc-page-chip', String(page.number));
      button.type = 'button';
      button.addEventListener('click', () => scrollToPage(page.number));
      jump.appendChild(button);
    });
    viewer.appendChild(jump);

    pages.forEach((page) => {
      const wrap = el('section', 'doc-page');
      wrap.id = 'doc-page-' + page.number;
      const head = el('div', 'doc-page-head');
      head.textContent = t('doc.pageFmt', { n: page.number });
      const canvas = el('div', 'doc-page-canvas');
      const img = document.createElement('img');
      img.src = apiUrl('/api/doc/' + encodeURIComponent(state.doc.doc_id) + '/page/' + page.number + '.png');
      img.alt = t('doc.pageFmt', { n: page.number });
      img.loading = 'lazy';
      const overlay = el('div', 'doc-overlay');
      units.forEach((unit) => {
        const loc = unit.location || {};
        const rects = loc.rects || [];
        const rectPages = loc.rect_pages || [];
        (unit.labels || [unit.label]).forEach((lab) => {
          if (lab === '其他') return;
          const color = colorForUnit(unit, lab);
          if (!color) return;
          rects.forEach((rect, idx) => {
            const rp = rectPages[idx] || loc.page;
            if (Number(rp) !== Number(page.number)) return;
            const box = el('button', 'doc-hl');
            box.type = 'button';
            box.dataset.unitId = unit.id || '';
            box.dataset.label = lab;
            box.style.left = (rect[0] / page.width) * 100 + '%';
            box.style.top = (rect[1] / page.height) * 100 + '%';
            box.style.width = Math.max(0.3, (rect[2] - rect[0]) / page.width * 100) + '%';
            box.style.height = Math.max(0.5, (rect[3] - rect[1]) / page.height * 100) + '%';
            box.style.setProperty('--hl', color);
            box.title = labelText(unit) + '：' + (unit.text || '');
            box.addEventListener('click', (ev) => {
              ev.stopPropagation();
              selectUnit(unit);
            });
            overlay.appendChild(box);
          });
        });
      });
      figures.forEach((fig) => {
        if (fig.kind !== 'figure' || Number(fig.page) !== Number(page.number) || !(fig.bbox && fig.bbox.length === 4)) return;
        const box = el('div', 'doc-figbox' + (fig.uncertain ? ' uncertain' : ''));
        box.style.left = (fig.bbox[0] / page.width) * 100 + '%';
        box.style.top = (fig.bbox[1] / page.height) * 100 + '%';
        box.style.width = Math.max(0.4, (fig.bbox[2] - fig.bbox[0]) / page.width * 100) + '%';
        box.style.height = Math.max(0.4, (fig.bbox[3] - fig.bbox[1]) / page.height * 100) + '%';
        box.title = (fig.uncertain ? t('doc.uncertain') + '：' : '') + (fig.caption || '');
        const label = el('span', 'doc-figbox-label', fig.uncertain ? t('doc.uncertain') : t('doc.figure'));
        box.appendChild(label);
        const captionUnit = captionUnitForFigure(fig);
        if (captionUnit) {
          box.dataset.unitId = captionUnit.id;
          box.addEventListener('click', (ev) => {
            ev.stopPropagation();
            selectUnit(captionUnit);
          });
        }
        overlay.appendChild(box);
      });
      overlay.addEventListener('click', () => hideSelection(true));
      canvas.append(img, overlay);
      wrap.append(head, canvas);
      viewer.appendChild(wrap);
    });
  }

  function captionUnitForFigure(fig) {
    const ids = fig.caption_unit_ids || [fig.caption_unit_id];
    const matches = (state.analysis.units || []).filter((u) => ids.indexOf(u.id) >= 0);
    return matches.find((u) => /[㐀-鿿]/.test(u.text || '')) || matches[0] || null;
  }

  function colorForUnit(unit, label) {
    if (label === '摘要') return '#FFE66B';
    if (unit_color_map[label]) return unit_color_map[label];
    return '';
  }

  const unit_color_map = {
    '研究目的': '#DCC2F2',
    '研究方法': '#B4D7F7',
    '主要發現': '#A9E3BC',
    '研究限制': '#F3BED3',
    '圖說': '#AEEBEB',
    '知識點': '#C9E0F7',
    '重點': '#FFF0A8',
    '公式': '#E4D4F4',
    '例題': '#C8EBD4',
    '圖表': '#C6EEEE',
  };

  /* ------------------------------------------------------------ DOCX viewer */
  function renderDocxViewer() {
    const paragraphs = state.analysis.paragraphs || [];
    const unitsByPara = {};
    (state.analysis.units || []).forEach((unit) => {
      const loc = unit.location || {};
      const idx = loc.paragraph !== undefined ? loc.paragraph : unit.paragraph_index;
      if (idx === undefined || idx === null) return;
      (unitsByPara[idx] = unitsByPara[idx] || []).push(unit);
    });
    paragraphs.forEach((para) => {
      if (para.is_heading) {
        const heading = el('h4', 'doc-para-heading', para.text || '');
        heading.dataset.paraIndex = para.index;
        viewer.appendChild(heading);
        return;
      }
      const p = el('p', 'doc-para');
      p.dataset.paraIndex = para.index;
      if (para.abstract) p.classList.add('doc-para-abstract');
      if (para.has_image) p.classList.add('doc-para-image');
      const units = (unitsByPara[para.index] || []).slice().sort((a, b) => (a.char_start || 0) - (b.char_start || 0));
      if (!units.length) {
        p.textContent = para.text || '';
      } else {
        let cursor = 0;
        const text = para.text || '';
        units.forEach((unit) => {
          const start = Math.max(cursor, Number(unit.char_start) || 0);
          const end = Math.min(text.length, Number(unit.char_end) || 0);
          if (start > cursor) p.appendChild(document.createTextNode(text.slice(cursor, start)));
          if (end > start) {
            const span = el('span', 'doc-inline', text.slice(start, end));
            span.dataset.unitId = unit.id || '';
            const color = unit.color || colorForUnit(unit, unit.label);
            if (color && unit.label !== '其他') span.style.background = color;
            span.title = labelText(unit);
            span.addEventListener('click', (ev) => {
              ev.stopPropagation();
              selectUnit(unit);
            });
            p.appendChild(span);
            cursor = end;
          }
        });
        if (cursor < text.length) p.appendChild(document.createTextNode(text.slice(cursor)));
      }
      if (para.formula_count) {
        p.appendChild(el('span', 'doc-inline-badge', t('doc.formula')));
      }
      if (para.has_image) {
        p.appendChild(el('span', 'doc-inline-badge', '🖼'));
      }
      viewer.appendChild(p);
    });

    (state.analysis.tables || []).forEach((table, ti) => {
      const block = el('section', 'doc-table-block');
      block.appendChild(el('h4', 'doc-para-heading', t('doc.table') + ' ' + (ti + 1)));
      const tbl = document.createElement('table');
      tbl.className = 'doc-table';
      (table.rows || []).forEach((row) => {
        const tr = document.createElement('tr');
        row.forEach((cellText) => {
          const td = document.createElement('td');
          td.textContent = cellText;
          tr.appendChild(td);
        });
        tbl.appendChild(tr);
      });
      block.appendChild(tbl);
      viewer.appendChild(block);
    });
  }

  /* ------------------------------------------------------------ slides viewer */
  function renderSlidesViewer() {
    const units = state.analysis.units || [];
    (state.analysis.slides || []).forEach((slide) => {
      const section = el('section', 'doc-slide');
      section.id = 'doc-slide-' + slide.number;
      const head = el('div', 'doc-slide-head');
      head.appendChild(el('span', 'doc-slide-num', t('doc.slideFmt', { n: slide.number })));
      head.appendChild(el('h4', 'doc-slide-title', slide.title || ''));
      section.appendChild(head);
      const slideUnits = units.filter((u) => Number(u.slide) === Number(slide.number));
      if (slideUnits.length) {
        slideUnits.forEach((unit) => {
          const item = el('div', 'doc-slide-item');
          item.dataset.unitId = unit.id || '';
          const tag = el('span', 'doc-slide-tag', labelText(unit));
          const color = unit.color || colorForUnit(unit, unit.label);
          if (color) tag.style.background = color;
          const text = el('div', 'doc-slide-text', unit.text || '');
          const ask = el('button', 'doc-unit-ask', t('doc.askAI'));
          ask.type = 'button';
          ask.addEventListener('click', (ev) => {
            ev.stopPropagation();
            promptForSelection({
              text: unit.text,
              label: unit.labels ? unit.labels.join(' / ') : unit.label,
              label_raw: unit.label,
              location: unit.location,
              unit_id: unit.id,
              kind: unit.kind,
            });
          });
          item.append(tag, text, ask);
          item.addEventListener('click', () => selectUnit(unit));
          section.appendChild(item);
        });
      } else {
        (slide.items || []).forEach((item) => {
          if (!item.text) return;
          const row = el('div', 'doc-slide-item');
          row.appendChild(el('span', 'doc-slide-tag', item.kind || ''));
          row.appendChild(el('div', 'doc-slide-text', item.text));
          section.appendChild(row);
        });
      }
      if (slide.notes) {
        section.appendChild(el('p', 'doc-slide-notes', slide.notes));
      }
      viewer.appendChild(section);
    });
  }

  /* ------------------------------------------------------------ spreadsheet viewer */
  function columnLetter(index) {
    let n = Number(index);
    let out = '';
    while (n > 0) {
      const r = (n - 1) % 26;
      out = String.fromCharCode(65 + r) + out;
      n = Math.floor((n - 1) / 26);
    }
    return out;
  }

  function columnDisplayName(column) {
    return String(column.name || '').replace(/\s*[（(][^）)]{1,20}[）)]\s*$/, '').trim() || column.name || '';
  }

  function askSpreadsheet(sheet, column, op) {
    const key = op === 'sum' ? 'doc.sumPrompt' : (op === 'avg' ? 'doc.avgPrompt' : 'doc.rankPrompt');
    const prompt = t(key, { sheet: sheet.name, col: columnDisplayName(column) });
    promptForSelection({
      text: column.name + (column.unit ? '(' + column.unit + ')' : ''),
      label: op === 'sum' ? t('doc.sum') : (op === 'avg' ? t('doc.avg') : t('doc.rank')),
      label_raw: t('doc.column'),
      location: { sheet: sheet.name, range: column.range },
      kind: 'spreadsheet',
    }, prompt);
  }

  function renderSpreadsheetViewer() {
    (state.analysis.sheets || []).forEach((sheet) => {
      const section = el('section', 'doc-sheet');
      section.dataset.sheet = sheet.name || '';
      const head = el('div', 'doc-sheet-head');
      head.appendChild(el('h4', '', t('doc.sheetFmt', { n: sheet.name })));
      head.appendChild(el('span', 'muted', t('doc.rows') + ' ' + (sheet.row_count || 0) + ' · ' + t('doc.columns') + ' ' + (sheet.columns || []).length));
      section.appendChild(head);
      section.appendChild(el('p', 'hint', t('doc.clickCell')));

      const cols = el('div', 'doc-columns');
      (sheet.columns || []).forEach((column) => {
        const card = el('div', 'doc-column-card');
        const title = el('strong', 'doc-column-name', columnDisplayName(column) + (column.unit ? '（' + column.unit + '）' : ''));
        const meta = el('span', 'doc-column-meta', column.range + ' · ' + (column.numeric_count || 0));
        card.append(title, meta);
        if (column.numeric_count) {
          const actions = el('div', 'doc-column-actions');
          [['sum', t('doc.sum')], ['avg', t('doc.avg')], ['rank', t('doc.rank')]].forEach(([op, label]) => {
            const button = el('button', 'chip', label);
            button.type = 'button';
            button.addEventListener('click', () => askSpreadsheet(sheet, column, op));
            actions.appendChild(button);
          });
          card.appendChild(actions);
        }
        cols.appendChild(card);
      });
      section.appendChild(cols);

      const wrap = el('div', 'doc-table-scroll');
      const tbl = document.createElement('table');
      tbl.className = 'doc-table doc-sheet-table';
      const colCount = Math.max(1, sheet.max_col || (sheet.columns || []).length);
      (sheet.preview_rows || []).forEach((row) => {
        const tr = document.createElement('tr');
        const cells = row.cells || [];
        for (let i = 0; i < colCount; i += 1) {
          const cell = document.createElement(i === 0 ? 'th' : 'td');
          if (row.row === (sheet.header_row || 1)) cell.classList.add('doc-table-head');
          const value = cells[i] !== undefined ? cells[i] : '';
          cell.textContent = value;
          const coordinate = columnLetter(i + 1) + row.row;
          cell.title = coordinate;
          cell.addEventListener('click', () => {
            selectCustom({
              text: value,
              label: t('doc.cell') || 'cell',
              label_raw: 'cell',
              location: { sheet: sheet.name, cell: coordinate, range: coordinate },
              kind: 'cell',
            });
          });
          tr.appendChild(cell);
        }
        tbl.appendChild(tr);
      });
      wrap.appendChild(tbl);
      section.appendChild(wrap);
      viewer.appendChild(section);
    });
  }

  /* ------------------------------------------------------------ figures block */
  function renderFiguresBlock() {
    const figures = (state.analysis.figures || []).filter((f) => f.caption);
    if (!figures.length) return;
    const block = el('section', 'doc-figures');
    block.appendChild(el('h4', 'doc-side-title', t('doc.figure') + ' / ' + t('doc.table')));
    figures.forEach((fig) => {
      const card = el('div', 'doc-figure-card');
      const title = el('div', 'doc-figure-title', fig.caption);
      const meta = el('div', 'doc-figure-meta',
        (fig.page ? t('doc.pageFmt', { n: fig.page }) : '') +
        (fig.uncertain ? ' · ' + t('doc.uncertain') : ''));
      card.append(title, meta);
      const unit = captionUnitForFigure(fig);
      if (unit) {
        const ask = el('button', 'btn btn-ghost btn-sm', t('doc.askAI'));
        ask.type = 'button';
        ask.addEventListener('click', (ev) => {
          ev.stopPropagation();
          promptForSelection({
            text: unit.text,
            label: unit.labels ? unit.labels.join(' / ') : unit.label,
            label_raw: unit.label,
            location: unit.location,
            unit_id: unit.id,
            kind: 'figure',
          });
        });
        card.appendChild(ask);
        card.addEventListener('click', () => selectUnit(unit));
      }
      block.appendChild(card);
    });
    viewer.appendChild(block);
  }

  /* ------------------------------------------------------------ chat bridge */
  window.JunqiaoDoc = {
    conversationId: conversationId,
    getDocId: () => (state.doc ? state.doc.doc_id : ''),
    getAnalysis: () => state.analysis,
    open: openModal,
    takeChatPayload: function () {
      const payload = { conversation_id: conversationId() };
      if (state.doc) payload.doc_id = state.doc.doc_id;
      if (state.selected) {
        payload.doc_selection = {
          text: state.selected.text,
          label: state.selected.label,
          label_raw: state.selected.label_raw,
          location: state.selected.location,
          unit_id: state.selected.unit_id,
          kind: state.selected.kind,
        };
        state.selected = null;
        hideSelection(false);
      }
      return payload;
    },
    clearSelection: () => hideSelection(true),
  };

  // 若使用者重新整理頁面，文件狀態不自動還原（維持「目前對話」的範圍）。
  if (viewer) viewer.appendChild(el('div', 'doc-empty', t('doc.empty')));
})();
