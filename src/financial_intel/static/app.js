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

function setLoading(loading) {
  if (submitBtn) submitBtn.disabled = loading;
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

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function streamText(el, text, { cps = 42 } = {}) {
  const full = String(text || '');
  if (!full) return;
  if (prefersReducedMotion()) {
    el.textContent = full;
    return;
  }
  el.classList.add('is-streaming');
  el.textContent = '';
  // Stream by word for a smoother "uncovering" feel
  const parts = full.split(/(\s+)/);
  let shown = '';
  for (const part of parts) {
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

async function renderInsight(insight, content) {
  const syms = (insight.symbols || []).map(s =>
    `<span class="symbol-badge">${escapeHtml(s)}</span>`
  ).join('');

  const confClass = `confidence-${escapeHtml(insight.confidence || 'medium')}`;
  const confText  = (insight.confidence || 'medium').toUpperCase();
  const metrics = insight.key_metrics || [];
  const bull = insight.bull_case || [];
  const bear = insight.bear_case || [];
  const risks = insight.risks || [];
  const reduced = prefersReducedMotion();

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

// ---------------------------------------------------------------
// Core: stream query
// ---------------------------------------------------------------

async function streamQuery(query) {
  appendUserMessage(query);
  setLoading(true);

  const { chipsRow, content } = createAgentBubble();
  let currentChip = addChip(chipsRow, 'Parsing intent…');
  let gotTerminal = false;
  let finished = false;

  return new Promise((resolve) => {
    function complete() {
      if (finished) return;
      finished = true;
      setLoading(false);
      queryInput.focus();
      resolve();
    }

    // EventSource cannot POST — use fetch + ReadableStream for SSE.
    fetch('/api/v1/analyze/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify({ query }),
    }).then(response => {
      if (!response.ok) {
        renderError(`Server error ${response.status}`, content);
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
            // Uncover the card progressively; complete only after the reveal
            renderInsight(insight, content)
              .catch(() => {
                renderError('Failed to render insight.', content);
              })
              .finally(() => complete());
          } else {
            renderError('Received an empty insight from the server.', content);
            complete();
          }
          scrollToBottom();

        } else if (type === 'clarification') {
          gotTerminal = true;
          resolveChip(currentChip);
          renderClarification(payload.message || 'Could you clarify your question?', content);
          scrollToBottom();
          complete();

        } else if (type === 'error') {
          gotTerminal = true;
          resolveChip(currentChip);
          currentChip.className = 'chip error';
          renderError(payload.message || 'An error occurred.', content);
          scrollToBottom();
          complete();

        } else if (type === 'done') {
          resolveChip(currentChip);
          if (!gotTerminal) {
            renderError('Stream ended without a result. Try again.', content);
          }
          complete();
        }
      }

      function finish() {
        // Flush a trailing event that lacked a final blank line
        if (buffer.trim()) {
          processChunk(new TextEncoder().encode('\n\n'));
        }
        dispatchIfComplete();
        if (!finished) {
          if (!gotTerminal) {
            resolveChip(currentChip);
            renderError('Connection closed before a result arrived.', content);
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
          // Ignore transport errors after we already rendered a terminal result
          if (!finished && !gotTerminal) {
            resolveChip(currentChip);
            renderError('Connection lost.', content);
          }
          complete();
        });
      }

      read();
    }).catch(err => {
      renderError(`Network error: ${err.message}`, content);
      complete();
    });
  });
}

// ---------------------------------------------------------------
// Events
// ---------------------------------------------------------------

function bindUi() {
  if (!inputForm || !queryInput || !submitBtn || !messagesEl) return;

  inputForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = queryInput.value.trim();
    if (!query || submitBtn.disabled) return;
    queryInput.value = '';
    await streamQuery(query);
  });

  document.querySelectorAll('.suggestion-chip').forEach((chip) => {
    chip.addEventListener('click', async () => {
      const query = chip.dataset.query;
      if (!query || submitBtn.disabled) return;
      await streamQuery(query);
    });
  });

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
