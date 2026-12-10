/**
 * CampuMatch Portfolio Studio client controller.
 * Loads CodeMirror 6 via pinned ESM CDN with automatic textarea fallback.
 */

const CM_DEPS = '?deps=@codemirror/state@6.5.2,@codemirror/view@6.36.2,@codemirror/autocomplete@6.18.6';

function readCsrfToken() {
  const formToken = document.querySelector('#studio-csrf-host input[name="csrfmiddlewaretoken"]')?.value;
  if (formToken) return formToken;
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  if (match) return decodeURIComponent(match[1]);
  const hxHeaders = document.body?.getAttribute('hx-headers');
  if (hxHeaders) {
    try {
      const parsed = JSON.parse(hxHeaders);
      if (parsed['X-CSRFToken']) return parsed['X-CSRFToken'];
    } catch (_) {
      // ignore malformed attribute
    }
  }
  return '';
}

function formatHtmlBasic(source) {
  const lines = String(source || '')
    .replace(/>\s*</g, '>\n<')
    .split('\n')
    .map((line) => line.trim())
    .filter((line, idx, arr) => line !== '' || (idx > 0 && arr[idx - 1] !== ''));
  let indent = 0;
  const out = [];
  const voidTags = /^<(?:img|br|hr|input|meta|link)\b/i;
  for (const line of lines) {
    const isClosingTag = /^<\/|^\{%\s*(?:endfor|endif)\b/.test(line);
    const isMidTag = /^\{%\s*(?:empty|else|elif)\b/.test(line);
    if ((isClosingTag || isMidTag) && indent > 0) indent -= 1;
    out.push(`${'  '.repeat(indent)}${line}`);
    const isOpeningBlock =
      (/^\{%\s*(?:for|if)\b/.test(line) && !/\{%\s*(?:endfor|endif)\b/.test(line)) ||
      (/^<[a-zA-Z][^>]*>$/.test(line) && !voidTags.test(line) && !/\/>$/.test(line) && !/<\/[a-zA-Z][a-zA-Z0-9-]*>$/.test(line));
    if (isOpeningBlock || isMidTag) indent += 1;
  }
  return out.join('\n');
}

function formatCssBasic(source) {
  const normalized = String(source || '')
    .replace(/\s*\{\s*/g, ' {\n  ')
    .replace(/;\s*/g, ';\n  ')
    .replace(/\s*\}\s*/g, '\n}\n')
    .split('\n')
    .map((line) => line.trimEnd())
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
  return normalized;
}

function createTextareaAdapter(textareaEl, onChange) {
  const emit = () => onChange(textareaEl.value);
  textareaEl.addEventListener('input', emit);
  textareaEl.addEventListener('change', emit);
  return {
    getValue: () => textareaEl.value,
    setValue: (val) => {
      textareaEl.value = val;
    },
    requestMeasure: () => {},
    insertAtCursor: (snippet) => {
      const start = textareaEl.selectionStart ?? textareaEl.value.length;
      const end = textareaEl.selectionEnd ?? textareaEl.value.length;
      const before = textareaEl.value.slice(0, start);
      const after = textareaEl.value.slice(end);
      textareaEl.value = `${before}${snippet}${after}`;
      const cursor = start + snippet.length;
      textareaEl.focus();
      textareaEl.setSelectionRange(cursor, cursor);
      onChange(textareaEl.value);
    },
    jumpToLine: (lineNum) => {
      const lines = textareaEl.value.split('\n');
      const targetLine = Math.max(1, Math.min(lineNum || 1, lines.length));
      let offset = 0;
      for (let i = 0; i < targetLine - 1; i += 1) {
        offset += lines[i].length + 1;
      }
      textareaEl.focus();
      textareaEl.setSelectionRange(offset, offset + (lines[targetLine - 1]?.length || 0));
    },
    focus: () => textareaEl.focus(),
  };
}

async function createCodeMirrorAdapters({
  htmlHost,
  cssHost,
  getInitialHtml,
  getInitialCss,
  schema,
  onHtmlChange,
  onCssChange,
}) {
  const [
    { basicSetup },
    { EditorView },
    { EditorState },
    { html },
    { css },
    { autocompletion },
  ] = await Promise.all([
    import(`https://esm.sh/codemirror@6.0.1${CM_DEPS}`),
    import('https://esm.sh/@codemirror/view@6.36.2?deps=@codemirror/state@6.5.2'),
    import('https://esm.sh/@codemirror/state@6.5.2'),
    import(`https://esm.sh/@codemirror/lang-html@6.4.9${CM_DEPS}`),
    import(`https://esm.sh/@codemirror/lang-css@6.3.1${CM_DEPS}`),
    import(`https://esm.sh/@codemirror/autocomplete@6.18.6${CM_DEPS}`),
  ]);

  const completions = [
    { label: '{% for project in projects %}', type: 'keyword', detail: 'Loop proyek' },
    { label: '{% empty %}', type: 'keyword', detail: 'Fallback saat kosong' },
    { label: '{% endfor %}', type: 'keyword', detail: 'Tutup loop' },
    { label: '{% if project.url %}', type: 'keyword', detail: 'Kondisi' },
    { label: '{% endif %}', type: 'keyword', detail: 'Tutup kondisi' },
    { label: 'forloop.index', type: 'variable', detail: 'Nomor urut (1-based)' },
    { label: 'forloop.first', type: 'variable', detail: 'Item pertama' },
    { label: 'forloop.last', type: 'variable', detail: 'Item terakhir' },
  ];
  for (const field of schema || []) {
    if (field.name.startsWith('projects[].')) {
      const prop = field.name.replace('projects[].', 'project.');
      completions.push({ label: prop, type: 'property', detail: field.type });
    }
  }

  function projectCompletionSource(context) {
    const word = context.matchBefore(/[\w.{%\s]+/);
    if (!word || (word.from === word.to && !context.explicit)) return null;
    const tokenMatch = word.text.match(/([A-Za-z_.]+)$/);
    if (!tokenMatch) return null;
    return {
      from: word.to - tokenMatch[1].length,
      options: completions,
    };
  }

  const theme = EditorView.theme({
    '&': { height: '100%', fontSize: '13px', backgroundColor: '#FFFFFF' },
    '.cm-scroller': { overflow: 'auto', fontFamily: 'var(--font-mono)' },
    '.cm-gutters': { backgroundColor: '#F9FAFB', color: '#6B7280', borderRight: '1px solid #E5E7EB' },
    '.cm-activeLine': { backgroundColor: '#FEF9C355' },
  });

  function makeView(host, doc, langExt, extraExts, onChange) {
    let suppress = false;
    const view = new EditorView({
      state: EditorState.create({
        doc,
        extensions: [
          basicSetup,
          langExt,
          theme,
          ...extraExts,
          EditorView.updateListener.of((update) => {
            if (update.docChanged && !suppress) {
              onChange(update.state.doc.toString());
            }
          }),
        ],
      }),
      parent: host,
    });

    return {
      getValue: () => view.state.doc.toString(),
      setValue: (val) => {
        suppress = true;
        view.dispatch({
          changes: { from: 0, to: view.state.doc.length, insert: val },
        });
        suppress = false;
      },
      insertAtCursor: (snippet) => {
        const range = view.state.selection.main;
        view.dispatch({
          changes: { from: range.from, to: range.to, insert: snippet },
          selection: { anchor: range.from + snippet.length },
        });
        view.focus();
      },
      jumpToLine: (lineNum) => {
        const clamped = Math.max(1, Math.min(lineNum || 1, view.state.doc.lines));
        const line = view.state.doc.line(clamped);
        view.dispatch({
          selection: { anchor: line.from },
          effects: EditorView.scrollIntoView(line.from, { y: 'center' }),
        });
        view.focus();
      },
      requestMeasure: () => view.requestMeasure(),
      focus: () => view.focus(),
    };
  }

  const htmlAdapter = makeView(
    htmlHost,
    getInitialHtml(),
    html(),
    [autocompletion({ override: [projectCompletionSource] })],
    onHtmlChange
  );
  const cssAdapter = makeView(cssHost, getInitialCss(), css(), [], onCssChange);
  return { htmlAdapter, cssAdapter };
}

function initStudio() {
  const bootstrapEl = document.getElementById('studio-bootstrap-data');
  if (!bootstrapEl) return;
  const bootstrap = JSON.parse(bootstrapEl.textContent || '{}');

  let activeTab = 'html';
  let currentHtml = bootstrap.html || '';
  let currentCss = bootstrap.css || '';
  let latestSrcdoc = bootstrap.srcdoc || '';
  let savedSnapshot = { html: currentHtml, css: currentCss, mode: bootstrap.mode || 'PROFILE_CARD' };
  let isDirty = false;
  let previewTimer = null;
  let previewAbortController = null;
  let previewSeq = 0;
  let lastErrorLine = 1;
  let lastModalTrigger = null;

  const dirtyBadge = document.getElementById('studio-dirty-status');
  const modeSelect = document.getElementById('studio-mode-select');
  const errorBanner = document.getElementById('studio-error-banner');
  const errorText = document.getElementById('studio-error-text');
  const loadingBar = document.getElementById('studio-preview-loading');
  const previewFrame = document.getElementById('studio-preview-frame');
  const expandModal = document.getElementById('studio-expand-modal');
  const expandFrame = document.getElementById('studio-expand-frame');
  const engineBadge = document.getElementById('studio-editor-engine-badge');
  const saveBtn = document.getElementById('btn-save-studio');

  const tabHtml = document.getElementById('tab-html');
  const tabCss = document.getElementById('tab-css');
  const panelHtml = document.getElementById('panel-html');
  const panelCss = document.getElementById('panel-css');

  const cmHtmlHost = document.getElementById('cm-html-host');
  const cmCssHost = document.getElementById('cm-css-host');
  const fallbackHtmlWrap = document.getElementById('fallback-html-wrap');
  const fallbackCssWrap = document.getElementById('fallback-css-wrap');
  const fallbackHtmlEl = document.getElementById('fallback-html');
  const fallbackCssEl = document.getElementById('fallback-css');

  function updateDirtyState() {
    const modeVal = modeSelect?.value || savedSnapshot.mode;
    isDirty =
      currentHtml !== savedSnapshot.html ||
      currentCss !== savedSnapshot.css ||
      modeVal !== savedSnapshot.mode;
    if (dirtyBadge) {
      dirtyBadge.textContent = isDirty ? 'Belum disimpan' : 'Tersimpan';
      dirtyBadge.className = isDirty
        ? 'inline-flex min-h-11 items-center rounded-xl border border-primary/50 bg-primary-tint px-3 font-mono text-xs font-semibold text-accent'
        : 'inline-flex min-h-11 items-center rounded-xl border border-border bg-surface px-3 font-mono text-xs font-medium text-muted-foreground';
    }
  }

  function showErrors(errors) {
    if (!errorBanner || !errorText) return;
    if (!errors || errors.length === 0) {
      errorBanner.classList.add('hidden');
      errorText.textContent = '';
      return;
    }
    const err = errors[0];
    lastErrorLine = err.line || 1;
    errorText.textContent = `Baris ${lastErrorLine}, kolom ${err.column || 1}: ${err.message}`;
    errorBanner.classList.remove('hidden');
  }

  async function postJson(url, payload, signal) {
    const res = await fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      signal,
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': readCsrfToken(),
      },
      body: JSON.stringify(payload),
    });
    const contentType = res.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
      return {
        status: res.status,
        data: {
          ok: false,
          errors: [{ line: 1, column: 1, message: `Server mengembalikan status ${res.status}. Muat ulang halaman jika sesi berakhir.` }],
        },
      };
    }
    const data = await res.json();
    return { status: res.status, data };
  }

  function writeIframe(frame, doc, forceReload = false) {
    if (!frame) return;
    if (forceReload) {
      frame.srcdoc = '';
      requestAnimationFrame(() => {
        frame.srcdoc = doc;
      });
      return;
    }
    frame.srcdoc = doc;
  }

  function applyPreviewSrcdoc(srcdoc, forceReload = false) {
    latestSrcdoc = srcdoc;
    writeIframe(previewFrame, srcdoc, forceReload);
    if (expandModal && !expandModal.classList.contains('hidden')) {
      writeIframe(expandFrame, srcdoc, forceReload);
    }
  }

  async function refreshPreview(forceReload = false) {
    clearTimeout(previewTimer);
    if (previewAbortController) previewAbortController.abort();
    previewAbortController = new AbortController();
    const seq = ++previewSeq;

    currentHtml = htmlEditor.getValue();
    currentCss = cssEditor.getValue();
    if (loadingBar) loadingBar.classList.remove('hidden');

    try {
      const { data } = await postJson(
        bootstrap.urls.preview,
        { html: currentHtml, css: currentCss },
        previewAbortController.signal
      );
      if (seq !== previewSeq) return;
      showErrors(data.errors || []);
      if (data.ok && typeof data.srcdoc === 'string') {
        applyPreviewSrcdoc(data.srcdoc, forceReload);
      }
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (seq !== previewSeq) return;
      showErrors([{ line: 1, column: 1, message: 'Gagal memuat pratinjau dari server.' }]);
    } finally {
      if (seq === previewSeq && loadingBar) {
        loadingBar.classList.add('hidden');
      }
    }
  }

  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => refreshPreview(false), 280);
  }

  function switchTab(nextTab) {
    activeTab = nextTab;
    const isHtml = nextTab === 'html';
    tabHtml?.setAttribute('aria-selected', String(isHtml));
    tabCss?.setAttribute('aria-selected', String(!isHtml));
    tabHtml?.classList.toggle('bg-primary', isHtml);
    tabHtml?.classList.toggle('text-on-primary', isHtml);
    tabHtml?.classList.toggle('text-muted-foreground', !isHtml);
    tabCss?.classList.toggle('bg-primary', !isHtml);
    tabCss?.classList.toggle('text-on-primary', !isHtml);
    tabCss?.classList.toggle('text-muted-foreground', isHtml);
    panelHtml?.classList.toggle('hidden', !isHtml);
    panelCss?.classList.toggle('hidden', isHtml);
    if (isHtml) htmlEditor.requestMeasure?.();
    else cssEditor.requestMeasure?.();
  }

  tabHtml?.addEventListener('click', () => switchTab('html'));
  tabCss?.addEventListener('click', () => switchTab('css'));

  // Setup Fallback Textareas first, then upgrade to CodeMirror 6 if ESM loads
  fallbackHtmlEl.value = currentHtml;
  fallbackCssEl.value = currentCss;
  let htmlEditor = createTextareaAdapter(fallbackHtmlEl, (val) => {
    currentHtml = val;
    updateDirtyState();
    schedulePreview();
  });
  let cssEditor = createTextareaAdapter(fallbackCssEl, (val) => {
    currentCss = val;
    updateDirtyState();
    schedulePreview();
  });

  function enableCodeMirrorHosts() {
    fallbackHtmlWrap?.classList.add('hidden');
    fallbackHtmlWrap?.classList.remove('flex');
    fallbackCssWrap?.classList.add('hidden');
    fallbackCssWrap?.classList.remove('flex');
    cmHtmlHost?.classList.remove('hidden');
    cmCssHost?.classList.remove('hidden');
    if (engineBadge) engineBadge.textContent = 'CodeMirror 6 + Autocomplete';
  }

  const cmTimeout = new Promise((_, reject) => setTimeout(() => reject(new Error('CM timeout')), 5000));
  Promise.race([
    createCodeMirrorAdapters({
      htmlHost: cmHtmlHost,
      cssHost: cmCssHost,
      getInitialHtml: () => currentHtml,
      getInitialCss: () => currentCss,
      schema: bootstrap.schema || [],
      onHtmlChange: (val) => {
        currentHtml = val;
        updateDirtyState();
        schedulePreview();
      },
      onCssChange: (val) => {
        currentCss = val;
        updateDirtyState();
        schedulePreview();
      },
    }),
    cmTimeout,
  ])
    .then(({ htmlAdapter, cssAdapter }) => {
      htmlEditor = htmlAdapter;
      cssEditor = cssAdapter;
      enableCodeMirrorHosts();
      htmlEditor.requestMeasure?.();
      cssEditor.requestMeasure?.();
    })
    .catch(() => {
      if (engineBadge) engineBadge.textContent = 'Mode Editor Teks';
    });

  // Save handler
  async function saveStudio() {
    if (!saveBtn) return;
    currentHtml = htmlEditor.getValue();
    currentCss = cssEditor.getValue();
    saveBtn.disabled = true;
    const prevLabel = saveBtn.textContent;
    saveBtn.textContent = 'Menyimpan...';
    try {
      const modeVal = modeSelect?.value || 'CUSTOM_HTML';
      const { status, data } = await postJson(bootstrap.urls.save, {
        html: currentHtml,
        css: currentCss,
        mode: modeVal,
      });
      if (!data.ok || status >= 400) {
        showErrors(data.errors || [{ line: 1, column: 1, message: 'Gagal menyimpan perubahan.' }]);
        errorBanner?.focus();
        return;
      }
      showErrors(data.errors || []);
      savedSnapshot = { html: currentHtml, css: currentCss, mode: data.mode };
      updateDirtyState();
      if (typeof data.srcdoc === 'string') {
        applyPreviewSrcdoc(data.srcdoc, false);
      }
    } catch (_) {
      showErrors([{ line: 1, column: 1, message: 'Koneksi gagal saat menyimpan.' }]);
      errorBanner?.focus();
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = prevLabel;
    }
  }

  saveBtn?.addEventListener('click', saveStudio);
  modeSelect?.addEventListener('change', updateDirtyState);

  // Format Code
  document.getElementById('btn-format-code')?.addEventListener('click', () => {
    if (activeTab === 'html') {
      currentHtml = formatHtmlBasic(htmlEditor.getValue());
      htmlEditor.setValue(currentHtml);
    } else {
      currentCss = formatCssBasic(cssEditor.getValue());
      cssEditor.setValue(currentCss);
    }
    updateDirtyState();
    schedulePreview();
  });

  // Jump to error line
  document.getElementById('btn-jump-error')?.addEventListener('click', () => {
    switchTab('html');
    htmlEditor.jumpToLine(lastErrorLine);
  });

  // Project Data Explorer Copy / Insert / Insert Loop
  document.getElementById('btn-insert-loop')?.addEventListener('click', () => {
    switchTab('html');
    const loopSnippet =
      '{% for project in projects %}\n' +
      '  <article>\n' +
      '    <h2>{{ project.title }}</h2>\n' +
      '    <p>{{ project.description }}</p>\n' +
      '  </article>\n' +
      '{% empty %}\n' +
      '  <p>Belum ada proyek yang ditampilkan.</p>\n' +
      '{% endfor %}';
    htmlEditor.insertAtCursor(loopSnippet);
  });

  document.querySelectorAll('[data-insert-snippet]').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchTab('html');
      htmlEditor.insertAtCursor(btn.getAttribute('data-insert-snippet') || '');
    });
  });

  document.querySelectorAll('[data-copy-snippet]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const text = btn.getAttribute('data-copy-snippet') || '';
      const original = btn.textContent;
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = 'Tersalin';
      } catch (_) {
        btn.textContent = 'Salin manual';
      }
      setTimeout(() => {
        btn.textContent = original;
      }, 1400);
    });
  });

  // Viewport toggle & refresh
  const btnDesktop = document.getElementById('btn-viewport-desktop');
  const btnMobile = document.getElementById('btn-viewport-mobile');
  function setViewport(isMobile) {
    if (previewFrame) {
      previewFrame.style.width = isMobile ? '390px' : '100%';
    }
    btnDesktop?.setAttribute('aria-pressed', String(!isMobile));
    btnMobile?.setAttribute('aria-pressed', String(isMobile));
    btnDesktop?.classList.toggle('bg-secondary-tint', !isMobile);
    btnDesktop?.classList.toggle('text-secondary-text', !isMobile);
    btnDesktop?.classList.toggle('text-muted-foreground', isMobile);
    btnMobile?.classList.toggle('bg-secondary-tint', isMobile);
    btnMobile?.classList.toggle('text-secondary-text', isMobile);
    btnMobile?.classList.toggle('text-muted-foreground', !isMobile);
  }
  btnDesktop?.addEventListener('click', () => setViewport(false));
  btnMobile?.addEventListener('click', () => setViewport(true));
  document.getElementById('btn-refresh-preview')?.addEventListener('click', () => refreshPreview(true));

  // Modals (Gallery, Reset, Expand)
  function openModal(id, triggerEl) {
    lastModalTrigger = triggerEl || document.activeElement;
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    const firstFocusable = modal.querySelector('button, [href], select');
    firstFocusable?.focus();
  }

  function closeModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
    lastModalTrigger?.focus?.();
  }

  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.getAttribute('data-close-modal')));
  });

  ['studio-gallery-modal', 'studio-reset-modal', 'studio-expand-modal'].forEach((id) => {
    const modal = document.getElementById(id);
    modal?.addEventListener('click', (ev) => {
      if (ev.target === modal) closeModal(id);
    });
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      ['studio-gallery-modal', 'studio-reset-modal', 'studio-expand-modal'].forEach((id) => {
        const modal = document.getElementById(id);
        if (modal && !modal.classList.contains('hidden')) closeModal(id);
      });
    } else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') {
      ev.preventDefault();
      saveStudio();
    }
  });

  document.getElementById('btn-open-gallery')?.addEventListener('click', (e) =>
    openModal('studio-gallery-modal', e.currentTarget)
  );
  document.getElementById('btn-open-reset')?.addEventListener('click', (e) =>
    openModal('studio-reset-modal', e.currentTarget)
  );
  document.getElementById('btn-expand-preview')?.addEventListener('click', (e) => {
    openModal('studio-expand-modal', e.currentTarget);
    requestAnimationFrame(() => {
      if (expandFrame) expandFrame.srcdoc = latestSrcdoc;
      refreshPreview(false);
    });
  });
  document.getElementById('btn-expand-refresh')?.addEventListener('click', () => refreshPreview(true));

  // Apply starter template from gallery
  document.querySelectorAll('[data-apply-starter]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.getAttribute('data-apply-starter');
      const starter = (bootstrap.starters || []).find((s) => s.key === key);
      if (!starter) return;
      currentHtml = starter.html;
      currentCss = starter.css;
      htmlEditor.setValue(currentHtml);
      cssEditor.setValue(currentCss);
      updateDirtyState();
      closeModal('studio-gallery-modal');
      refreshPreview();
    });
  });

  // Reset handlers
  async function runReset(switchToBuiltin) {
    try {
      const { data } = await postJson(bootstrap.urls.reset, {
        starter_key: 'minimalist_cards',
        switch_to_builtin: switchToBuiltin,
      });
      if (!data.ok) return;
      currentHtml = data.html;
      currentCss = data.css;
      htmlEditor.setValue(currentHtml);
      cssEditor.setValue(currentCss);
      if (modeSelect) modeSelect.value = data.mode;
      savedSnapshot = { html: currentHtml, css: currentCss, mode: data.mode };
      updateDirtyState();
      showErrors([]);
      if (typeof data.srcdoc === 'string') applyPreviewSrcdoc(data.srcdoc, false);
      closeModal('studio-reset-modal');
    } catch (_) {
      showErrors([{ line: 1, column: 1, message: 'Gagal mereset template studio.' }]);
    }
  }
  document.getElementById('btn-confirm-reset-starter')?.addEventListener('click', () => runReset(false));
  document.getElementById('btn-confirm-reset-builtin')?.addEventListener('click', () => runReset(true));

  // Mobile/Tablet Pane Switcher
  const paneMap = {
    explorer: document.getElementById('pane-explorer'),
    editor: document.getElementById('pane-editor'),
    preview: document.getElementById('pane-preview'),
  };
  document.querySelectorAll('[data-mobile-pane]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-mobile-pane');
      Object.entries(paneMap).forEach(([key, pane]) => {
        if (!pane) return;
        if (key === target) {
          pane.classList.remove('hidden');
          pane.classList.add('flex');
        } else {
          pane.classList.add('hidden');
          pane.classList.remove('flex');
        }
      });
      document.querySelectorAll('[data-mobile-pane]').forEach((other) => {
        const active = other === btn;
        other.setAttribute('aria-pressed', String(active));
        other.classList.toggle('bg-primary', active);
        other.classList.toggle('text-on-primary', active);
        other.classList.toggle('text-muted-foreground', !active);
      });
      if (target === 'preview') refreshPreview(false);
    });
  });

  // Desktop Resizers (drag + keyboard ArrowLeft/ArrowRight)
  function wireResizer(resizerId, paneEl, invertDelta) {
    const handle = document.getElementById(resizerId);
    if (!handle || !paneEl) return;

    function adjustWidth(delta) {
      const current = paneEl.getBoundingClientRect().width;
      const next = Math.max(220, Math.min(680, current + (invertDelta ? -delta : delta)));
      paneEl.style.width = `${Math.round(next)}px`;
    }

    handle.addEventListener('pointerdown', (startEv) => {
      startEv.preventDefault();
      let lastX = startEv.clientX;
      const onMove = (moveEv) => {
        adjustWidth(moveEv.clientX - lastX);
        lastX = moveEv.clientX;
      };
      const onUp = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });

    handle.addEventListener('keydown', (ev) => {
      if (ev.key === 'ArrowLeft') {
        ev.preventDefault();
        adjustWidth(-24);
      } else if (ev.key === 'ArrowRight') {
        ev.preventDefault();
        adjustWidth(24);
      }
    });
  }

  wireResizer('resizer-left', paneMap.explorer, false);
  wireResizer('resizer-right', paneMap.preview, true);

  window.addEventListener('beforeunload', (ev) => {
    if (isDirty) {
      ev.preventDefault();
      ev.returnValue = '';
    }
  });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initStudio, { once: true });
} else {
  initStudio();
}
