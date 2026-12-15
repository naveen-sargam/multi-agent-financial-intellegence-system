/* =============================================================
   Multi-Agent Financial Intelligence — Chat UI
   ============================================================= */

function $(id) {
  return document.getElementById(id);
}

const messagesEl = $('messages');
const inputForm  = $('input-form');
const queryInput = $('query-input');
const submitBtn  = $('submit-btn');
const suggestions = $('suggestions');

if (!messagesEl || !inputForm || !queryInput || !submitBtn) {
  console.error('Financial Intelligence UI: required DOM nodes missing');
}

// ---------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------

function scrollToBottom() {
  if (!messagesEl) return;
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

// While a run is active the send button becomes a Stop button, so it must
// stay enabled; only the text input is locked.
function setLoading(loading) {
  if (submitBtn) {
    submitBtn.disabled = false;
    submitBtn.classList.toggle('is-stop', loading);
    submitBtn.setAttribute('aria-label', loading ? 'Stop' : 'Send');
    submitBtn.title = loading ? 'Stop' : 'Send';
  }
  if (queryInput) queryInput.disabled = loading;
}

function fmt(num, digits = 2) {
  if (num == null) return '—';
  const n = parseFloat(num);
  if (isNaN(n)) return '—';
  return n.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function fmtLarge(num) {
  if (num == null) return '—';
  const n = parseFloat(num);
  if (isNaN(n)) return '—';
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}T`;
  if (n >= 1e9)  return `$${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6)  return `$${(n / 1e6).toFixed(2)}M`;
  return `$${n.toFixed(2)}`;
}

// ---------------------------------------------------------------
// Message builders
// ---------------------------------------------------------------

function hideEmptyState() {
  const empty = $('empty-state');
  if (empty) empty.remove();
  if (messagesEl) messagesEl.classList.add('messages--active');
  document.body.classList.add('chat-active');
  const app = $('app');
  if (app) app.classList.add('app--chat');
  if (suggestions) suggestions.style.display = 'none';
}

function appendUserMessage(query) {
  hideEmptyState();
  const el = document.createElement('div');
  el.className = 'msg-user';
  el.textContent = query;
  messagesEl.appendChild(el);
  scrollToBottom();
}

function createAgentBubble() {
  const wrap = document.createElement('div');
  wrap.className = 'msg-agent';

  const chipsRow = document.createElement('div');
  chipsRow.className = 'status-chips';
  wrap.appendChild(chipsRow);

  const content = document.createElement('div');
  wrap.appendChild(content);

  messagesEl.appendChild(wrap);
  return { wrap, chipsRow, content };
}

function addChip(chipsRow, label) {
  const chip = document.createElement('span');
  chip.className = 'chip active';
  chip.innerHTML = `<span class="chip-dot"></span>${label}`;
  chipsRow.appendChild(chip);
  return chip;
}

function resolveChip(chip) {
  chip.className = 'chip done';
  chip.querySelector('.chip-dot').remove();
  chip.insertAdjacentHTML('afterbegin', '✓ ');
}

function escapeHtml(text) {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function prefersReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

// When true, reveal animations complete instantly (Stop pressed mid-reveal).
let skipAnim = false;

function sleep(ms) {
  if (skipAnim) return Promise.resolve();
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function streamText(el, text, { cps = 42 } = {}) {
  const full = String(text || '');
  if (!full) return;
  if (prefersReducedMotion() || skipAnim) {
    el.textContent = full;
    return;
  }
  el.classList.add('is-streaming');
  el.textContent = '';
  // Stream by word for a smoother "uncovering" feel
  const parts = full.split(/(\s+)/);
  let shown = '';
  for (const part of parts) {
    if (skipAnim) { el.textContent = full; break; }
    shown += part;
    el.textContent = shown;
    scrollToBottom();
    if (part.trim()) {
      await sleep(Math.max(12, Math.min(48, 1000 / cps)));
    }
  }
  el.classList.remove('is-streaming');
}

async function revealEl(el, delay = 0) {
  if (!el) return;
  if (delay) await sleep(delay);
  el.classList.add('is-visible');
  scrollToBottom();
}

async function renderInsight(insight, content, { instant = false } = {}) {
  const syms = (insight.symbols || []).map(s =>
    `<span class="symbol-badge">${escapeHtml(s)}</span>`
  ).join('');

  const confClass = `confidence-${escapeHtml(insight.confidence || 'medium')}`;
  const confText  = (insight.confidence || 'medium').toUpperCase();
  const metrics = insight.key_metrics || [];
  const bull = insight.bull_case || [];
  const bear = insight.bear_case || [];
  const risks = insight.risks || [];
  const reduced = instant || prefersReducedMotion();

  const hasCases = bull.length || bear.length;

  content.innerHTML = `
    <div class="insight-card insight-card--stream">
      <div class="insight-header stream-block">
        <div class="insight-header-left">
          <span class="insight-eyebrow">Investment insight</span>
          <div class="insight-symbols">${syms}</div>
        </div>
        <span class="confidence-badge ${confClass}">${escapeHtml(confText)} confidence</span>
      </div>
      <div class="insight-body">
        <p class="insight-summary stream-block" data-role="summary"></p>

        ${metrics.length ? `
        <div class="metrics-panel stream-block" data-role="metrics-wrap">
          <div class="panel-label">Key metrics</div>
          <div class="metrics-grid" data-role="metrics"></div>
        </div>` : ''}

        ${hasCases ? `
        <div class="cases-grid">
          ${bull.length ? `
          <div class="insight-section section-bull stream-block" data-role="bull">
            <div class="insight-section-title">Bull case</div>
            <ul class="insight-list"></ul>
          </div>` : ''}
          ${bear.length ? `
          <div class="insight-section section-bear stream-block" data-role="bear">
            <div class="insight-section-title">Bear case</div>
            <ul class="insight-list"></ul>
          </div>` : ''}
        </div>` : ''}

        ${risks.length ? `
        <div class="insight-section section-risks stream-block" data-role="risks">
          <div class="insight-section-title">Key risks</div>
          <ul class="insight-list"></ul>
        </div>` : ''}

        <p class="insight-disclaimer stream-block" data-role="disclaimer"></p>
      </div>
    </div>`;

  const card = content.querySelector('.insight-card');
  const header = content.querySelector('.insight-header');
  const summaryEl = content.querySelector('[data-role="summary"]');
  const metricsWrap = content.querySelector('[data-role="metrics-wrap"]');
  const metricsEl = content.querySelector('[data-role="metrics"]');
  const bullEl = content.querySelector('[data-role="bull"]');
  const bearEl = content.querySelector('[data-role="bear"]');
  const risksEl = content.querySelector('[data-role="risks"]');
  const disclaimerEl = content.querySelector('[data-role="disclaimer"]');

  function metricTone(value) {
    const s = String(value || '');
    if (/^\s*\+/.test(s)) return 'is-up';
    if (/^\s*-/.test(s)) return 'is-down';
    return '';
  }

  // Instant path for reduced motion
  if (reduced) {
    card.classList.add('insight-card--instant');
    content.querySelectorAll('.stream-block').forEach((el) => el.classList.add('is-visible'));
    summaryEl.textContent = insight.summary || '';
    if (metricsEl) {
      metricsEl.innerHTML = metrics.map((m) => `
        <div class="metric-cell is-visible">
          <div class="metric-label">${escapeHtml(m.label)}</div>
          <div class="metric-value ${metricTone(m.value)}">${escapeHtml(m.value)}</div>
          <div class="metric-symbol">${escapeHtml(m.symbol)}</div>
        </div>`).join('');
    }
    function fillList(section, items) {
      if (!section) return;
      section.querySelector('ul').innerHTML = items.map((i) => `<li class="is-visible">${escapeHtml(i)}</li>`).join('');
    }
    fillList(bullEl, bull);
    fillList(bearEl, bear);
    fillList(risksEl, risks);
    if (disclaimerEl) disclaimerEl.textContent = insight.disclaimer || '';
    return;
  }

  await revealEl(header, 40);
  await revealEl(summaryEl, 80);
  await streamText(summaryEl, insight.summary || '', { cps: 38 });

  if (metricsEl) {
    if (metricsWrap) await revealEl(metricsWrap, 100);
    else await revealEl(metricsEl, 120);
    for (const m of metrics) {
      const cell = document.createElement('div');
      cell.className = 'metric-cell';
      cell.innerHTML = `
        <div class="metric-label">${escapeHtml(m.label)}</div>
        <div class="metric-value ${metricTone(m.value)}">${escapeHtml(m.value)}</div>
        <div class="metric-symbol">${escapeHtml(m.symbol)}</div>`;
      metricsEl.appendChild(cell);
      void cell.offsetWidth;
      cell.classList.add('is-visible');
      scrollToBottom();
      await sleep(70);
    }
  }

  async function streamList(section, items) {
    if (!section) return;
    await revealEl(section, 100);
    const ul = section.querySelector('ul');
    for (const item of items) {
      const li = document.createElement('li');
      ul.appendChild(li);
      void li.offsetWidth;
      li.classList.add('is-visible');
      await streamText(li, item, { cps: 48 });
      await sleep(70);
    }
  }

  await streamList(bullEl, bull);
  await streamList(bearEl, bear);
  await streamList(risksEl, risks);

  if (disclaimerEl) {
    await revealEl(disclaimerEl, 120);
    disclaimerEl.textContent = insight.disclaimer || '';
  }

  card.classList.add('insight-card--complete');
}

function renderClarification(message, content) {
  content.innerHTML = `<div class="msg-clarification stream-block is-visible">${escapeHtml(message)}</div>`;
}

function renderError(message, content) {
  content.innerHTML = `<div class="msg-error stream-block is-visible">⚠ ${escapeHtml(message)}</div>`;
}


function renderStopped(content) {
  content.innerHTML = `<div class="msg-notice stream-block is-visible">■ Analysis stopped.</div>`;
}

function renderInterrupted(content) {
  content.innerHTML = `<div class="msg-notice stream-block is-visible">This analysis was interrupted before it finished. Ask again to retry.</div>`;
}

// Render a persisted agent record (no animation).
async function renderRecord(record, content) {
  if (record.kind === 'insight') {
    await renderInsight(record.insight, content, { instant: true });
  } else if (record.kind === 'clarification') {
    renderClarification(record.message, content);
  } else if (record.kind === 'stopped') {
    renderStopped(content);
  } else {
    renderError(record.message || 'An error occurred.', content);
  }
}

// ---------------------------------------------------------------
// Chat history (localStorage)
// ---------------------------------------------------------------

const STORE_KEY = 'finintel.chats.v1';
const ACTIVE_KEY = 'finintel.activeChat.v1';
const MAX_CHATS = 30;

let chats = [];
let activeId = null;
let emptyStateTemplate = null;

function loadChats() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch (_) {
    return [];
  }
}

function saveChats() {
  try {
    chats.sort((a, b) => b.updatedAt - a.updatedAt);
    chats = chats.slice(0, MAX_CHATS);
    localStorage.setItem(STORE_KEY, JSON.stringify(chats));
    if (activeId) localStorage.setItem(ACTIVE_KEY, activeId);
    else localStorage.removeItem(ACTIVE_KEY);
  } catch (_) {
    /* storage full or blocked (private mode) — history just won't persist */
  }
  renderHistoryList();
}

function newId() {
  return `c_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
}

function getChat(id) {
  return chats.find((c) => c.id === id) || null;
}

function ensureActiveChat(firstQuery) {
  let chat = activeId && getChat(activeId);
  if (!chat) {
    chat = {
      id: newId(),
      title: firstQuery.length > 52 ? `${firstQuery.slice(0, 51)}…` : firstQuery,
      createdAt: Date.now(),
      updatedAt: Date.now(),
      messages: [],
    };
    chats.unshift(chat);
    activeId = chat.id;
  }
  return chat;
}

function pushMessage(chat, message) {
  chat.messages.push(message);
  chat.updatedAt = Date.now();
  saveChats();
}

function timeAgo(ts) {
  const diff = Math.max(0, Date.now() - ts);
  const m = Math.floor(diff / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 7) return `${d}d ago`;
  return new Date(ts).toLocaleDateString();
}

function resetToEmpty() {
  if (!messagesEl) return;
  messagesEl.innerHTML = '';
  messagesEl.classList.remove('messages--active');
  document.body.classList.remove('chat-active');
  const app = $('app');
  if (app) app.classList.remove('app--chat');
  if (suggestions) suggestions.style.display = '';
  if (emptyStateTemplate) messagesEl.appendChild(emptyStateTemplate.cloneNode(true));
}

async function openChat(id) {
  const chat = getChat(id);
  if (!chat) return;
  stopRun({ silent: true });
  activeId = id;
  skipAnim = true; // restore instantly
  resetToEmpty();
  if (chat.messages.length) hideEmptyState();
  for (let i = 0; i < chat.messages.length; i++) {
    const m = chat.messages[i];
    if (m.role === 'user') {
      const el = document.createElement('div');
      el.className = 'msg-user';
      el.textContent = m.text;
      messagesEl.appendChild(el);
      const next = chat.messages[i + 1];
      if (!next || next.role === 'user') {
        const { content } = createAgentBubble();
        renderInterrupted(content);
      }
    } else {
      const { content } = createAgentBubble();
      await renderRecord(m, content);
    }
  }
  skipAnim = false;
  messagesEl.scrollTop = messagesEl.scrollHeight;
  saveChats();
  closeHistory();
}

function newChat() {
  stopRun({ silent: false });
  activeId = null;
  resetToEmpty();
  saveChats();
  closeHistory();
  try { queryInput.focus(); } catch (_) { /* ignore */ }
}

function deleteChat(id) {
  chats = chats.filter((c) => c.id !== id);
  if (activeId === id) {
    stopRun({ silent: true });
    activeId = null;
    resetToEmpty();
  }
  saveChats();
}

function clearAllChats() {
  stopRun({ silent: true });
  chats = [];
  activeId = null;
  resetToEmpty();
  saveChats();
}

// --- History drawer -------------------------------------------------

function renderHistoryList() {
  const list = $('history-list');
  if (!list) return;
  const sorted = [...chats].sort((a, b) => b.updatedAt - a.updatedAt);
  const clearBtn = $('history-clear');
  if (clearBtn) clearBtn.hidden = sorted.length === 0;
  if (!sorted.length) {
    list.innerHTML = '<p class="history-empty">No conversations yet. Your chats are saved in this browser.</p>';
    return;
  }
  list.innerHTML = sorted.map((c) => `
    <div class="history-item ${c.id === activeId ? 'is-active' : ''}" data-id="${escapeHtml(c.id)}">
      <button type="button" class="history-open" data-action="open">
        <span class="history-title">${escapeHtml(c.title)}</span>
        <span class="history-meta">${escapeHtml(timeAgo(c.updatedAt))} · ${c.messages.filter((m) => m.role === 'user').length} ${c.messages.filter((m) => m.role === 'user').length === 1 ? 'question' : 'questions'}</span>
      </button>
      <button type="button" class="history-delete" data-action="delete" aria-label="Delete conversation" title="Delete">×</button>
    </div>`).join('');
}

function openHistory() {
  renderHistoryList();
  $('history-drawer')?.classList.add('is-open');
  $('history-overlay')?.classList.add('is-open');
  $('history-btn')?.setAttribute('aria-expanded', 'true');
}

function closeHistory() {
  $('history-drawer')?.classList.remove('is-open');
  $('history-overlay')?.classList.remove('is-open');
  $('history-btn')?.setAttribute('aria-expanded', 'false');
}

// ---------------------------------------------------------------
// Core: stream query (with Stop)
// ---------------------------------------------------------------

let run = null; // { controller, phase: 'stream' | 'reveal', chat, content, chipsRow, getChip, finish }

// Stop the active run. During the network phase this aborts the request (the
// server cancels the pipeline); during the reveal animation it finishes instantly.
function stopRun({ silent = false } = {}) {
  if (!run) return;
  const r = run;
  if (r.phase === 'reveal') {
    skipAnim = true; // let the animation finish immediately
    return;
  }
  r.stopped = true;
  r.controller.abort();
  if (!silent) {
    const chip = r.getChip();
    if (chip) { chip.className = 'chip chip--stopped'; chip.querySelector('.chip-dot')?.remove(); }
    renderStopped(r.content);
    pushMessage(r.chat, { role: 'agent', kind: 'stopped' });
  }
  r.finish();
}

async function streamQuery(query) {
  if (run) return;
  skipAnim = false;
  const chat = ensureActiveChat(query);
  pushMessage(chat, { role: 'user', text: query });

  appendUserMessage(query);
  setLoading(true);

  const { chipsRow, content } = createAgentBubble();
  let currentChip = addChip(chipsRow, 'Parsing intent…');
  let gotTerminal = false;
  let finished = false;
  const controller = new AbortController();

  return new Promise((resolve) => {
    const thisRun = {
      controller,
      phase: 'stream',
      chat,
      content,
      chipsRow,
      stopped: false,
      getChip: () => currentChip,
      finish: () => complete(),
    };
    run = thisRun;

    function complete() {
      if (finished) return;
      finished = true;
      if (run === thisRun) {
        run = null;
        skipAnim = false;
        setLoading(false);
        try { queryInput.focus(); } catch (_) { /* ignore */ }
      }
      resolve();
    }

    function record(message) {
      if (!thisRun.stopped) pushMessage(chat, message);
    }

    // EventSource cannot POST — use fetch + ReadableStream for SSE.
    fetch('/api/v1/analyze/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify({ query }),
      signal: controller.signal,
    }).then(response => {
      if (!response.ok) {
        const msg = response.status === 429
          ? 'Too many requests — please wait a moment and try again.'
          : `Server error ${response.status}`;
        renderError(msg, content);
        record({ role: 'agent', kind: 'error', message: msg });
        complete();
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      // Keep SSE parse state across chunks — event/data and the blank
      // separator often arrive in different TCP reads.
      let buffer = '';
      let eventType = null;
      let dataStr = null;

      function dispatchIfComplete() {
        if (eventType && dataStr) {
          handleEvent(eventType, dataStr);
        }
        eventType = null;
        dataStr = null;
      }

      function processChunk(chunk) {
        buffer += decoder.decode(chunk, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const raw of lines) {
          const line = raw.replace(/\r$/, '');
          if (line.startsWith('event:')) {
            eventType = line.slice(6).trim();
          } else if (line.startsWith('data:')) {
            // SSE allows multi-line data; join with newline if repeated
            const piece = line.slice(5).trimStart();
            dataStr = dataStr == null ? piece : `${dataStr}\n${piece}`;
          } else if (line === '') {
            dispatchIfComplete();
          }
        }
      }

      function handleEvent(type, rawData) {
        if (thisRun.stopped) return;
        let payload;
        try { payload = JSON.parse(rawData); } catch { return; }

        if (type === 'status') {
          resolveChip(currentChip);
          currentChip = addChip(chipsRow, payload.message || 'Working…');
          scrollToBottom();

        } else if (type === 'insight') {
          gotTerminal = true;
          resolveChip(currentChip);
          // Prefer nested AnalyzeResponse.insight; also accept a bare insight object
          const d = payload.data;
          const insight = (d && d.insight) ? d.insight : d;
          if (insight && (insight.summary || insight.symbols)) {
            record({ role: 'agent', kind: 'insight', insight });
            thisRun.phase = 'reveal';
            // Uncover the card progressively; complete only after the reveal
            renderInsight(insight, content)
              .catch(() => {
                renderError('Failed to render insight.', content);
              })
              .finally(() => complete());
          } else {
            const msg = 'Received an empty insight from the server.';
            renderError(msg, content);
            record({ role: 'agent', kind: 'error', message: msg });
            complete();
          }
          scrollToBottom();

        } else if (type === 'clarification') {
          gotTerminal = true;
          resolveChip(currentChip);
          const msg = payload.message || 'Could you clarify your question?';
          renderClarification(msg, content);
          record({ role: 'agent', kind: 'clarification', message: msg });
          scrollToBottom();
          complete();

        } else if (type === 'error') {
          gotTerminal = true;
          resolveChip(currentChip);
          currentChip.className = 'chip error';
          const msg = payload.message || 'An error occurred.';
          renderError(msg, content);
          record({ role: 'agent', kind: 'error', message: msg });
          scrollToBottom();
          complete();

        } else if (type === 'done') {
          resolveChip(currentChip);
          if (!gotTerminal) {
            const msg = 'Stream ended without a result. Try again.';
            renderError(msg, content);
            record({ role: 'agent', kind: 'error', message: msg });
          }
          // An insight reveal may still be animating; it completes itself.
          if (thisRun.phase !== 'reveal') complete();
        }
      }

      function finish() {
        // Flush a trailing event that lacked a final blank line
        if (buffer.trim()) {
          processChunk(new TextEncoder().encode('\n\n'));
        }
        dispatchIfComplete();
        if (!finished && thisRun.phase !== 'reveal') {
          if (!gotTerminal && !thisRun.stopped) {
            resolveChip(currentChip);
            const msg = 'Connection closed before a result arrived.';
            renderError(msg, content);
            record({ role: 'agent', kind: 'error', message: msg });
          }
          complete();
        }
      }

      function read() {
        reader.read().then(({ done, value }) => {
          if (done) {
            finish();
            return;
          }
          processChunk(value);
          read();
        }).catch(() => {
          if (thisRun.stopped) return; // user pressed Stop — already handled
          // Ignore transport errors after we already rendered a terminal result
          if (!finished && !gotTerminal) {
            resolveChip(currentChip);
            const msg = 'Connection lost.';
            renderError(msg, content);
            record({ role: 'agent', kind: 'error', message: msg });
          }
          if (thisRun.phase !== 'reveal') complete();
        });
      }

      read();
    }).catch(err => {
      if (thisRun.stopped || err.name === 'AbortError') return;
      const msg = `Network error: ${err.message}`;
      renderError(msg, content);
      record({ role: 'agent', kind: 'error', message: msg });
      complete();
    });
  });
}

// ---------------------------------------------------------------
// Events
// ---------------------------------------------------------------

function bindUi() {
  if (!inputForm || !queryInput || !submitBtn || !messagesEl) return;

  const initialEmpty = $('empty-state');
  if (initialEmpty) emptyStateTemplate = initialEmpty.cloneNode(true);

  inputForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (run) { stopRun(); return; }
    const query = queryInput.value.trim();
    if (!query) return;
    queryInput.value = '';
    await streamQuery(query);
  });

  document.addEventListener('click', async (e) => {
    const chip = e.target.closest('.suggestion-chip');
    if (!chip) return;
    const query = chip.dataset.query;
    if (!query || run) return;
    await streamQuery(query);
  });

  // Header actions + history drawer
  $('new-chat-btn')?.addEventListener('click', newChat);
  $('history-btn')?.addEventListener('click', () => {
    $('history-drawer')?.classList.contains('is-open') ? closeHistory() : openHistory();
  });
  $('history-close')?.addEventListener('click', closeHistory);
  $('history-overlay')?.addEventListener('click', closeHistory);
  $('history-new')?.addEventListener('click', newChat);
  $('history-clear')?.addEventListener('click', () => {
    if (window.confirm('Delete all saved conversations?')) clearAllChats();
  });
  $('history-list')?.addEventListener('click', (e) => {
    const item = e.target.closest('.history-item');
    const actionEl = e.target.closest('[data-action]');
    if (!item || !actionEl) return;
    const id = item.dataset.id;
    if (actionEl.dataset.action === 'delete') deleteChat(id);
    else openChat(id);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if ($('history-drawer')?.classList.contains('is-open')) closeHistory();
      else if (run) stopRun();
    }
  });

  // Restore previous session
  chats = loadChats();
  let lastActive = null;
  try { lastActive = localStorage.getItem(ACTIVE_KEY); } catch (_) { /* ignore */ }
  renderHistoryList();
  if (lastActive && getChat(lastActive)) {
    openChat(lastActive);
  }

  try {
    queryInput.focus();
  } catch (_) {
    /* Brave/private modes can throw on focus in some cases */
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bindUi);
} else {
  bindUi();
}
