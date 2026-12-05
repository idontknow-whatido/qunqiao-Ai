/* 對話框下方的搜尋模式切換：自動／本地知識庫／聯網搜尋。 */
(function () {
  'use strict';

  var box = document.getElementById('search-mode');
  var KEY = 'junqiao-search-mode';
  var mode = 'auto';

  if (!box) {
    window.JunqiaoSearchMode = { get: function () { return 'auto'; } };
    return;
  }

  var buttons = Array.prototype.slice.call(box.querySelectorAll('[data-search-mode]'));

  function normalize(value) {
    return value === 'local' || value === 'web' ? value : 'auto';
  }

  function setMode(value, persist) {
    mode = normalize(value);
    buttons.forEach(function (button) {
      var active = button.getAttribute('data-search-mode') === mode;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    if (persist) {
      try { localStorage.setItem(KEY, mode); } catch (e) {}
    }
  }

  try { setMode(localStorage.getItem(KEY) || 'auto', false); }
  catch (e) { setMode('auto', false); }

  buttons.forEach(function (button) {
    button.addEventListener('click', function () {
      setMode(button.getAttribute('data-search-mode'), true);
    });
  });

  window.JunqiaoSearchMode = {
    get: function () { return mode; },
    set: function (value) { setMode(value, true); }
  };
})();
