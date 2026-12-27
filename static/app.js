/* LaTeX 在线编辑器前端逻辑 */
(function () {
  'use strict';

  var $ = function (s) { return document.querySelector(s); };

  var editorEl = document.getElementById('editor');
  var statusEl = $('#status');
  var statusInfoEl = $('#statusInfo');
  var cursorInfoEl = $('#cursorInfo');
  var dirtyDot = $('#dirtyDot');
  var pdfFrame = $('#pdfFrame');
  var pdfMeta = $('#pdfMeta');
  var pdfEmpty = $('#pdfEmpty');
  var logPanel = $('#logPanel');
  var logBody = $('#logBody');
  var logTitle = $('#logTitle');
  var btnCompile = $('#btnCompile');
  var btnDownload = $('#btnDownload');
  var btnLayout = $('#btnLayout');
  var autoToggle = $('#autoCompile');
  var splitter = $('#splitter');
  var toastEl = $('#toast');

  var cm = CodeMirror.fromTextArea(editorEl, {
    mode: 'stex',
    lineNumbers: true,
    lineWrapping: true,
    indentUnit: 2,
    tabSize: 2,
    matchBrackets: true,
    autoCloseBrackets: true,
    styleActiveLine: true,
    extraKeys: {
      'Ctrl-S': function () { saveAndCompile(); },
      'Cmd-S': function () { saveAndCompile(); },
      Tab: function (editor) { editor.replaceSelection('  '); }
    }
  });

  var state = {
    dirty: false,
    compiling: false,
    autoTimer: null,
    version: 0,
    layout: 0 // 0 分栏, 1 仅编辑器, 2 仅预览
  };
  var LAYOUTS = [
    { cls: 'layout-split', label: '分栏' },
    { cls: 'layout-editor', label: '仅编辑器' },
    { cls: 'layout-preview', label: '仅预览' }
  ];

  /* ---------------- 状态显示 ---------------- */
  function setStatus(kind, text, info) {
    statusEl.className = 'status ' + kind;
    statusEl.textContent = text;
    statusInfoEl.textContent = info || '';
  }

  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(function () {
      toastEl.classList.remove('show');
    }, 1800);
  }

  function markDirty(isDirty) {
    state.dirty = isDirty;
    dirtyDot.classList.toggle('dirty', isDirty);
  }

  /* ---------------- 加载 / 保存 ---------------- */
  function loadSource() {
    fetch('/api/source')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        cm.setValue(data.content || '');
        markDirty(false);
        updateCursor();
        var cached = cm.getHistory ? undefined : undefined; // noop
        cm.clearHistory();
      })
      .catch(function () {
        showToast('读取 main.tex 失败');
      });
  }

  function saveSource() {
    return fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: cm.getValue() })
    }).then(function (r) { return r.json(); });
  }

  /* ---------------- 编译 ---------------- */
  function compile(showLogOnError) {
    if (state.compiling) return;
    state.compiling = true;
    btnCompile.disabled = true;
    setStatus('busy', '编译中…', '');

    saveSource()
      .then(function () { return fetch('/api/compile', { method: 'POST' }); })
      .then(function (r) { return r.json(); })
      .then(function (res) {
        markDirty(false);
        state.version = res.version || 0;
        if (res.ok) {
          setStatus('ok', '编译成功', res.seconds + ' s · ' + (res.finishedAt || ''));
          hideLog();
          refreshPdf();
        } else {
          var n = (res.errors || []).length;
          setStatus('error', '编译失败', res.seconds + ' s · ' + n + ' 个错误');
          showLog(res);
          if (showLogOnError) showToast('编译失败，请看左下日志');
        }
      })
      .catch(function (e) {
        setStatus('error', '请求失败', String(e));
      })
      .then(function () {
        state.compiling = false;
        btnCompile.disabled = false;
      });
  }

  function saveAndCompile() {
    clearTimeout(state.autoTimer);
    compile(true);
  }

  function refreshPdf() {
    var stamp = Date.now();
    pdfFrame.src = '/pdf?v=' + stamp;
    btnDownload.href = '/pdf?download=1&v=' + stamp;
    pdfEmpty.style.display = 'none';
    pdfMeta.textContent = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  }

  /* ---------------- 日志 ---------------- */
  function showLog(res) {
    logPanel.hidden = false;
    logTitle.textContent = '编译日志（' + ((res.errors || []).length) + ' 个错误）';
    logBody.innerHTML = '';

    (res.errors || []).forEach(function (err) {
      var b = document.createElement('button');
      b.className = 'log-error';
      b.textContent = (err.line ? '第 ' + err.line + ' 行：' : '') + err.msg;
      b.title = '点击跳转到该行';
      if (err.line) {
        b.addEventListener('click', function () {
          cm.setCursor({ line: err.line - 1, ch: 0 });
          cm.scrollIntoView({ line: err.line - 1, ch: 0 }, 120);
          cm.focus();
        });
      }
      logBody.appendChild(b);
    });

    var pre = document.createElement('div');
    pre.textContent = res.log || '';
    logBody.appendChild(pre);
    logBody.scrollTop = 0;
  }

  function hideLog() {
    logPanel.hidden = true;
  }

  $('#btnCloseLog').addEventListener('click', hideLog);

  /* ---------------- 编辑器事件 ---------------- */
  cm.on('change', function () {
    markDirty(true);
    clearTimeout(state.autoTimer);
    if (!autoToggle.checked) return;
    state.autoTimer = setTimeout(function () {
      compile(false);
    }, 900);
  });

  cm.on('cursorActivity', updateCursor);

  function updateCursor() {
    var pos = cm.getCursor();
    cursorInfoEl.textContent = '行 ' + (pos.line + 1) + '，列 ' + (pos.ch + 1);
  }

  btnCompile.addEventListener('click', saveAndCompile);

  btnLayout.addEventListener('click', function () {
    state.layout = (state.layout + 1) % LAYOUTS.length;
    var item = LAYOUTS[state.layout];
    document.body.className = item.cls;
    btnLayout.textContent = item.label;
    setTimeout(function () { cm.refresh(); }, 30);
  });

  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      saveAndCompile();
    }
  });

  /* ---------------- 分栏拖动 ---------------- */
  (function initSplitter() {
    var dragging = false;
    var paneEditor = $('#paneEditor');
    var main = $('#main');

    splitter.addEventListener('mousedown', function (e) {
      dragging = true;
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
      e.preventDefault();
    });

    window.addEventListener('mousemove', function (e) {
      if (!dragging) return;
      var rect = main.getBoundingClientRect();
      var min = 220;
      var max = rect.width - 260;
      var w = Math.min(Math.max(e.clientX - rect.left - 8, min), max);
      paneEditor.style.flex = '0 0 ' + w + 'px';
    });

    window.addEventListener('mouseup', function () {
      if (!dragging) return;
      dragging = false;
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      cm.refresh();
    });
  })();

  /* ---------------- 初始化 ---------------- */
  loadSource();
  fetch('/api/state')
    .then(function (r) { return r.json(); })
    .then(function (s) {
      if (s.pdf) {
        pdfFrame.src = '/pdf?v=init';
        pdfEmpty.style.display = 'none';
        if (s.finishedAt) {
          setStatus('idle', '就绪', '上次编译 ' + s.finishedAt + ' · ' + s.seconds + ' s');
        }
      }
    })
    .catch(function () {});

  setTimeout(function () { cm.refresh(); }, 60);
})();
