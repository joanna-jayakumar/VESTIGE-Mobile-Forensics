/* VESTIGE Forensic Examination Workstation — Client Controller
 * Vanilla JS, offline-first, HTML-escaped rendering of all untrusted evidence fields.
 */
(function () {
  const S = {
    csrf: document.body.dataset.csrf || '',
    version: document.body.dataset.version || '1.0.0',
    cases: [],
    scenarios: [],
    schema: [],
    phone: null,
    modifiable: [],
    device: { mode: 'disconnected', files: [], log: [] },
    ports: { ports: [] },
    caseId: null,
    evidenceId: null,
    bundle: null,
    view: 'explorer',
    selectedKey: null,
    inspectorTab: 'details',
    // Explorer filters & pagination
    filter: { q: '', session: '', app: '', gesture: '', status: '', bookmarkedOnly: false },
    sort: { col: 'idx', dir: 1 },
    page: 1,
    pageSize: 50,
    // Timeline
    tlSession: '',
    tlApp: '',
    tlAxis: 'utc',
    // Replay
    rpSession: '',
    rpIndex: 0,
    rpSpeed: 1,
    rpTimer: null,
    // Touch analysis
    touchSession: '',
    touchApp: '',
    touchOverlay: true,
    // Lab
    labSession: '',
    labData: null,
    labSelectedLine: 0,
    // Device live poll timer
    devTimer: null,
    // Ground truth cache
    gtData: null,
  };

  const VIEW_TITLES = {
    explorer: 'Activity Records',
    timeline: 'Timeline Reconstruction',
    replay: 'Interaction Replay',
    touch: 'Touch & Gesture Analysis',
    deleted: 'Deleted Activity Reconstruction',
    integrity: 'Integrity Verification',
    anomalies: 'Anomaly Analysis',
    summary: 'Case Summary',
    notes: 'Investigator Notes',
    custody: 'Chain of Custody',
    reports: 'Forensic Reports',
    lab: 'Tampering Laboratory',
    device: 'Device Acquisition & Live Monitor',
    scenarios: 'Guided Investigation Scenarios',
  };

  const $ = (id) => document.getElementById(id);

  function esc(v) {
    if (v === null || v === undefined) return '';
    return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function fmtUtc(ms) {
    if (ms === null || ms === undefined) return 'Unsynced (null)';
    return new Date(ms).toISOString().replace('T', ' ').replace('Z', ' UTC');
  }

  function fmtUptime(ms) {
    if (ms === null || ms === undefined) return '—';
    return (ms / 1000).toFixed(3) + ' s';
  }

  function badgeHtml(state, label) {
    const cls = state === 'verified' ? 'badge-verified'
      : (state === 'failed' || state === 'ref_failed' || state === 'failure') ? 'badge-failure'
      : (state === 'warning' || state === 'consistent') ? 'badge-warning'
      : state === 'info' ? 'badge-info' : 'badge-neutral';
    const icon = state === 'verified' ? '&#10003;'
      : (state === 'failed' || state === 'ref_failed' || state === 'failure') ? '&#10007;'
      : (state === 'warning' || state === 'consistent') ? '!' : 'i';
    return `<span class="badge ${cls}"><span aria-hidden="true">${icon}</span> ${esc(label)}</span>`;
  }

  let toastTimer = null;
  function toast(msg) {
    const el = $('toast');
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add('hidden'), 3600);
  }

  async function api(url, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    if (opts.method && opts.method !== 'GET') headers['X-VESTIGE-Token'] = S.csrf;
    if (opts.json !== undefined) {
      headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.json);
      delete opts.json;
    }
    const res = await fetch(url, Object.assign({}, opts, { headers }));
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  function copyText(text, label) {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(() => toast(`Copied ${label || 'value'}`)).catch(() => {});
    }
  }

  function hashBlock(hex, label) {
    if (!hex) return '—';
    return `<span class="hash-full">${esc(hex)}</span> <button class="btn btn-xs" type="button" data-copy="${esc(hex)}" data-clabel="${esc(label || 'SHA-256')}">Copy</button>`;
  }

  function activeCase() { return S.cases.find(c => c.id === S.caseId) || null; }
  function activeEvidenceMeta() {
    const c = activeCase();
    return c ? (c.evidence || []).find(e => e.id === S.evidenceId) || null : null;
  }
  function selectedEvent() {
    if (!S.bundle || !S.selectedKey) return null;
    return S.bundle.events.find(e => e.key === S.selectedKey) || null;
  }
  function isBookmarked(key) {
    return Boolean(S.bundle && (S.bundle.bookmarks || []).some(b => b.event_key === key));
  }

  // ---------------- Bootstrap & Loading ----------------
  async function init() {
    try {
      const data = await api('/api/bootstrap');
      S.csrf = data.csrf_token || S.csrf;
      S.cases = data.cases || [];
      S.scenarios = data.scenarios || [];
      S.schema = data.schema || [];
      S.phone = data.phone;
      S.modifiable = data.modifiable_fields || [];
      S.device = data.device || S.device;
      S.ports = data.ports || S.ports;
      if (S.cases.length) {
        const savedCase = sessionStorage.getItem('vestige_case_id');
        const savedEv = sessionStorage.getItem('vestige_ev_id');
        const savedView = sessionStorage.getItem('vestige_view');
        const matchCase = S.cases.find(c => c.id === savedCase) || S.cases[0];
        S.caseId = matchCase.id;
        const matchEv = (matchCase.evidence || []).find(e => e.id === savedEv) || (matchCase.evidence || [])[0];
        if (matchEv) S.evidenceId = matchEv.id;
        if (savedView && VIEW_TITLES[savedView]) S.view = savedView;
      }
      renderChrome();
      if (S.caseId && S.evidenceId) await loadBundle(S.caseId, S.evidenceId);
      else renderView();
    } catch (err) {
      toast('Failed to initialize workspace: ' + err.message);
    }
  }

  async function refreshCases(keepSelection = true) {
    const data = await api('/api/cases');
    S.cases = data.cases || [];
    if (!keepSelection || !activeCase()) {
      S.caseId = S.cases[0] ? S.cases[0].id : null;
      S.evidenceId = S.cases[0] && S.cases[0].evidence[0] ? S.cases[0].evidence[0].id : null;
    }
    renderChrome();
  }

  async function loadBundle(caseId, evidenceId) {
    stopReplay();
    S.caseId = caseId;
    S.evidenceId = evidenceId;
    try {
      if (caseId) sessionStorage.setItem('vestige_case_id', caseId);
      if (evidenceId) sessionStorage.setItem('vestige_ev_id', evidenceId);
    } catch (_) {}
    S.gtData = null;
    S.labData = null;
    if (!caseId || !evidenceId) {
      S.bundle = null;
      S.selectedKey = null;
      renderChrome();
      renderView();
      return;
    }
    try {
      S.bundle = await api(`/api/cases/${caseId}/evidence/${evidenceId}/bundle`);
      S.selectedKey = S.bundle.events.length ? S.bundle.events[0].key : null;
      S.filter = { q: '', session: '', app: '', gesture: '', status: '', bookmarkedOnly: false };
      S.page = 1;
      S.tlSession = '';
      S.tlApp = '';
      S.tlAxis = S.bundle.events.some(e => e.utc_ms != null) ? 'utc' : 'uptime';
      S.rpSession = S.bundle.sessions[0] ? S.bundle.sessions[0].session_id : '';
      S.rpIndex = 0;
      S.touchSession = '';
      S.touchApp = '';
      S.labSession = S.bundle.sessions[0] ? S.bundle.sessions[0].session_id : '';
      renderChrome();
      renderView();
    } catch (err) {
      toast(err.message);
    }
  }

  // ---------------- Shell Chrome ----------------
  function renderChrome() {
    // Context dropdowns
    const cSel = $('ctxCaseSelect');
    if (!S.cases.length) {
      cSel.innerHTML = '<option value="">No case created</option>';
    } else {
      cSel.innerHTML = S.cases.map(c =>
        `<option value="${esc(c.id)}" ${c.id === S.caseId ? 'selected' : ''}>${esc(c.id)} — ${esc(c.name)}</option>`
      ).join('');
    }
    const eSel = $('ctxEvidenceSelect');
    const c = activeCase();
    const evs = c ? (c.evidence || []) : [];
    if (!evs.length) {
      eSel.innerHTML = '<option value="">No evidence acquired</option>';
    } else {
      eSel.innerHTML = evs.map(e =>
        `<option value="${esc(e.id)}" ${e.id === S.evidenceId ? 'selected' : ''}>${esc(e.id)} — ${esc(e.label)}</option>`
      ).join('');
    }
    const evMeta = activeEvidenceMeta();
    const isSyn = Boolean(evMeta && evMeta.synthetic);
    $('ctxSyntheticBadge').classList.toggle('hidden', !isSyn);
    $('syntheticBanner').classList.toggle('hidden', !isSyn);
    $('ctxViewLabel').textContent = VIEW_TITLES[S.view] || S.view;
    $('sidebarCaseId').textContent = S.caseId || '—';

    renderTree();
    renderStatusBar();
  }

  function renderTree() {
    const tree = $('caseTree');
    const c = activeCase();
    if (!c) {
      tree.innerHTML = `<div style="padding:12px;" class="muted">No active case.<br><br>
        <button class="btn btn-sm btn-primary" type="button" id="treeNewCase">Create First Case</button></div>`;
      const btn = $('treeNewCase');
      if (btn) btn.onclick = openNewCaseModal;
      return;
    }
    const b = S.bundle;
    const evCount = b ? b.events.length : 0;
    const delStats = b ? b.deletion_stats : null;
    const delCount = delStats ? delStats.objects_with_deletion_activity : 0;
    const anomCount = b ? b.anomalies.indicators.length : 0;
    const noteCount = b ? b.notes.length : 0;
    const repCount = b ? b.reports.length : 0;

    let html = `<div class="tree-section-label">${esc(c.id)} · ${esc(c.name)}</div>`;
    html += `<div class="tree-section-label" style="margin-top:4px;">Evidence Sources</div>`;
    if (!(c.evidence || []).length) {
      html += `<div class="muted" style="padding:4px 16px;font-size:12px;">No evidence acquired</div>`;
    } else {
      (c.evidence || []).forEach(ev => {
        const isAct = ev.id === S.evidenceId;
        html += `<button class="tree-item indent-1 ${isAct && S.view === 'explorer' ? 'active' : ''}" data-pick-ev="${esc(ev.id)}">
          <span class="truncate">${esc(ev.id)}: ${esc(ev.label)}</span></button>`;
        if (isAct && b && b.sessions) {
          b.sessions.forEach(s => {
            const actSess = S.view === 'explorer' && S.filter.session === s.session_id;
            html += `<button class="tree-item indent-2 ${actSess ? 'active' : ''}" data-pick-session="${esc(s.session_id)}">
              <span class="mono-xs">${esc(s.session_id)}</span>
              <span class="count-tag">${s.event_count}</span></button>`;
          });
        }
      });
    }

    const navItem = (id, label, count) =>
      `<button class="tree-item indent-1 ${S.view === id ? 'active' : ''}" data-nav="${id}">
        <span>${label}</span>${count !== undefined ? `<span class="count-tag">${count}</span>` : ''}
      </button>`;

    html += `<div class="tree-section-label" style="margin-top:8px;">Examination</div>`;
    html += navItem('explorer', 'Activity records', evCount);
    html += navItem('timeline', 'Timeline reconstruction');
    html += navItem('replay', 'Screen replay');
    html += navItem('touch', 'Touch analysis');
    html += navItem('deleted', 'Deleted activity', delCount);
    html += navItem('integrity', 'Integrity verification');
    html += navItem('anomalies', 'Anomaly analysis', anomCount);
    html += navItem('summary', 'Case summary');

    html += `<div class="tree-section-label" style="margin-top:8px;">Case &amp; Tools</div>`;
    html += navItem('notes', 'Investigator notes', noteCount);
    html += navItem('custody', 'Chain of custody');
    html += navItem('reports', 'Reports', repCount);
    html += navItem('lab', 'Tampering laboratory');
    html += navItem('device', 'Device acquisition');
    html += navItem('scenarios', 'Guided scenarios');

    tree.innerHTML = html;
    tree.querySelectorAll('[data-nav]').forEach(btn => {
      btn.onclick = () => switchView(btn.dataset.nav);
    });
    tree.querySelectorAll('[data-pick-ev]').forEach(btn => {
      btn.onclick = () => { S.view = 'explorer'; loadBundle(S.caseId, btn.dataset.pickEv); };
    });
    tree.querySelectorAll('[data-pick-session]').forEach(btn => {
      btn.onclick = () => {
        S.filter.session = (S.filter.session === btn.dataset.pickSession) ? '' : btn.dataset.pickSession;
        S.page = 1;
        switchView('explorer');
      };
    });
  }

  function renderStatusBar() {
    const b = S.bundle;
    $('stLoaded').textContent = b ? `Evidence: ${b.evidence.id} (${b.events.length} events)` : 'Evidence: Not loaded';
    $('stSource').textContent = b ? `Source: ${b.evidence.synthetic ? 'Synthetic' : b.evidence.source_type}` : 'Source: —';
    const sel = selectedEvent();
    $('stSelected').textContent = b ? `Selected: ${sel ? sel.event_id : 'None'} (${b.events.length} total)` : 'Selected: 0 / 0';
    $('stIntegrity').textContent = b ? `Integrity: ${b.verification.overall_label}` : 'Integrity: —';
    const d = S.device;
    $('stDevice').textContent = d.mode === 'disconnected' ? 'Device: Disconnected'
      : d.mode === 'simulated' ? 'Device: Simulated (VSP/1)' : `Device: ${d.port} (VSP/1)`;
  }

  function switchView(view) {
    if (S.view === 'replay' && view !== 'replay') stopReplay();
    if (S.view === 'device' && view !== 'device') stopDevPoll();
    S.view = view;
    try { sessionStorage.setItem('vestige_view', view); } catch (_) {}
    renderChrome();
    renderView();
  }

  function stopDevPoll() {
    if (S.devTimer) { clearInterval(S.devTimer); S.devTimer = null; }
  }

  // ---------------- View Dispatcher ----------------
  function renderView() {
    const host = $('viewContainer');
    const needsEvidence = !['device', 'scenarios'].includes(S.view);
    if (!S.caseId) {
      host.innerHTML = `<div class="empty-state">
        <h2>VESTIGE Forensic Examination Workstation</h2>
        <p>No forensic case is currently open. Create a case to begin acquiring evidence, examining synthetic validation datasets, or connecting to an ESP32-S3 simulator.</p>
        <div class="empty-actions">
          <button class="btn btn-primary" type="button" id="emptyNewCase">Create Case</button>
          <button class="btn" type="button" id="emptyDevice">Open Device Monitor</button>
        </div></div>`;
      $('emptyNewCase').onclick = openNewCaseModal;
      $('emptyDevice').onclick = () => switchView('device');
      return;
    }
    if (needsEvidence && !S.bundle) {
      host.innerHTML = `<div class="empty-state">
        <h2>No Evidence Acquired in ${esc(S.caseId)}</h2>
        <p>Acquire logical JSONL files from the physical ESP32-S3 simulator via USB serial (VSP/1), import local JSON Lines evidence files, or load a reproducible synthetic validation scenario.</p>
        <div class="empty-actions">
          <button class="btn btn-primary" type="button" id="emptyAcquire">Acquire / Import Evidence</button>
          <button class="btn" type="button" id="emptyDev">Device Acquisition</button>
        </div></div>`;
      $('emptyAcquire').onclick = openAcquireModal;
      $('emptyDev').onclick = () => switchView('device');
      return;
    }

    const renderers = {
      explorer: renderExplorer,
      timeline: renderTimelineView,
      replay: renderReplayView,
      touch: renderTouchView,
      deleted: renderDeletedView,
      integrity: renderIntegrityView,
      anomalies: renderAnomaliesView,
      summary: renderSummaryView,
      notes: renderNotesView,
      custody: renderCustodyView,
      reports: renderReportsView,
      lab: renderLabView,
      device: renderDeviceView,
      scenarios: renderScenariosView,
    };
    (renderers[S.view] || renderExplorer)(host);
  }

  // =========================================================================
  // 1. EVIDENCE EXPLORER (Default Evidence-First View)
  // =========================================================================
  function filteredEvents() {
    const evs = (S.bundle && S.bundle.events) || [];
    const f = S.filter;
    const q = f.q.trim().toLowerCase();
    const out = evs.filter(e => {
      if (f.session && e.session_id !== f.session) return false;
      if (f.app && e.app !== f.app) return false;
      if (f.gesture && (e.gesture || '') !== f.gesture) return false;
      if (f.status && e.integrity.state !== f.status) return false;
      if (f.bookmarkedOnly && !isBookmarked(e.key)) return false;
      if (q) {
        const hay = `${e.event_id} ${e.event_type} ${e.app} ${e.action || ''} ${e.object_id || ''} ${e.screen || ''} ${e.detail || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const { col, dir } = S.sort;
    out.sort((a, b) => {
      const av = col === 'status' ? a.integrity.state : (a[col] ?? '');
      const bv = col === 'status' ? b.integrity.state : (b[col] ?? '');
      if (av < bv) return -dir;
      if (av > bv) return dir;
      return a.idx - b.idx;
    });
    return out;
  }

  function renderExplorer(host) {
    const b = S.bundle;
    const sessions = b.sessions.map(s => s.session_id);
    const apps = [...new Set(b.events.map(e => e.app))].sort();
    const gestures = [...new Set(b.events.map(e => e.gesture).filter(Boolean))].sort();

    host.innerHTML = `<div class="explorer-split">
      <div class="explorer-top">
        <div class="filter-bar">
          <input type="text" id="expSearch" placeholder="Search ID, action, object, screen…" value="${esc(S.filter.q)}" style="width:210px;">
          <select id="expSession"><option value="">All sessions</option>${sessions.map(s => `<option value="${esc(s)}" ${S.filter.session === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
          <select id="expApp"><option value="">All apps</option>${apps.map(a => `<option value="${esc(a)}" ${S.filter.app === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select>
          <select id="expGesture"><option value="">All gestures</option>${gestures.map(g => `<option value="${esc(g)}" ${S.filter.gesture === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}</select>
          <select id="expStatus">
            <option value="">All integrity</option>
            <option value="verified" ${S.filter.status === 'verified' ? 'selected' : ''}>Verified</option>
            <option value="consistent" ${S.filter.status === 'consistent' ? 'selected' : ''}>Chain consistent</option>
            <option value="failed" ${S.filter.status === 'failed' ? 'selected' : ''}>Failure</option>
            <option value="ref_failed" ${S.filter.status === 'ref_failed' ? 'selected' : ''}>Reference mismatch</option>
          </select>
          <label style="font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;">
            <input type="checkbox" id="expBookmarked" ${S.filter.bookmarkedOnly ? 'checked' : ''}> <span id="expBmLabel">Bookmarked (${(b.bookmarks || []).length})</span>
          </label>
          <button class="btn btn-xs" id="expReset" type="button">Reset</button>
          <button class="btn btn-xs" id="expCsv" type="button" style="margin-left:auto;">Export CSV</button>
        </div>
        <div class="table-wrap" id="expTableWrap"></div>
        <div class="pagination-bar" id="expPager"></div>
      </div>
      <div class="explorer-bottom">
        <div class="inspector-pane" id="inspectorPane"></div>
        <div class="phone-pane">
          <div class="phone-frame">
            <canvas id="expPhoneCanvas" width="240" height="320" style="width:216px;height:288px;"></canvas>
            <div class="phone-caption">RECONSTRUCTION · NOT A SCREENSHOT</div>
          </div>
          <div class="mono-xs muted" id="expPhoneNote" style="margin-top:6px;text-align:center;"></div>
        </div>
      </div>
    </div>`;

    $('expSearch').oninput = (e) => { S.filter.q = e.target.value; S.page = 1; drawExplorerTable(); };
    $('expSession').onchange = (e) => { S.filter.session = e.target.value; S.page = 1; drawExplorerTable(); renderTree(); };
    $('expApp').onchange = (e) => { S.filter.app = e.target.value; S.page = 1; drawExplorerTable(); };
    $('expGesture').onchange = (e) => { S.filter.gesture = e.target.value; S.page = 1; drawExplorerTable(); };
    $('expStatus').onchange = (e) => { S.filter.status = e.target.value; S.page = 1; drawExplorerTable(); };
    $('expBookmarked').onchange = (e) => { S.filter.bookmarkedOnly = e.target.checked; S.page = 1; drawExplorerTable(); };
    $('expReset').onclick = () => {
      S.filter = { q: '', session: '', app: '', gesture: '', status: '', bookmarkedOnly: false };
      S.page = 1;
      renderExplorer(host);
    };
    $('expCsv').onclick = () => {
      const qs = S.filter.session ? `?session_id=${encodeURIComponent(S.filter.session)}` : '';
      window.location.href = `/api/cases/${S.caseId}/evidence/${S.evidenceId}/export.csv${qs}`;
    };

    drawExplorerTable();
    drawInspector();
  }

  function drawExplorerTable() {
    const rows = filteredEvents();
    const totalPages = Math.max(1, Math.ceil(rows.length / S.pageSize));
    if (S.page > totalPages) S.page = totalPages;
    const start = (S.page - 1) * S.pageSize;
    const slice = rows.slice(start, start + S.pageSize);

    const arrow = (c) => S.sort.col === c ? (S.sort.dir === 1 ? ' ▲' : ' ▼') : '';
    const th = (c, label) => `<th class="sortable" data-sort="${c}">${label}${arrow(c)}</th>`;

    const wrap = $('expTableWrap');
    if (!rows.length) {
      wrap.innerHTML = `<div style="padding:20px;" class="muted">No evidence records match the current filter criteria.</div>`;
    } else {
      wrap.innerHTML = `<table class="data-table">
        <thead><tr>
          <th style="width:26px;" title="Bookmark">BM</th>
          ${th('seq', 'Seq')}
          ${th('event_id', 'Event ID')}
          ${th('utc_ms', 'Timestamp (UTC / Uptime)')}
          ${th('app', 'Application')}
          ${th('gesture', 'Gesture')}
          ${th('action', 'Recorded Action')}
          ${th('object_id', 'Object')}
          ${th('status', 'Integrity Status')}
        </tr></thead>
        <tbody>${slice.map(e => {
          const bm = isBookmarked(e.key);
          const sel = e.key === S.selectedKey;
          const ts = e.utc_ms != null ? fmtUtc(e.utc_ms) : `Uptime ${fmtUptime(e.uptime_ms)} (unsynced)`;
          return `<tr class="selectable ${sel ? 'selected' : ''}" data-key="${esc(e.key)}">
            <td><button class="btn btn-xs" data-bm="${esc(e.key)}" title="Toggle bookmark" style="padding:0 4px;">${bm ? '★' : '☆'}</button></td>
            <td class="mono">${e.seq}</td>
            <td class="mono">${esc(e.event_id)}</td>
            <td class="mono-xs">${esc(ts)}</td>
            <td>${esc(e.app)}</td>
            <td class="mono-xs">${esc(e.gesture || '—')}</td>
            <td>${esc(e.event_type)}${e.action ? ` · <span class="muted">${esc(e.action)}</span>` : ''}</td>
            <td class="mono-xs">${esc(e.object_id || '—')}</td>
            <td>${badgeHtml(e.integrity.state, e.integrity.label)}</td>
          </tr>`;
        }).join('')}</tbody>
      </table>`;

      wrap.querySelectorAll('th[data-sort]').forEach(el => {
        el.onclick = () => {
          const col = el.dataset.sort;
          S.sort = { col, dir: S.sort.col === col ? -S.sort.dir : 1 };
          drawExplorerTable();
        };
      });
      wrap.querySelectorAll('tr[data-key]').forEach(tr => {
        tr.onclick = (ev) => {
          if (ev.target.closest('[data-bm]')) return;
          S.selectedKey = tr.dataset.key;
          drawExplorerTable();
          drawInspector();
          renderStatusBar();
        };
      });
      wrap.querySelectorAll('[data-bm]').forEach(btn => {
        btn.onclick = (ev) => { ev.stopPropagation(); toggleBookmark(btn.dataset.bm); };
      });
    }

    $('expPager').innerHTML = `<span>Showing ${rows.length ? start + 1 : 0}–${Math.min(start + S.pageSize, rows.length)} of ${rows.length} matching records (${S.bundle.events.length} total)</span>
      <span style="display:flex;gap:6px;align-items:center;">
        <button class="btn btn-xs" id="pgPrev" ${S.page <= 1 ? 'disabled' : ''}>Prev</button>
        <span class="mono-xs">Page ${S.page} / ${totalPages}</span>
        <button class="btn btn-xs" id="pgNext" ${S.page >= totalPages ? 'disabled' : ''}>Next</button>
      </span>`;
    $('pgPrev').onclick = () => { S.page = Math.max(1, S.page - 1); drawExplorerTable(); };
    $('pgNext').onclick = () => { S.page = Math.min(totalPages, S.page + 1); drawExplorerTable(); };
  }

  function deletedBefore(ev) {
    const del = new Set();
    if (!S.bundle || !ev) return del;
    for (const r of S.bundle.events) {
      if (r.session_id === ev.session_id && r.idx < ev.idx && r.event_type === 'OBJECT_DELETE' && r.object_id) {
        del.add(r.object_id);
      }
    }
    return del;
  }

  function drawInspector() {
    const pane = $('inspectorPane');
    if (!pane) return;
    const ev = selectedEvent();
    const canvas = $('expPhoneCanvas');
    const noteEl = $('expPhoneNote');
    if (!ev) {
      pane.innerHTML = '<div style="padding:16px;" class="muted">Select an evidence record to inspect its fields and reconstructed screen.</div>';
      if (canvas && S.phone) VestigePhone.render(canvas, S.phone, null, new Set());
      if (noteEl) noteEl.textContent = '';
      return;
    }
    if (canvas && S.phone) VestigePhone.render(canvas, S.phone, ev, deletedBefore(ev));
    if (noteEl) {
      const moved = ev.touch_x0 != null && ev.touch_x1 != null && Math.hypot(ev.touch_x1 - ev.touch_x0, ev.touch_y1 - ev.touch_y0) > 5;
      noteEl.textContent = moved
        ? `Screen: ${ev.screen || '—'} · Dashed path = linear approximation`
        : `Screen: ${ev.screen || '—'}`;
    }

    const bm = isBookmarked(ev.key);
    const evNotes = (S.bundle.notes || []).filter(n => n.event_key === ev.key);

    let body = '';
    if (S.inspectorTab === 'details') {
      const kv = (k, v, mono = false, copy = false) => v === null || v === undefined || v === '' ? '' :
        `<div class="kv-item"><div class="kv-key">${k}</div><div class="kv-val ${mono ? 'mono-xs' : ''}">${esc(v)}${copy ? ` <button class="btn btn-xs" data-copy="${esc(v)}" data-clabel="${k}" style="padding:0 4px;">Copy</button>` : ''}</div></div>`;
      body = `<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
        ${badgeHtml(ev.integrity.state, ev.integrity.label)}
        <button class="btn btn-xs" id="insBm">${bm ? 'Remove Bookmark' : 'Bookmark Event'}</button>
        <button class="btn btn-xs" id="insReplay">Open in Replay</button>
        <button class="btn btn-xs" id="insCopyId" data-copy="${esc(ev.event_id)}" data-clabel="Event ID">Copy ID</button>
      </div>
      <div class="kv-grid">
        ${kv('Event ID', ev.event_id, true)}
        ${kv('Session / Seq', `${ev.session_id} · #${ev.seq} (line ${ev.line_no})`, true)}
        ${kv('Event Type', ev.event_type)}
        ${kv('Application', ev.app)}
        ${kv('Action', ev.action)}
        ${kv('Outcome', ev.outcome)}
        ${kv('Previous Screen', ev.prev_screen, true)}
        ${kv('Current Screen', ev.screen, true)}
        ${kv('Object ID', ev.object_id, true)}
        ${kv('Recorded UTC', fmtUtc(ev.utc_ms), true)}
        ${kv('Monotonic Uptime', `${ev.uptime_ms} ms (${fmtUptime(ev.uptime_ms)})`, true)}
        ${kv('Clock / Source', `${ev.clock_sync} (${ev.ts_source})`, true)}
        ${kv('Gesture', ev.gesture, true)}
        ${ev.touch_x0 != null ? kv('Touch Start -> End', `(${ev.touch_x0}, ${ev.touch_y0}) -> (${ev.touch_x1}, ${ev.touch_y1}) px`, true) : ''}
        ${ev.duration_ms != null ? kv('Duration / Distance / Speed', `${ev.duration_ms} ms · ${ev.distance_px} px · ${ev.speed_pxps} px/s`, true) : ''}
        ${ev.direction_deg != null ? kv('Direction', `${ev.direction_deg}° (0=right, 90=down)`, true) : ''}
        ${kv('Detail', ev.detail, true)}
      </div>
      <details style="margin-top:10px;">
        <summary style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent);">Cryptographic &amp; Device Metadata</summary>
        <div class="kv-grid" style="margin-top:6px;">
          ${kv('Device ID', ev.device_id, true)}
          ${kv('Firmware / Schema', `${ev.firmware_version} · schema ${ev.schema_version}`, true)}
          ${kv('Boot ID', ev.boot_id, true)}
          ${kv('Event Hash (SHA-256)', ev.hash, true, true)}
          ${kv('Previous Hash', ev.prev_hash, true, true)}
        </div>
      </details>`;
    } else if (S.inspectorTab === 'json') {
      const clean = Object.assign({}, ev);
      delete clean.integrity; delete clean.idx; delete clean.key; delete clean.line_no; delete clean.file;
      body = `<pre class="raw-json">${esc(JSON.stringify(clean, null, 2))}</pre>`;
    } else if (S.inspectorTab === 'notes') {
      body = `<div style="margin-bottom:8px;">
        <textarea id="evNoteText" rows="2" style="width:100%;" placeholder="Record an investigator observation for ${esc(ev.event_id)}…"></textarea>
        <div style="margin-top:4px;display:flex;justify-content:flex-end;">
          <button class="btn btn-xs btn-primary" id="evNoteSave" type="button">Save Event Note</button>
        </div>
      </div>` + (evNotes.length ? evNotes.map(n =>
        `<div style="border-top:1px solid var(--border);padding:6px 0;">
          <div class="mono-xs muted">${esc(n.created_utc)} · ${esc(n.author)}</div>
          <div>${esc(n.body)}</div>
        </div>`).join('') : '<div class="muted">No notes attached to this event.</div>');
    }

    pane.innerHTML = `<div class="tabs">
      <button class="tab-btn ${S.inspectorTab === 'details' ? 'active' : ''}" data-itab="details">Parsed Event</button>
      <button class="tab-btn ${S.inspectorTab === 'json' ? 'active' : ''}" data-itab="json">Raw JSON</button>
      <button class="tab-btn ${S.inspectorTab === 'notes' ? 'active' : ''}" data-itab="notes">Notes (${evNotes.length})</button>
    </div><div class="inspector-body">${body}</div>`;

    pane.querySelectorAll('[data-itab]').forEach(b => {
      b.onclick = () => { S.inspectorTab = b.dataset.itab; drawInspector(); };
    });
    pane.querySelectorAll('[data-copy]').forEach(b => {
      b.onclick = () => copyText(b.dataset.copy, b.dataset.clabel);
    });
    if ($('insBm')) $('insBm').onclick = () => toggleBookmark(ev.key);
    if ($('insReplay')) $('insReplay').onclick = () => {
      S.rpSession = ev.session_id;
      const sevs = S.bundle.events.filter(x => x.session_id === ev.session_id);
      S.rpIndex = Math.max(0, sevs.findIndex(x => x.key === ev.key));
      switchView('replay');
    };
    if ($('evNoteSave')) $('evNoteSave').onclick = async () => {
      const txt = $('evNoteText').value.trim();
      if (!txt) return;
      try {
        const res = await api(`/api/cases/${S.caseId}/notes`, {
          method: 'POST',
          json: { body: txt, author: activeCase().investigator, evidence_id: S.evidenceId, event_key: ev.key, event_id: ev.event_id }
        });
        S.bundle.notes = res.notes;
        if (res.custody) S.bundle.custody = res.custody;
        toast('Event note saved');
        drawInspector();
        renderTree();
      } catch (err) { toast(err.message); }
    };
  }

  async function toggleBookmark(key) {
    const ev = S.bundle.events.find(e => e.key === key);
    if (!ev) return;
    try {
      const method = isBookmarked(key) ? 'DELETE' : 'POST';
      const res = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/bookmarks`, {
        method,
        json: { event_key: key, event_id: ev.event_id, label: `${ev.event_type} (${ev.app})` }
      });
      S.bundle.bookmarks = res.bookmarks;
      if (res.custody) S.bundle.custody = res.custody;
      if ($('expBmLabel')) $('expBmLabel').textContent = `Bookmarked (${S.bundle.bookmarks.length})`;
      drawExplorerTable();
      drawInspector();
      renderTree();
    } catch (err) { toast(err.message); }
  }

  // =========================================================================
  // 2. TIMELINE RECONSTRUCTION
  // =========================================================================
  function renderTimelineView(host) {
    const b = S.bundle;
    const sessions = b.sessions.map(s => s.session_id);
    const apps = [...new Set(b.events.map(e => e.app))].sort();
    const hasUtc = b.events.some(e => e.utc_ms != null);
    const hasUnsync = b.events.some(e => e.utc_ms == null);

    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Timeline Reconstruction</h1>
      <p class="view-subtitle">Multi-track horizontal forensic timeline. Click any event marker to inspect details.</p></div>
    </div>
    <div class="filter-bar">
      <label class="ctx-label">Session</label>
      <select id="tlSess"><option value="">All sessions</option>${sessions.map(s => `<option value="${esc(s)}" ${S.tlSession === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <label class="ctx-label">App</label>
      <select id="tlApp"><option value="">All apps</option>${apps.map(a => `<option value="${esc(a)}" ${S.tlApp === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select>
      <label class="ctx-label">Ordering Axis</label>
      <select id="tlAxis">
        <option value="utc" ${S.tlAxis === 'utc' ? 'selected' : ''} ${!hasUtc ? 'disabled' : ''}>Recorded UTC Timestamp</option>
        <option value="uptime" ${S.tlAxis === 'uptime' ? 'selected' : ''}>Monotonic Uptime (reconstructed)</option>
        <option value="seq" ${S.tlAxis === 'seq' ? 'selected' : ''}>Sequence Order (reconstructed)</option>
      </select>
    </div>
    <div class="view-scroll">
      ${hasUnsync ? `<div class="notice-box warn"><strong>Clock Synchronisation Notice:</strong> Some or all events have unsynchronised wall-clock timestamps (<span class="mono-xs">utc_ms = null</span>). Use <strong>Monotonic Uptime</strong> or <strong>Sequence Order</strong> to inspect complete ordering without fabricating wall-clock time.</div>` : ''}
      <div class="chart-box" id="tlPlot" style="min-height:380px;"></div>
      <div class="panel" style="margin-top:12px;">
        <div class="panel-header"><h2 class="panel-title">Selected Timeline Event</h2>
          <button class="btn btn-xs" id="tlJumpExp">View in Activity Records</button></div>
        <div style="padding:10px 12px;" id="tlDetail">Click a marker on the timeline to inspect an event.</div>
      </div>
    </div>`;

    const redraw = () => {
      const evs = b.events.filter(e => (!S.tlSession || e.session_id === S.tlSession) && (!S.tlApp || e.app === S.tlApp));
      VestigeCharts.renderTimeline($('tlPlot'), evs, b.anomalies.indicators, S.tlAxis, (key) => {
        S.selectedKey = key;
        renderStatusBar();
        showTlDetail();
      });
      showTlDetail();
    };
    const showTlDetail = () => {
      const ev = selectedEvent();
      $('tlDetail').innerHTML = ev ? `<div class="kv-grid">
        <div class="kv-item"><div class="kv-key">Event ID</div><div class="kv-val mono-xs">${esc(ev.event_id)} (seq ${ev.seq})</div></div>
        <div class="kv-item"><div class="kv-key">Type / App</div><div class="kv-val">${esc(ev.event_type)} · ${esc(ev.app)}</div></div>
        <div class="kv-item"><div class="kv-key">Action / Object</div><div class="kv-val">${esc(ev.action || '—')} · ${esc(ev.object_id || '—')}</div></div>
        <div class="kv-item"><div class="kv-key">Recorded UTC</div><div class="kv-val mono-xs">${esc(fmtUtc(ev.utc_ms))}</div></div>
        <div class="kv-item"><div class="kv-key">Monotonic Uptime</div><div class="kv-val mono-xs">${ev.uptime_ms} ms</div></div>
        <div class="kv-item"><div class="kv-key">Integrity</div><div class="kv-val">${badgeHtml(ev.integrity.state, ev.integrity.label)}</div></div>
      </div>` : '<span class="muted">No event selected.</span>';
    };

    $('tlSess').onchange = (e) => { S.tlSession = e.target.value; redraw(); };
    $('tlApp').onchange = (e) => { S.tlApp = e.target.value; redraw(); };
    $('tlAxis').onchange = (e) => { S.tlAxis = e.target.value; redraw(); };
    $('tlJumpExp').onclick = () => switchView('explorer');
    redraw();
  }

  // =========================================================================
  // 3. INTERACTION REPLAY WORKSPACE
  // =========================================================================
  function stopReplay() {
    if (S.rpTimer) { clearInterval(S.rpTimer); S.rpTimer = null; }
  }

  function renderReplayView(host) {
    const b = S.bundle;
    const sessions = b.sessions.map(s => s.session_id);
    if (!S.rpSession && sessions.length) S.rpSession = sessions[0];
    const sevs = b.events.filter(e => e.session_id === S.rpSession);
    if (S.rpIndex >= sevs.length) S.rpIndex = Math.max(0, sevs.length - 1);

    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Interaction Replay</h1>
      <p class="view-subtitle">Step-by-step screen and touch reconstruction derived from logged evidence records.</p></div>
      <div style="display:flex;align-items:center;gap:8px;">
        <label class="ctx-label">Session</label>
        <select id="rpSess">${sessions.map(s => `<option value="${esc(s)}" ${s === S.rpSession ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      </div>
    </div>
    <div class="replay-layout">
      <div class="replay-stage">
        <div class="phone-frame">
          <canvas id="rpCanvas" width="240" height="320" style="width:288px;height:384px;"></canvas>
          <div class="phone-caption">RECONSTRUCTION · NOT A SCREENSHOT</div>
        </div>
        <div class="mono-xs muted" style="margin-top:8px;text-align:center;" id="rpApprox"></div>
      </div>
      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Reconstructed Event Details</h2>
          <span class="mono-xs muted" id="rpCounter">0 / 0</span></div>
        <div class="inspector-body" id="rpDetails"></div>
      </div>
    </div>
    <div class="replay-controls">
      <button class="btn btn-sm" id="rpPrev" type="button">Previous</button>
      <button class="btn btn-sm btn-primary" id="rpPlay" type="button">${S.rpTimer ? 'Pause' : 'Play'}</button>
      <button class="btn btn-sm" id="rpNext" type="button">Next</button>
      <input type="range" class="replay-scrubber" id="rpScrub" min="0" max="${Math.max(0, sevs.length - 1)}" value="${S.rpIndex}">
      <label class="ctx-label">Speed</label>
      <select id="rpSpeed">
        ${[0.5, 1, 2, 4].map(sp => `<option value="${sp}" ${S.rpSpeed === sp ? 'selected' : ''}>${sp}x</option>`).join('')}
      </select>
    </div>`;

    const drawFrame = () => {
      const ev = sevs[S.rpIndex] || null;
      if (ev) { S.selectedKey = ev.key; renderStatusBar(); }
      VestigePhone.render($('rpCanvas'), S.phone, ev, deletedBefore(ev));
      $('rpScrub').value = S.rpIndex;
      $('rpCounter').textContent = sevs.length ? `${S.rpIndex + 1} / ${sevs.length}` : '0 / 0';
      const moved = ev && ev.touch_x0 != null && ev.touch_x1 != null && Math.hypot(ev.touch_x1 - ev.touch_x0, ev.touch_y1 - ev.touch_y0) > 5;
      $('rpApprox').textContent = moved
        ? 'Connecting dashed line is a linear approximation between recorded start and end coordinates.'
        : 'Displayed UI state is reconstructed from logged screen and object identifiers.';
      $('rpDetails').innerHTML = ev ? `<div style="margin-bottom:10px;">${badgeHtml(ev.integrity.state, ev.integrity.label)}</div>
        <div class="kv-grid">
          <div class="kv-item"><div class="kv-key">Event ID</div><div class="kv-val mono-xs">${esc(ev.event_id)}</div></div>
          <div class="kv-item"><div class="kv-key">Sequence</div><div class="kv-val mono-xs">#${ev.seq}</div></div>
          <div class="kv-item"><div class="kv-key">Event Type</div><div class="kv-val">${esc(ev.event_type)}</div></div>
          <div class="kv-item"><div class="kv-key">Application</div><div class="kv-val">${esc(ev.app)}</div></div>
          <div class="kv-item"><div class="kv-key">Screen Transition</div><div class="kv-val mono-xs">${esc(ev.prev_screen || '—')} → ${esc(ev.screen || '—')}</div></div>
          <div class="kv-item"><div class="kv-key">Action</div><div class="kv-val">${esc(ev.action || '—')} (${esc(ev.outcome || '—')})</div></div>
          <div class="kv-item"><div class="kv-key">Object</div><div class="kv-val mono-xs">${esc(ev.object_id || '—')}</div></div>
          <div class="kv-item"><div class="kv-key">Recorded UTC</div><div class="kv-val mono-xs">${esc(fmtUtc(ev.utc_ms))}</div></div>
          <div class="kv-item"><div class="kv-key">Monotonic Uptime</div><div class="kv-val mono-xs">${ev.uptime_ms} ms</div></div>
          <div class="kv-item"><div class="kv-key">Gesture</div><div class="kv-val mono-xs">${esc(ev.gesture || '—')}</div></div>
          ${ev.touch_x0 != null ? `<div class="kv-item"><div class="kv-key">Coordinates</div><div class="kv-val mono-xs">(${ev.touch_x0},${ev.touch_y0}) → (${ev.touch_x1},${ev.touch_y1})</div></div>` : ''}
          ${ev.duration_ms != null ? `<div class="kv-item"><div class="kv-key">Duration / Speed</div><div class="kv-val mono-xs">${ev.duration_ms} ms · ${ev.distance_px} px · ${ev.speed_pxps} px/s</div></div>` : ''}
        </div>` : '<p class="muted">No events in this session.</p>';
    };

    $('rpSess').onchange = (e) => { stopReplay(); S.rpSession = e.target.value; S.rpIndex = 0; renderReplayView(host); };
    $('rpPrev').onclick = () => { stopReplay(); $('rpPlay').textContent = 'Play'; S.rpIndex = Math.max(0, S.rpIndex - 1); drawFrame(); };
    $('rpNext').onclick = () => { stopReplay(); $('rpPlay').textContent = 'Play'; S.rpIndex = Math.min(sevs.length - 1, S.rpIndex + 1); drawFrame(); };
    $('rpScrub').oninput = (e) => { S.rpIndex = Number(e.target.value); drawFrame(); };
    $('rpSpeed').onchange = (e) => {
      S.rpSpeed = Number(e.target.value);
      if (S.rpTimer) { stopReplay(); $('rpPlay').click(); }
    };
    $('rpPlay').onclick = () => {
      if (S.rpTimer) { stopReplay(); $('rpPlay').textContent = 'Play'; return; }
      if (S.rpIndex >= sevs.length - 1) S.rpIndex = 0;
      $('rpPlay').textContent = 'Pause';
      S.rpTimer = setInterval(() => {
        if (S.rpIndex < sevs.length - 1) { S.rpIndex++; drawFrame(); }
        else { stopReplay(); if ($('rpPlay')) $('rpPlay').textContent = 'Play'; }
      }, Math.max(120, Math.round(700 / S.rpSpeed)));
    };
    drawFrame();
  }

  // =========================================================================
  // 4. TOUCH & GESTURE ANALYSIS
  // =========================================================================
  function renderTouchView(host) {
    const b = S.bundle;
    const sessions = b.sessions.map(s => s.session_id);
    const apps = [...new Set(b.events.filter(e => e.gesture).map(e => e.app))].sort();
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Touch &amp; Gesture Analysis</h1>
      <p class="view-subtitle">Coordinate density (240 × 320 px), gesture distributions, duration (ms), and swipe kinematics (px, px/s).</p></div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <label class="ctx-label">Session</label>
        <select id="touchSess"><option value="">All sessions</option>${sessions.map(s => `<option value="${esc(s)}" ${S.touchSession === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
        <label class="ctx-label">Application</label>
        <select id="touchApp"><option value="">All applications</option>${apps.map(a => `<option value="${esc(a)}" ${S.touchApp === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select>
        <label style="font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;">
          <input type="checkbox" id="touchOverlay" ${S.touchOverlay ? 'checked' : ''}> Screen layout overlay
        </label>
      </div>
    </div>
    <div class="view-scroll">
      <div id="touchCountNote" class="muted" style="font-size:12px;margin-bottom:8px;"></div>
      <div class="charts-grid">
        <div class="chart-box tall" id="chHeatmap"></div>
        <div class="chart-box" id="chGesture"></div>
        <div class="chart-box" id="chDuration"></div>
        <div class="chart-box" id="chSwipe"></div>
        <div class="chart-box" id="chApps"></div>
      </div>
    </div>`;

    const draw = () => {
      const touches = b.events.filter(e => e.gesture &&
        (!S.touchSession || e.session_id === S.touchSession) &&
        (!S.touchApp || e.app === S.touchApp));
      $('touchCountNote').textContent = `Showing ${touches.length} recorded touch interaction(s)` +
        (S.touchSession ? ` in session ${S.touchSession}` : '') +
        (S.touchApp ? ` for application '${S.touchApp}'` : '') + '.';
      VestigeCharts.renderTouchHeatmap($('chHeatmap'), touches, S.touchOverlay);
      VestigeCharts.renderGestureFreq($('chGesture'), touches);
      VestigeCharts.renderDurationHist($('chDuration'), touches);
      VestigeCharts.renderSwipeMetrics($('chSwipe'), touches);
      VestigeCharts.renderAppInteractions($('chApps'), touches);
    };
    $('touchSess').onchange = (e) => { S.touchSession = e.target.value; draw(); };
    $('touchApp').onchange = (e) => { S.touchApp = e.target.value; draw(); };
    $('touchOverlay').onchange = (e) => { S.touchOverlay = e.target.checked; draw(); };
    draw();
  }

  // =========================================================================
  // 5. DELETED ACTIVITY RECONSTRUCTION
  // =========================================================================
  function renderDeletedView(host) {
    const items = S.bundle.deleted || [];
    const ds = S.bundle.deletion_stats || { confirmed: 0, cancelled_only: 0, cancelled_attempts: 0, objects_with_deletion_activity: 0 };
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Deleted Activity Reconstruction</h1>
      <p class="view-subtitle">Synthetic messages, images, files and notes referenced in retained interaction records.</p></div>
      <div class="mono-xs">Confirmed: <strong>${ds.confirmed}</strong> · Cancelled attempts: <strong>${ds.cancelled_attempts}</strong> · Tracked objects: <strong>${items.length}</strong></div>
    </div>
    <div class="view-scroll">
      <div class="notice-box"><strong>Forensic Distinction:</strong> Confirmed deletions (${ds.confirmed}) and cancelled deletion attempts (${ds.cancelled_attempts}) are reconstructed strictly from retained interaction logs (<span class="mono-xs">OBJECT_DELETE</span>, <span class="mono-xs">OBJECT_VIEW</span>, touch events). This view does <strong>not</strong> recover deleted file contents or unallocated storage blocks.</div>
      <div class="panel">
        <table class="data-table">
          <thead><tr>
            <th>Session</th><th>Object ID</th><th>Type</th><th>Application</th><th>Status</th><th>Recorded Timestamp</th><th>Reconstructed Action</th><th>Events</th>
          </tr></thead>
          <tbody>${items.length ? items.map(o => {
            const refEv = o.deleted || o.cancelled[0] || o.events[0];
            const st = o.deleted ? 'failure' : o.cancelled.length ? 'warning' : 'info';
            return `<tr>
              <td class="mono-xs">${esc(o.session_id)}</td>
              <td class="mono">${esc(o.object_id)}</td>
              <td>${esc(o.object_type)}</td>
              <td>${esc(o.app)}</td>
              <td>${badgeHtml(st, o.status)}</td>
              <td class="mono-xs">${esc(refEv ? fmtUtc(refEv.utc_ms) : '—')}</td>
              <td>${esc(o.reconstruction)}</td>
              <td><button class="btn btn-xs" data-jump="${esc(refEv.key)}">Inspect (${o.events.length})</button></td>
            </tr>`;
          }).join('') : '<tr><td colspan="8" class="muted">No object activity records found.</td></tr>'}</tbody>
        </table>
      </div>
    </div>`;
    host.querySelectorAll('[data-jump]').forEach(btn => {
      btn.onclick = () => { S.selectedKey = btn.dataset.jump; switchView('explorer'); };
    });
  }

  // =========================================================================
  // 6. INTEGRITY VERIFICATION WORKSPACE
  // =========================================================================
  function renderIntegrityView(host) {
    const b = S.bundle;
    const v = b.verification;
    const cls = v.overall_state === 'verified' ? 'ok' : (v.overall_state === 'failed' || v.overall_state === 'ref_failed') ? 'fail' : 'warn';

    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Cryptographic Integrity Verification</h1>
      <p class="view-subtitle">SHA-256 file hashes, deterministic event-level hash chains, sequence checks, and trusted reference comparison.</p></div>
      <div>${badgeHtml(v.overall_state, v.overall_label)}</div>
    </div>
    <div class="view-scroll">
      <div class="notice-box ${cls}">
        <strong>Overall Assessment:</strong> ${esc(v.overall_label)}.
        ${b.reference.present
          ? `Trusted reference manifest present (<span class="mono-xs">${esc(b.reference.source)}</span>) — SHA-256: ${hashBlock(b.reference.sha256, 'Reference Manifest SHA-256')}`
          : '<strong>Missing trusted reference:</strong> No independently preserved reference manifest was supplied. Only internal hash-chain consistency can be verified; full-file replacement or recomputed chains cannot be detected without a trusted reference.'}
      </div>

      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header"><h2 class="panel-title">Preserved Evidence Files (Full SHA-256)</h2></div>
        <table class="data-table">
          <thead><tr><th>File</th><th>Session</th><th>Size (B)</th><th>Original Acquisition SHA-256</th><th>Working Copy Match</th><th>Trusted Reference</th></tr></thead>
          <tbody>${b.files.map(f => `<tr>
            <td class="mono-xs">${esc(f.filename)}</td>
            <td class="mono-xs">${esc(f.session_id)}</td>
            <td class="mono-xs">${f.size_bytes}</td>
            <td>${hashBlock(f.sha256_original, f.filename + ' SHA-256')}</td>
            <td>${badgeHtml(f.working_matches_original ? 'verified' : 'failed', f.working_matches_original ? 'Match' : 'MISMATCH')}</td>
            <td>${f.reference_present ? badgeHtml('info', 'Present') : badgeHtml('warning', 'Missing')}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>

      ${v.sessions.map(sv => {
        const firstBad = sv.internal.first_inconsistent;
        return `<div class="panel" style="margin-bottom:12px;">
          <div class="panel-header">
            <h2 class="panel-title">Session ${esc(sv.session_id || sv.filename)}</h2>
            ${badgeHtml(sv.state, sv.label)}
          </div>
          <div style="padding:10px 12px;">
            <div class="kv-grid" style="margin-bottom:10px;">
              <div class="kv-item"><div class="kv-key">Records Checked</div><div class="kv-val mono-xs">${sv.internal.records_checked}</div></div>
              <div class="kv-item"><div class="kv-key">Event Hashes Valid</div><div class="kv-val mono-xs">${sv.internal.hash_ok} / ${sv.internal.records_checked}</div></div>
              <div class="kv-item"><div class="kv-key">Chain Links Valid</div><div class="kv-val mono-xs">${sv.internal.links_ok} / ${sv.internal.records_checked}</div></div>
              <div class="kv-item"><div class="kv-key">First Inconsistent Event</div><div class="kv-val mono-xs">${firstBad ? `Line ${firstBad.line_no} (${firstBad.code})` : 'None'}</div></div>
              <div class="kv-item" style="grid-column:span 2;"><div class="kv-key">Genesis Hash (Full SHA-256)</div><div class="kv-val">${hashBlock(sv.internal.genesis_hash, 'Genesis SHA-256')}</div></div>
              ${sv.reference.present ? `<div class="kv-item" style="grid-column:span 2;"><div class="kv-key">Trusted Reference Comparison</div><div class="kv-val mono-xs">File: ${sv.reference.file_hash_match ? 'MATCH' : 'MISMATCH'} · Count: ${sv.reference.count_actual}/${sv.reference.count_expected} · Final Hash: ${sv.reference.final_hash_match ? 'MATCH' : 'MISMATCH'}<br>Expected Final: ${hashBlock(sv.reference.final_hash_expected, 'Expected Final SHA-256')}</div></div>` : ''}
            </div>
            <div class="ctx-label" style="margin-bottom:4px;">Hash-Chain Node Map (click a node to inspect record):</div>
            <div class="chain-strip">${sv.chain.map(n =>
              `<button class="chain-node ${n.codes.length ? 'bad' : 'ok'}" data-chain-key="${esc(sv.session_id)}:${n.line_no}" title="Line ${n.line_no} · seq ${n.seq} · ${n.codes.length ? n.codes.join(', ') : 'OK'}">${n.seq}</button>`
            ).join('')}</div>
            ${sv.findings.length ? `<table class="data-table" style="margin-top:10px;">
              <thead><tr><th>Line</th><th>Seq</th><th>Code</th><th>Severity</th><th>Explanation</th></tr></thead>
              <tbody>${sv.findings.map(f => `<tr>
                <td class="mono-xs">${f.line_no || '—'}</td>
                <td class="mono-xs">${f.seq || '—'}</td>
                <td class="mono-xs">${esc(f.code)}</td>
                <td>${badgeHtml(f.severity, f.severity)}</td>
                <td>${esc(f.message)}</td>
              </tr>`).join('')}</tbody>
            </table>` : '<div class="muted" style="margin-top:8px;font-size:12px;">No integrity anomalies detected in this session.</div>'}
          </div>
        </div>`;
      }).join('')}

      <div class="notice-box"><strong>Cryptographic Limitation:</strong> An unkeyed SHA-256 hash chain detects isolated edits, deletions, insertions, or reordering. However, an attacker with write access to the entire log file can recompute a fresh internally consistent chain. Independently preserved trusted references are required to detect full-file replacement or truncation. Hash chains alone do not prove authorship or user identity.</div>
    </div>`;

    host.querySelectorAll('[data-copy]').forEach(btn => { btn.onclick = () => copyText(btn.dataset.copy, 'SHA-256'); });
    host.querySelectorAll('[data-chain-key]').forEach(btn => {
      btn.onclick = () => { S.selectedKey = btn.dataset.chainKey; switchView('explorer'); };
    });
  }

  // =========================================================================
  // 7. ANOMALY ANALYSIS
  // =========================================================================
  function renderAnomaliesView(host) {
    const a = S.bundle.anomalies;
    const t = a.thresholds;
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Rule-Based Behavioural &amp; Structural Indicators</h1>
      <p class="view-subtitle">Configurable deterministic rules with transparent triggering explanations.</p></div>
    </div>
    <div class="view-scroll">
      <div class="notice-box">${esc(a.disclaimer)}</div>
      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header"><h2 class="panel-title">Detection Thresholds</h2>
          <button class="btn btn-xs btn-primary" id="btnReEval" type="button">Re-evaluate Rules</button></div>
        <div style="padding:10px 12px;display:flex;gap:12px;flex-wrap:wrap;align-items:end;">
          <div class="form-row" style="margin:0;"><label>Rapid interval (ms)</label><input type="number" id="thRapidMs" value="${t.rapid_interval_ms}" style="width:90px;"></div>
          <div class="form-row" style="margin:0;"><label>Rapid min run</label><input type="number" id="thRapidRun" value="${t.rapid_min_run}" style="width:80px;"></div>
          <div class="form-row" style="margin:0;"><label>Deletion burst count</label><input type="number" id="thDelCnt" value="${t.deletion_burst_count}" style="width:80px;"></div>
          <div class="form-row" style="margin:0;"><label>Deletion window (s)</label><input type="number" id="thDelWin" value="${t.deletion_burst_window_s}" style="width:80px;"></div>
          <div class="form-row" style="margin:0;"><label>App switch count</label><input type="number" id="thSwCnt" value="${t.app_switch_count}" style="width:80px;"></div>
          <div class="form-row" style="margin:0;"><label>App switch window (s)</label><input type="number" id="thSwWin" value="${t.app_switch_window_s}" style="width:80px;"></div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Triggered Indicators (${a.indicators.length})</h2></div>
        <table class="data-table">
          <thead><tr><th>ID</th><th>Session</th><th>Indicator</th><th>Severity</th><th>Seq Range</th><th>Explanation</th><th>Inspect</th></tr></thead>
          <tbody>${a.indicators.length ? a.indicators.map(ind => `<tr>
            <td class="mono-xs">${esc(ind.id)}</td>
            <td class="mono-xs">${esc(ind.session_id)}</td>
            <td><strong>${esc(ind.title)}</strong></td>
            <td>${badgeHtml(ind.severity, ind.severity)}</td>
            <td class="mono-xs">${ind.seq_range ? `${ind.seq_range[0]}–${ind.seq_range[1]}` : '—'}</td>
            <td>${esc(ind.explanation)}</td>
            <td>${ind.keys && ind.keys[0] ? `<button class="btn btn-xs" data-jump="${esc(ind.keys[0])}">Inspect</button>` : '—'}</td>
          </tr>`).join('') : '<tr><td colspan="7" class="muted">No indicators triggered under current thresholds.</td></tr>'}</tbody>
        </table>
      </div>
    </div>`;

    $('btnReEval').onclick = async () => {
      const qs = new URLSearchParams({
        rapid_interval_ms: $('thRapidMs').value,
        rapid_min_run: $('thRapidRun').value,
        deletion_burst_count: $('thDelCnt').value,
        deletion_burst_window_s: $('thDelWin').value,
        app_switch_count: $('thSwCnt').value,
        app_switch_window_s: $('thSwWin').value,
      });
      try {
        S.bundle.anomalies = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/anomalies?${qs}`);
        renderAnomaliesView(host);
        renderTree();
      } catch (err) { toast(err.message); }
    };
    host.querySelectorAll('[data-jump]').forEach(btn => {
      btn.onclick = () => { S.selectedKey = btn.dataset.jump; switchView('explorer'); };
    });
  }

  // =========================================================================
  // 8. CASE SUMMARY (Compact Tables, No Oversized KPI Grids)
  // =========================================================================
  function renderSummaryView(host) {
    const c = activeCase(), b = S.bundle;
    const allApps = [...new Set(b.sessions.flatMap(s => s.apps || []))];
    const ds = b.deletion_stats || { confirmed: 0, cancelled_attempts: 0, objects_with_deletion_activity: 0 };
    const bmCount = (b.bookmarks || []).length;
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Case Summary — ${esc(c.id)}</h1>
      <p class="view-subtitle">${esc(c.name)}</p></div>
      <div>${badgeHtml(b.verification.overall_state, b.verification.overall_label)}</div>
    </div>
    <div class="view-scroll">
      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header"><h2 class="panel-title">Case &amp; Evidence Metadata</h2></div>
        <table class="data-table">
          <tbody>
            <tr><td style="width:210px;"><strong>Case Identifier</strong></td><td class="mono-xs">${esc(c.id)}</td><td><strong>Lead Investigator</strong></td><td>${esc(c.investigator)}</td></tr>
            <tr><td><strong>Evidence Item</strong></td><td class="mono-xs">${esc(b.evidence.id)} — ${esc(b.evidence.label)}</td><td><strong>Acquisition Method</strong></td><td>${esc(b.evidence.method)}</td></tr>
            <tr><td><strong>Source</strong></td><td>${esc(b.evidence.source_description || '—')}</td><td><strong>Acquired (UTC)</strong></td><td class="mono-xs">${esc(b.evidence.acquired_utc)}</td></tr>
            <tr><td><strong>Total Parsed Events</strong></td><td class="mono-xs">${b.events.length} across ${b.sessions.length} session(s)</td><td><strong>Applications Opened</strong></td><td>${esc(allApps.join(', ') || 'None')}</td></tr>
            <tr><td><strong>Deletion Activity</strong></td><td class="mono-xs">${ds.confirmed} confirmed · ${ds.cancelled_attempts} cancelled attempt(s)</td><td><strong>Bookmarks / Indicators</strong></td><td class="mono-xs">${bmCount} bookmarked · ${b.anomalies.indicators.length} indicator(s)</td></tr>
          </tbody>
        </table>
      </div>

      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header"><h2 class="panel-title">Session Inventory &amp; Clock Synchronisation</h2></div>
        <table class="data-table">
          <thead><tr><th>Session</th><th>Device / Firmware</th><th>Boots</th><th>Events</th><th>Clock Sync</th><th>Clean End</th><th>Integrity</th></tr></thead>
          <tbody>${b.sessions.map(s => `<tr>
            <td class="mono-xs">${esc(s.session_id)}</td>
            <td class="mono-xs">${esc(s.device_id)} · ${esc(s.firmware_version)}</td>
            <td class="mono-xs">${(s.boot_ids || []).join(', ')}</td>
            <td class="mono-xs">${s.event_count}</td>
            <td class="mono-xs">${s.synced_events}/${s.event_count} synced</td>
            <td>${s.ended_cleanly ? 'Yes' : 'No (unexpected)'}</td>
            <td>${badgeHtml(s.state, s.label)}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>

      <div class="notice-box"><strong>Examination Limitations:</strong> VESTIGE is an educational mobile interaction simulator (not a commercial Android/iOS extraction tool). Physical acquisitions are logical USB serial transfers from ESP32-S3 LittleFS (microSD deferred); reconstructed screens are not device screenshots; swipe paths between start/end points are linear approximations; deleted activity is inferred from retained interaction logs without recovering file content; an unkeyed hash chain without an independently preserved trusted reference verifies internal consistency only.</div>
    </div>`;
  }

  // =========================================================================
  // 9. INVESTIGATOR NOTES
  // =========================================================================
  function renderNotesView(host) {
    const c = activeCase();
    const notes = S.bundle.notes || [];
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Investigator Notes</h1>
      <p class="view-subtitle">Persistent examination observations stored in SQLite for case ${esc(c.id)}.</p></div>
    </div>
    <div class="view-scroll">
      <div class="panel" style="margin-bottom:12px;padding:12px;">
        <div class="form-row"><label>New Observation</label>
          <textarea id="noteBody" rows="3" placeholder="Enter factual investigative observation…"></textarea></div>
        <div style="display:flex;gap:8px;align-items:center;">
          <input type="text" id="noteAuthor" value="${esc(c.investigator)}" style="width:180px;" placeholder="Author">
          <button class="btn btn-sm btn-primary" id="noteSave" type="button">Record Note</button>
        </div>
      </div>
      <div class="panel">
        <table class="data-table">
          <thead><tr><th>UTC Time</th><th>Author</th><th>Scope</th><th>Observation</th><th style="width:70px;">Action</th></tr></thead>
          <tbody>${notes.length ? notes.map(n => `<tr>
            <td class="mono-xs">${esc(n.created_utc)}</td>
            <td>${esc(n.author)}</td>
            <td class="mono-xs">${esc(n.event_id || n.evidence_id || 'Case')}</td>
            <td>${esc(n.body)}</td>
            <td><button class="btn btn-xs btn-danger" data-del-note="${n.id}">Delete</button></td>
          </tr>`).join('') : '<tr><td colspan="5" class="muted">No notes recorded yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>`;

    $('noteSave').onclick = async () => {
      const body = $('noteBody').value.trim();
      if (!body) return toast('Enter note text first.');
      try {
        const res = await api(`/api/cases/${S.caseId}/notes`, {
          method: 'POST', json: { body, author: $('noteAuthor').value.trim(), evidence_id: S.evidenceId }
        });
        S.bundle.notes = res.notes;
        if (res.custody) S.bundle.custody = res.custody;
        renderNotesView(host);
        renderTree();
        toast('Note recorded');
      } catch (err) { toast(err.message); }
    };
    host.querySelectorAll('[data-del-note]').forEach(btn => {
      btn.onclick = async () => {
        try {
          const qs = S.evidenceId ? `?evidence_id=${encodeURIComponent(S.evidenceId)}` : '';
          const res = await api(`/api/cases/${S.caseId}/notes/${btn.dataset.delNote}${qs}`, { method: 'DELETE' });
          S.bundle.notes = res.notes;
          if (res.custody) S.bundle.custody = res.custody;
          renderNotesView(host);
          renderTree();
          toast('Note deleted and logged in Chain of Custody');
        } catch (err) { toast(err.message); }
      };
    });
  }

  // =========================================================================
  // 10. CHAIN OF CUSTODY
  // =========================================================================
  function renderCustodyView(host) {
    const logs = S.bundle.custody || [];
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Chain of Custody Log</h1>
      <p class="view-subtitle">Chronological record of acquisition, preservation, laboratory and reporting actions.</p></div>
    </div>
    <div class="view-scroll">
      <div class="notice-box"><strong>Simulated Educational Workflow:</strong> This custody log is maintained in a local SQLite database for academic workflow demonstration. It is not an independently certified or tamper-proof legal custody system.</div>
      <div class="panel">
        <table class="data-table">
          <thead><tr><th>#</th><th>Timestamp (UTC)</th><th>Evidence</th><th>Actor</th><th>Action</th><th>Details</th><th>Full SHA-256</th></tr></thead>
          <tbody>${logs.map(l => `<tr>
            <td class="mono-xs">${l.id}</td>
            <td class="mono-xs">${esc(l.ts_utc)}</td>
            <td class="mono-xs">${esc(l.evidence_id || '—')}</td>
            <td>${esc(l.actor)}</td>
            <td class="mono-xs">${esc(l.action)}</td>
            <td>${esc(l.details || '')}</td>
            <td>${l.sha256 ? hashBlock(l.sha256, 'Custody SHA-256') : '—'}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>`;
    host.querySelectorAll('[data-copy]').forEach(btn => { btn.onclick = () => copyText(btn.dataset.copy, btn.dataset.clabel); });
  }

  // =========================================================================
  // 11. FORENSIC PDF REPORTS
  // =========================================================================
  function renderReportsView(host) {
    const c = activeCase(), reps = S.bundle.reports || [];
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Forensic PDF Reports</h1>
      <p class="view-subtitle">Generate print-ready Parchment &amp; Burgundy PDF examination reports via ReportLab.</p></div>
    </div>
    <div class="view-scroll">
      <div class="panel" style="margin-bottom:12px;padding:12px;">
        <div class="form-grid-2">
          <div class="form-row"><label>Report Author / Examiner</label><input type="text" id="repAuthor" value="${esc(c.investigator)}"></div>
          <div class="form-row"><label>Active Evidence Scope</label><input type="text" value="${esc(S.bundle.evidence.id)} — ${esc(S.bundle.evidence.label)}" disabled></div>
        </div>
        <div class="form-row"><label>Examination Objectives (optional)</label>
          <textarea id="repObj" rows="2" placeholder="Leave blank to use the standard examination objective statement derived from the active case and evidence item…"></textarea></div>
        <button class="btn btn-sm btn-primary" id="btnGenPdf" type="button">Generate PDF Report</button>
      </div>
      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Generated Reports (${reps.length})</h2></div>
        <table class="data-table">
          <thead><tr><th>Filename</th><th>Evidence</th><th>Author</th><th>Generated (UTC)</th><th>Report SHA-256 (Full)</th><th>Download</th></tr></thead>
          <tbody>${reps.length ? reps.map(r => `<tr>
            <td class="mono-xs">${esc(r.filename)}</td>
            <td class="mono-xs">${esc(r.evidence_id)}</td>
            <td>${esc(r.author)}</td>
            <td class="mono-xs">${esc(r.created_utc)}</td>
            <td>${hashBlock(r.sha256, r.filename + ' SHA-256')}</td>
            <td><a class="btn btn-xs" href="/api/cases/${esc(S.caseId)}/reports/${esc(r.filename)}">Download PDF</a></td>
          </tr>`).join('') : '<tr><td colspan="6" class="muted">No PDF reports generated for this case yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>`;
    host.querySelectorAll('[data-copy]').forEach(btn => { btn.onclick = () => copyText(btn.dataset.copy, btn.dataset.clabel); });

    $('btnGenPdf').onclick = async () => {
      const btn = $('btnGenPdf');
      btn.disabled = true; btn.textContent = 'Generating…';
      try {
        const res = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/reports`, {
          method: 'POST', json: { author: $('repAuthor').value.trim(), objectives: $('repObj').value.trim() }
        });
        S.bundle.reports = res.reports;
        toast(`Generated ${res.report.filename}`);
        renderReportsView(host);
        renderTree();
      } catch (err) { toast(err.message); btn.disabled = false; btn.textContent = 'Generate PDF Report'; }
    };
  }

  // =========================================================================
  // 12. INTERACTIVE TAMPERING LABORATORY
  // =========================================================================
  async function renderLabView(host) {
    const b = S.bundle;
    const sessions = b.sessions.map(s => s.session_id);
    if (!S.labSession && sessions.length) S.labSession = sessions[0];

    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Interactive Tampering Laboratory</h1>
      <p class="view-subtitle">Side-by-side comparison of preserved original evidence (read-only) against a disposable modified copy.</p></div>
      <div style="display:flex;gap:8px;align-items:center;">
        <label class="ctx-label">Session</label>
        <select id="labSess">${sessions.map(s => `<option value="${esc(s)}" ${s === S.labSession ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
        <button class="btn btn-sm" id="labReset" type="button">Reset Disposable Copy</button>
        <button class="btn btn-sm" id="labExport" type="button">Export Modified Copy</button>
      </div>
    </div>
    <div class="view-scroll" id="labBody"><p class="muted">Loading laboratory comparison…</p></div>`;

    $('labSess').onchange = (e) => { S.labSession = e.target.value; S.labData = null; renderLabView(host); };
    $('labReset').onclick = async () => {
      try {
        S.labData = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/lab/${S.labSession}/reset`, { method: 'POST', json: {} });
        toast(S.labData.message);
        drawLabBody();
      } catch (err) { toast(err.message); }
    };
    $('labExport').onclick = () => {
      window.location.href = `/api/cases/${S.caseId}/evidence/${S.evidenceId}/lab/${S.labSession}/export`;
    };

    try {
      S.labData = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/lab/${S.labSession}`);
      drawLabBody();
    } catch (err) { $('labBody').innerHTML = `<div class="notice-box fail">${esc(err.message)}</div>`; }
  }

  function drawLabBody() {
    const d = S.labData;
    const body = $('labBody');
    if (!d || !body) return;
    if (S.labSelectedLine >= d.modified_lines) S.labSelectedLine = Math.max(0, d.modified_lines - 1);

    body.innerHTML = `
      <div class="notice-box"><strong>Original Evidence Protected:</strong> All operations below mutate only a disposable copy in <span class="mono-xs">lab/${esc(d.session_id)}.LAB.jsonl</span>. The preserved original file is read-only and never modified. Notice how <em>Recompute Hash Chain</em> restores internal consistency while still failing against an independently preserved trusted reference.</div>
      <div class="panel" style="margin-bottom:12px;padding:10px 12px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;">
          <div class="form-row" style="margin:0;"><label>Target line (1-based)</label><input type="number" id="labLine" min="1" max="${Math.max(1, d.modified_lines)}" value="${S.labSelectedLine + 1}" style="width:74px;"></div>
          <div class="form-row" style="margin:0;"><label>Field</label><select id="labField">${S.modifiable.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join('')}</select></div>
          <div class="form-row" style="margin:0;"><label>New Value</label><input type="text" id="labVal" placeholder="e.g. cancelled" style="width:130px;"></div>
          <button class="btn btn-xs btn-primary" data-op="modify">Modify Field</button>
          <button class="btn btn-xs" data-op="delete">Delete Line</button>
          <button class="btn btn-xs" data-op="insert">Insert Fabricated</button>
          <button class="btn btn-xs" data-op="duplicate">Duplicate</button>
          <button class="btn btn-xs" data-op="reorder">Swap with Next</button>
          <button class="btn btn-xs" data-op="timestamp">Shift Time +60s</button>
          <button class="btn btn-xs" data-op="truncate">Truncate After Line</button>
          <button class="btn btn-xs btn-danger" data-op="recompute">Recompute Hash Chain</button>
        </div>
      </div>

      <div class="lab-split">
        <div class="panel">
          <div class="panel-header"><h2 class="panel-title">Original Evidence (Read-Only · ${d.original_lines} lines)</h2>${badgeHtml(d.original.state, d.original.label)}</div>
          <div style="padding:6px 10px;border-bottom:1px solid var(--border);" class="muted">SHA-256: ${hashBlock(d.original.file_sha256, 'Original SHA-256')}</div>
          <div class="table-wrap" style="max-height:360px;">
            <table class="data-table"><thead><tr><th>#</th><th>Seq</th><th>Type</th><th>Action / Obj</th><th>Hash</th></tr></thead>
            <tbody>${d.rows.map(r => `<tr class="diff-${r.kind}">
              <td class="mono-xs">${r.o ? r.o.index + 1 : '—'}</td>
              <td class="mono-xs">${r.o ? (r.o.seq ?? '!') : '—'}</td>
              <td>${r.o ? esc(r.o.event_type || 'MALFORMED') : '—'}</td>
              <td class="mono-xs">${r.o ? esc((r.o.action || '') + (r.o.object_id ? ' · ' + r.o.object_id : '')) : '—'}</td>
              <td class="mono-xs">${r.o ? esc(r.o.hash || '') : '—'}</td>
            </tr>`).join('')}</tbody></table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><h2 class="panel-title">Disposable Modified Copy (${d.modified_lines} lines)</h2>${badgeHtml(d.modified.state, d.modified.label)}</div>
          <div style="padding:6px 10px;border-bottom:1px solid var(--border);" class="muted">SHA-256: ${hashBlock(d.modified.file_sha256, 'Modified Copy SHA-256')}</div>
          <div class="table-wrap" style="max-height:360px;">
            <table class="data-table"><thead><tr><th>#</th><th>Seq</th><th>Type</th><th>Action / Obj</th><th>Findings</th></tr></thead>
            <tbody>${d.rows.map(r => `<tr class="diff-${r.kind} ${r.m ? 'selectable' : ''}" ${r.m ? `data-pick-line="${r.m.index}"` : ''}>
              <td class="mono-xs">${r.m ? r.m.index + 1 : '—'}</td>
              <td class="mono-xs">${r.m ? (r.m.seq ?? '!') : '—'}</td>
              <td>${r.m ? esc(r.m.event_type || 'MALFORMED') : '—'}</td>
              <td class="mono-xs">${r.m ? esc((r.m.action || '') + (r.m.object_id ? ' · ' + r.m.object_id : '')) : '—'}</td>
              <td class="mono-xs">${r.m && r.m.codes && r.m.codes.length ? badgeHtml('failed', r.m.codes.join(', ')) : (r.m ? 'OK' : '—')}</td>
            </tr>`).join('')}</tbody></table>
          </div>
        </div>
      </div>

      ${d.modified.findings.length ? `<div class="panel" style="margin-top:12px;">
        <div class="panel-header"><h2 class="panel-title">Verification Findings on Disposable Copy (${d.modified.findings.length})</h2></div>
        <table class="data-table"><thead><tr><th>Line</th><th>Code</th><th>Severity</th><th>Explanation</th></tr></thead>
        <tbody>${d.modified.findings.slice(0, 30).map(f => `<tr>
          <td class="mono-xs">${f.line_no || '—'}</td><td class="mono-xs">${esc(f.code)}</td>
          <td>${badgeHtml(f.severity, f.severity)}</td><td>${esc(f.message)}</td>
        </tr>`).join('')}</tbody></table>
      </div>` : ''}`;

    body.querySelectorAll('[data-copy]').forEach(btn => { btn.onclick = () => copyText(btn.dataset.copy, btn.dataset.clabel); });
    body.querySelectorAll('[data-pick-line]').forEach(tr => {
      tr.onclick = () => { S.labSelectedLine = Number(tr.dataset.pickLine); $('labLine').value = S.labSelectedLine + 1; };
    });
    body.querySelectorAll('[data-op]').forEach(btn => {
      btn.onclick = async () => {
        const op = btn.dataset.op;
        const idx = Math.max(0, Number($('labLine').value) - 1);
        S.labSelectedLine = idx;
        const payload = { op, index: idx };
        if (op === 'modify') { payload.field = $('labField').value; payload.value = $('labVal').value; }
        if (op === 'reorder') { payload.index2 = Math.min(d.modified_lines - 1, idx + 1); }
        if (op === 'timestamp') { payload.delta_ms = 60000; }
        if (op === 'truncate') { payload.keep = idx + 1; }
        try {
          S.labData = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/lab/${S.labSession}/apply`, { method: 'POST', json: payload });
          toast(S.labData.message);
          drawLabBody();
        } catch (err) { toast(err.message); }
      };
    });
  }

  // =========================================================================
  // 13. DEVICE ACQUISITION, LIVE MONITOR & HYBRID RECONCILIATION
  // =========================================================================
  function fmtKb(bytes) {
    if (bytes === null || bytes === undefined) return '—';
    return `${(bytes / 1024).toFixed(1)} KB (${bytes} B)`;
  }

  function updateLiveMonitorDom() {
    const d = S.device;
    const tbl = $('devLiveTableBody');
    const canvas = $('devLiveCanvas');
    const cap = $('devLiveCaption');
    if (!tbl) return;
    const evs = (d.live_events || []).slice().reverse();
    if (!evs.length) {
      tbl.innerHTML = '<tr><td colspan="7" class="muted">No live events received yet. Enable Live Stream and interact with the touchscreen.</td></tr>';
    } else {
      tbl.innerHTML = evs.slice(0, 60).map(item => {
        const r = item.record || {};
        const coords = r.touch_x0 != null ? `(${r.touch_x0},${r.touch_y0})→(${r.touch_x1},${r.touch_y1})` : '—';
        const ts = r.utc_ms != null ? fmtUtc(r.utc_ms) : `Uptime ${fmtUptime(r.uptime_ms)}`;
        const ok = item.schema_ok && item.hash_ok && item.chain_ok && !item.duplicate;
        const stLabel = item.duplicate ? 'Duplicate' : !item.hash_ok ? 'Hash FAIL' : !item.chain_ok ? 'Chain gap' : (item.laptop_persisted ? 'Verified · Saved' : 'Not saved');
        return `<tr>
          <td class="mono-xs">${r.seq ?? '—'}</td>
          <td class="mono-xs">${esc(r.event_type || '—')}</td>
          <td>${esc(r.app || '—')}</td>
          <td class="mono-xs">${esc(r.gesture || '—')}</td>
          <td class="mono-xs">${esc(coords)}</td>
          <td class="mono-xs">${esc(ts)}</td>
          <td>${badgeHtml(ok && item.laptop_persisted ? 'verified' : 'warning', stLabel)}</td>
        </tr>`;
      }).join('');
    }
    if (canvas && S.phone) {
      const latest = evs.length ? evs[0].record : null;
      VestigePhone.render(canvas, S.phone, latest, new Set());
      if (cap) cap.textContent = latest ? `Live: ${latest.event_id} · ${latest.screen || '—'}` : 'Awaiting live hardware event';
    }
    if ($('devLiveCount')) $('devLiveCount').textContent = `${evs.length} buffered live event(s)`;
  }

  async function renderDeviceView(host) {
    stopDevPoll();
    try {
      const st = await api('/api/device/status');
      S.device = st.device; S.ports = st.ports;
      renderStatusBar();
    } catch (_) {}
    const d = S.device, ports = (S.ports && S.ports.ports) || [];
    const ds = d.dev_status || {};
    const inf = d.info || {};
    const isConn = d.mode !== 'disconnected';
    const isPhys = isConn && !d.simulated && !inf.simulated;
    const totalB = ds.storage_total ?? inf.storage_total;
    const usedB = ds.storage_used ?? inf.storage_used;
    const freeB = ds.storage_free ?? inf.storage_free;
    const stPass = d.selftest ? d.selftest.passed : (ds.selftest_passed ?? inf.selftest_passed);
    const rec = d.last_reconciliation;

    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Physical Device Integration, Live Monitor &amp; Acquisition (VSP/1)</h1>
      <p class="view-subtitle">CH343 USB serial logical acquisition from ESP32-S3 LittleFS, live laptop streaming, and hybrid reconciliation.</p></div>
      <div style="display:flex;gap:6px;align-items:center;">
        ${d.streaming ? badgeHtml('info', 'Live Streaming') : ''}
        ${badgeHtml(!isConn ? 'neutral' : isPhys ? 'verified' : 'warning',
          !isConn ? 'Disconnected' : isPhys ? `Physical ESP32-S3 (${d.port})` : 'Simulation Mode (Synthetic)')}
      </div>
    </div>
    <div class="view-scroll">
      <div class="panel" style="margin-bottom:12px;padding:12px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <select id="devPort" style="min-width:230px;">
            <option value="">${ports.length ? 'Select USB serial port…' : 'No serial ports detected'}</option>
            ${ports.map(p => `<option value="${esc(p.device)}" ${(d.port === p.device || (!d.port && p.device === 'COM5')) ? 'selected' : ''}>${esc(p.device)} — ${esc(p.description)}</option>`).join('')}
          </select>
          <button class="btn btn-sm" id="devRefreshPorts" type="button">Scan Ports</button>
          <button class="btn btn-sm btn-primary" id="devConnect" type="button" ${!ports.length ? 'disabled' : ''}>Connect Physical Serial</button>
          <button class="btn btn-sm" id="devConnectSim" type="button">Connect Simulation Mode</button>
          <button class="btn btn-sm" id="devRefreshDev" type="button" ${!isConn ? 'disabled' : ''}>Refresh Status</button>
          <button class="btn btn-sm" id="devSyncTime" type="button" ${!isConn ? 'disabled' : ''}>Sync Clock (UTC)</button>
          <button class="btn btn-sm" id="devSelfTest" type="button" ${!isConn ? 'disabled' : ''}>Run Crypto Self-Test</button>
          <button class="btn btn-sm btn-danger" id="devDisconnect" type="button" ${!isConn ? 'disabled' : ''}>Disconnect</button>
        </div>
        ${d.last_error ? `<div class="notice-box fail" style="margin-top:10px;margin-bottom:0;">${esc(d.last_error)}</div>` : ''}
      </div>

      ${isConn ? `
      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header">
          <h2 class="panel-title">Connected Device Telemetry (${isPhys ? 'Physical Hardware' : 'Simulated Handset'})</h2>
          <div style="display:flex;gap:6px;">
            <button class="btn btn-xs" id="devEndSess" type="button" ${!ds.active ? 'disabled' : ''}>Finalize Active Session</button>
            <button class="btn btn-xs" id="devNewSess" type="button" ${ds.active ? 'disabled' : ''}>Start New Session</button>
            <button class="btn btn-xs ${d.streaming ? 'btn-danger' : 'btn-primary'}" id="devToggleStream" type="button">${d.streaming ? 'Stop Live Stream' : 'Start Live Stream'}</button>
          </div>
        </div>
        <div style="padding:10px 12px;" class="kv-grid">
          <div class="kv-item"><div class="kv-key">Device Identifier</div><div class="kv-val mono-xs">${esc(inf.device_id || '—')}</div></div>
          <div class="kv-item"><div class="kv-key">Firmware / Mode</div><div class="kv-val mono-xs">${esc(inf.firmware_version || '—')} · ${isPhys ? 'Physical' : 'Mock/Sim'}</div></div>
          <div class="kv-item"><div class="kv-key">Clock Synchronisation</div><div class="kv-val mono-xs">${esc(ds.clock_sync || inf.clock_sync || 'unsynced')}</div></div>
          <div class="kv-item"><div class="kv-key">Current Session / Seq</div><div class="kv-val mono-xs">${esc(ds.session_id || '—')} (${ds.active ? 'ACTIVE' : 'FINALIZED'}) · seq ${ds.seq ?? '—'} · boot ${ds.boot_id ?? '—'}</div></div>
          <div class="kv-item"><div class="kv-key">Storage Backend &amp; Health</div><div class="kv-val mono-xs">${esc(ds.storage || inf.storage || '—')} · ${esc(ds.storage_health || (inf.storage_mounted ? 'ok' : 'error'))}</div></div>
          <div class="kv-item"><div class="kv-key">Storage Usage / Capacity</div><div class="kv-val mono-xs">${fmtKb(usedB)} used / ${fmtKb(totalB)} (${fmtKb(freeB)} free)</div></div>
          <div class="kv-item"><div class="kv-key">Queued / Dropped / Write Errors</div><div class="kv-val mono-xs">${ds.queued ?? 0} queued · ${ds.dropped ?? 0} dropped · ${ds.write_errors ?? 0} errors</div></div>
          <div class="kv-item"><div class="kv-key">SHA-256 Crypto Self-Test</div><div class="kv-val">${stPass === true ? badgeHtml('verified', d.selftest ? `PASS (${d.selftest.vectors_passed}/${d.selftest.vectors_total})` : 'PASS') : stPass === false ? badgeHtml('failed', 'FAIL') : badgeHtml('neutral', 'Not run')}</div></div>
        </div>
      </div>

      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header">
          <h2 class="panel-title">Evidence Sessions on Device Storage (${d.files.length})</h2>
          <button class="btn btn-xs btn-primary" id="devAcquire" type="button" ${!S.caseId ? 'disabled' : ''}>Formally Acquire Selected into ${esc(S.caseId || 'Case')}</button>
        </div>
        <div style="padding:6px 12px;border-bottom:1px solid var(--border);font-size:11.5px;" class="muted">
          Logical USB file acquisition from device LittleFS (not physical bit-for-bit flash imaging). Finalize active sessions before acquiring for a complete, static snapshot.
        </div>
        <table class="data-table">
          <thead><tr><th style="width:28px;">Pick</th><th>Session File</th><th>State</th><th>Size (B)</th><th>Device-Reported SHA-256 (Full)</th><th style="width:95px;">Hybrid Check</th></tr></thead>
          <tbody>${d.files.length ? d.files.map(f => `<tr>
            <td><input type="checkbox" class="dev-file-chk" value="${esc(f.name)}" checked></td>
            <td class="mono-xs">${esc(f.name)}</td>
            <td>${f.active ? badgeHtml('warning', 'Active') : badgeHtml('verified', 'Finalized')}</td>
            <td class="mono-xs">${f.size}</td>
            <td>${hashBlock(f.sha256, f.name + ' SHA-256')}</td>
            <td><button class="btn btn-xs" data-reconcile="${esc(f.name)}" type="button">Reconcile</button></td>
          </tr>`).join('') : '<tr><td colspan="6" class="muted">No JSONL session files found on device storage.</td></tr>'}</tbody>
        </table>
      </div>

      ${rec ? `<div class="panel" style="margin-bottom:12px;">
        <div class="panel-header">
          <h2 class="panel-title">Hybrid Storage Reconciliation — ${esc(rec.filename)}</h2>
          ${badgeHtml(rec.status === 'COMPLETE_MATCH' ? 'verified' : rec.status === 'NO_LAPTOP_LIVE_COPY' ? 'info' : 'warning', rec.status)}
        </div>
        <div style="padding:10px 12px;">
          <p style="margin:0 0 8px;font-size:12px;">${esc(rec.note)}</p>
          <div class="kv-grid">
            <div class="kv-item"><div class="kv-key">Device LittleFS SHA-256 (${rec.device.event_count} events)</div><div class="kv-val">${hashBlock(rec.device.sha256, 'Device SHA-256')}</div></div>
            <div class="kv-item"><div class="kv-key">Laptop Live Copy SHA-256 (${rec.laptop.present ? rec.laptop.event_count + ' events' : 'None'})</div><div class="kv-val">${rec.laptop.present ? hashBlock(rec.laptop.sha256, 'Laptop Live SHA-256') : 'Not present'}</div></div>
            <div class="kv-item"><div class="kv-key">Missing on Laptop / Duplicates</div><div class="kv-val mono-xs">Missing: ${rec.missing_on_laptop.length} · Duplicates: ${rec.duplicates_on_laptop.length}</div></div>
            <div class="kv-item"><div class="kv-key">Hash Match / Device Chain</div><div class="kv-val mono-xs">Exact match: ${rec.exact_hash_match ? 'YES' : 'NO'} · Device chain: ${esc(rec.device.chain_state)}</div></div>
          </div>
        </div>
      </div>` : ''}

      <div class="panel" style="margin-bottom:12px;">
        <div class="panel-header">
          <h2 class="panel-title">Live Interaction Monitor (Secondary Laptop Stream)</h2>
          <span class="mono-xs muted" id="devLiveCount">0 buffered live event(s)</span>
        </div>
        <div style="padding:6px 12px;border-bottom:1px solid var(--border);font-size:11.5px;" class="muted">
          Live streamed records are verified and persisted separately to <span class="mono-xs">evidence/live_streams/</span>. Live monitoring is distinct from formal forensic examination of acquired read-only originals.
        </div>
        <div style="display:flex;gap:12px;padding:10px;align-items:flex-start;flex-wrap:wrap;">
          <div style="display:flex;flex-direction:column;align-items:center;">
            <div class="phone-frame">
              <canvas id="devLiveCanvas" width="240" height="320" style="width:192px;height:256px;"></canvas>
              <div class="phone-caption">LIVE RECONSTRUCTION</div>
            </div>
            <div class="mono-xs muted" id="devLiveCaption" style="margin-top:4px;"></div>
          </div>
          <div class="table-wrap" style="flex:1;min-width:340px;max-height:290px;border:1px solid var(--border);">
            <table class="data-table">
              <thead><tr><th>Seq</th><th>Event Type</th><th>App</th><th>Gesture</th><th>Coords</th><th>Time / Uptime</th><th>Stream Integrity</th></tr></thead>
              <tbody id="devLiveTableBody"></tbody>
            </table>
          </div>
        </div>
      </div>` : ''}

      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Serial Protocol Transcript (VSP/1)</h2></div>
        <div style="padding:10px 12px;max-height:180px;overflow-y:auto;" class="mono-xs">
          ${d.log.length ? d.log.map(l => `<div><span class="muted">[${esc(l.ts)}]</span> <strong>${esc(l.dir)}</strong> ${esc(l.text)}</div>`).join('') : '<span class="muted">No protocol traffic recorded.</span>'}
        </div>
      </div>
    </div>`;

    host.querySelectorAll('[data-copy]').forEach(btn => { btn.onclick = () => copyText(btn.dataset.copy, btn.dataset.clabel); });
    $('devRefreshPorts').onclick = () => renderDeviceView(host);
    $('devConnect').onclick = async () => {
      try { await api('/api/device/connect', { method: 'POST', json: { port: $('devPort').value, simulated: false } }); toast('Connected to ESP32-S3'); renderDeviceView(host); }
      catch (err) { toast(err.message); renderDeviceView(host); }
    };
    $('devConnectSim').onclick = async () => {
      try { await api('/api/device/connect', { method: 'POST', json: { simulated: true } }); toast('Connected to simulated VSP/1 handset'); renderDeviceView(host); }
      catch (err) { toast(err.message); }
    };
    $('devDisconnect').onclick = async () => { await api('/api/device/disconnect', { method: 'POST', json: {} }); renderDeviceView(host); };
    $('devRefreshDev').onclick = async () => {
      try { await api('/api/device/refresh', { method: 'POST', json: {} }); renderDeviceView(host); }
      catch (err) { toast(err.message); }
    };
    $('devSyncTime').onclick = async () => {
      try { await api('/api/device/sync-time', { method: 'POST', json: {} }); toast('Device clock synchronised to UTC'); renderDeviceView(host); }
      catch (err) { toast(err.message); }
    };
    $('devSelfTest').onclick = async () => {
      try {
        const res = await api('/api/device/selftest', { method: 'POST', json: {} });
        toast(`Crypto self-test: ${res.selftest.passed ? 'PASSED' : 'FAILED'} (${res.selftest.vectors_passed}/${res.selftest.vectors_total})`);
        renderDeviceView(host);
      } catch (err) { toast(err.message); }
    };
    if ($('devEndSess')) $('devEndSess').onclick = async () => {
      try { await api('/api/device/end-session', { method: 'POST', json: {} }); toast('Session finalized cleanly'); renderDeviceView(host); }
      catch (err) { toast(err.message); }
    };
    if ($('devNewSess')) $('devNewSess').onclick = async () => {
      try { await api('/api/device/new-session', { method: 'POST', json: {} }); toast('New logging session started'); renderDeviceView(host); }
      catch (err) { toast(err.message); }
    };
    if ($('devToggleStream')) $('devToggleStream').onclick = async () => {
      try {
        const res = await api('/api/device/stream', { method: 'POST', json: { enabled: !d.streaming } });
        toast(res.ack.enabled ? 'Live evidence streaming enabled' : 'Live evidence streaming stopped');
        renderDeviceView(host);
      } catch (err) { toast(err.message); }
    };
    host.querySelectorAll('[data-reconcile]').forEach(btn => {
      btn.onclick = async () => {
        try {
          const res = await api('/api/device/reconcile', { method: 'POST', json: { filename: btn.dataset.reconcile } });
          toast(`Reconciliation: ${res.reconciliation.status}`);
          renderDeviceView(host);
        } catch (err) { toast(err.message); }
      };
    });
    if ($('devAcquire')) $('devAcquire').onclick = async () => {
      const files = [...host.querySelectorAll('.dev-file-chk:checked')].map(c => c.value);
      if (!files.length) return toast('Select at least one session file.');
      try {
        const res = await api(`/api/cases/${S.caseId}/evidence/device`, { method: 'POST', json: { files } });
        await refreshCases(true);
        toast(`Formally acquired ${res.evidence_id}`);
        S.view = 'explorer';
        await loadBundle(S.caseId, res.evidence_id);
      } catch (err) { toast(err.message); }
    };

    if (isConn) {
      updateLiveMonitorDom();
      if (d.streaming) {
        S.devTimer = setInterval(async () => {
          if (S.view !== 'device') { stopDevPoll(); return; }
          try {
            const st = await api('/api/device/status');
            S.device = st.device;
            updateLiveMonitorDom();
            renderStatusBar();
          } catch (_) {}
        }, 1200);
      }
    }
  }

  // =========================================================================
  // 14. GUIDED INVESTIGATION SCENARIOS
  // =========================================================================
  function renderScenariosView(host) {
    const activeScen = S.bundle && S.bundle.scenario;
    host.innerHTML = `<div class="view-header">
      <div><h1 class="view-title">Guided Investigation Scenarios (Synthetic)</h1>
      <p class="view-subtitle">Reproducible synthetic evidence datasets with separately stored ground truth for academic validation.</p></div>
    </div>
    <div class="view-scroll">
      ${activeScen ? `<div class="panel" style="margin-bottom:12px;">
        <div class="panel-header"><h2 class="panel-title">Active Scenario: ${esc(activeScen.title)}</h2>
          <button class="btn btn-xs" id="btnShowGt" type="button">Reveal Ground Truth Manifest</button></div>
        <div style="padding:10px 12px;">
          <p style="margin:0 0 8px;">${esc(activeScen.summary)}</p>
          <strong>Guided Investigation Questions:</strong>
          <ol style="margin:6px 0 0 18px;padding:0;">${activeScen.questions.map(q => `<li style="margin-bottom:4px;">${esc(q)}</li>`).join('')}</ol>
          <div id="gtHost" style="margin-top:10px;"></div>
        </div>
      </div>` : ''}

      <div class="panel">
        <div class="panel-header"><h2 class="panel-title">Available Synthetic Scenarios (${S.scenarios.length})</h2></div>
        <table class="data-table">
          <thead><tr><th>ID</th><th>Scenario</th><th>Summary</th><th>Files</th><th style="width:110px;">Action</th></tr></thead>
          <tbody>${S.scenarios.map(sc => `<tr>
            <td class="mono-xs">${esc(sc.id)}</td>
            <td><strong>${esc(sc.title)}</strong></td>
            <td>${esc(sc.summary)}</td>
            <td class="mono-xs">${(sc.evidence_files || []).join(', ')}</td>
            <td><button class="btn btn-xs btn-primary" data-load-scen="${esc(sc.id)}" ${!S.caseId ? 'disabled' : ''}>Import to Case</button></td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>`;

    if ($('btnShowGt')) $('btnShowGt').onclick = async () => {
      try {
        const res = await api(`/api/cases/${S.caseId}/evidence/${S.evidenceId}/ground-truth`);
        $('gtHost').innerHTML = `<pre class="raw-json">${esc(JSON.stringify(res.ground_truth, null, 2))}</pre>`;
      } catch (err) { toast(err.message); }
    };
    host.querySelectorAll('[data-load-scen]').forEach(btn => {
      btn.onclick = async () => {
        try {
          const res = await api(`/api/cases/${S.caseId}/evidence/sample`, { method: 'POST', json: { scenario_id: btn.dataset.loadScen } });
          await refreshCases(true);
          toast(`Imported synthetic scenario as ${res.evidence_id}`);
          S.view = 'explorer';
          await loadBundle(S.caseId, res.evidence_id);
        } catch (err) { toast(err.message); }
      };
    });
  }

  // =========================================================================
  // MODALS (New Case, Acquire Evidence, Schema Reference, About)
  // =========================================================================
  function openModal(title, bodyHtml, footHtml) {
    $('modalTitle').textContent = title;
    $('modalBody').innerHTML = bodyHtml;
    $('modalFoot').innerHTML = footHtml;
    $('modalBackdrop').classList.remove('hidden');
  }
  function closeModal() { $('modalBackdrop').classList.add('hidden'); }

  function openNewCaseModal() {
    openModal('Create New Forensic Case',
      `<div class="form-row"><label>Case Name</label><input type="text" id="mcName" placeholder="e.g. Disputed Messaging Activity Examination"></div>
       <div class="form-row"><label>Lead Investigator</label><input type="text" id="mcInv" placeholder="e.g. J. Examiner"></div>
       <div class="form-row"><label>Case Description / Scope</label><textarea id="mcDesc" rows="3" placeholder="Brief examination scope…"></textarea></div>`,
      `<button class="btn btn-sm" id="mcCancel" type="button">Cancel</button>
       <button class="btn btn-sm btn-primary" id="mcCreate" type="button">Create Case</button>`);
    $('mcCancel').onclick = closeModal;
    $('mcCreate').onclick = async () => {
      const name = $('mcName').value.trim(), investigator = $('mcInv').value.trim(), description = $('mcDesc').value.trim();
      if (!name || !investigator) return toast('Case name and investigator are required.');
      try {
        const res = await api('/api/cases', { method: 'POST', json: { name, investigator, description } });
        closeModal();
        await refreshCases(true);
        S.caseId = res.case.id;
        S.evidenceId = null;
        S.bundle = null;
        renderChrome();
        renderView();
        toast(`Created case ${res.case.id}`);
      } catch (err) { toast(err.message); }
    };
  }

  function openAcquireModal() {
    if (!S.caseId) return openNewCaseModal();
    openModal(`Acquire Evidence — ${S.caseId}`,
      `<div class="tabs" style="margin:-16px -16px 12px;">
         <button class="tab-btn active" id="aqTabSyn" type="button">Synthetic Validation Scenarios</button>
         <button class="tab-btn" id="aqTabFile" type="button">Manual Local File Import</button>
       </div>
       <div id="aqPaneSyn">
         <p class="muted" style="margin-top:0;">Load a reproducible synthetic dataset with known ground truth (clearly labelled as synthetic demonstration evidence).</p>
         <div class="form-row"><label>Scenario</label>
           <select id="aqScenSel">${S.scenarios.map(s => `<option value="${esc(s.id)}">${esc(s.id)} — ${esc(s.title)}</option>`).join('')}</select></div>
         <div id="aqScenDesc" class="notice-box" style="margin-bottom:0;"></div>
       </div>
       <div id="aqPaneFile" class="hidden">
         <div class="form-row"><label>Evidence JSONL File(s)</label><input type="file" id="aqFiles" multiple accept=".jsonl"></div>
         <div class="form-row"><label>Trusted Reference Manifest (optional .json)</label><input type="file" id="aqRef" accept=".json"></div>
         <div class="form-grid-2">
           <div class="form-row"><label>Label</label><input type="text" id="aqLabel" placeholder="e.g. Exported Session JSONL"></div>
           <div class="form-row"><label>Operator</label><input type="text" id="aqOp" value="${esc(activeCase().investigator)}"></div>
         </div>
         <div class="form-row"><label>Source Description</label><input type="text" id="aqSrc" value="Local logical JSONL file copy (manual import)"></div>
       </div>`,
      `<button class="btn btn-sm" id="aqCancel" type="button">Cancel</button>
       <button class="btn btn-sm btn-primary" id="aqSubmit" type="button">Acquire Evidence</button>`);

    let mode = 'syn';
    const updDesc = () => {
      const sc = S.scenarios.find(x => x.id === $('aqScenSel').value);
      $('aqScenDesc').textContent = sc ? sc.summary : '';
    };
    updDesc();
    $('aqScenSel').onchange = updDesc;
    $('aqTabSyn').onclick = () => {
      mode = 'syn'; $('aqTabSyn').classList.add('active'); $('aqTabFile').classList.remove('active');
      $('aqPaneSyn').classList.remove('hidden'); $('aqPaneFile').classList.add('hidden');
    };
    $('aqTabFile').onclick = () => {
      mode = 'file'; $('aqTabFile').classList.add('active'); $('aqTabSyn').classList.remove('active');
      $('aqPaneFile').classList.remove('hidden'); $('aqPaneSyn').classList.add('hidden');
    };
    $('aqCancel').onclick = closeModal;
    $('aqSubmit').onclick = async () => {
      try {
        let res;
        if (mode === 'syn') {
          res = await api(`/api/cases/${S.caseId}/evidence/sample`, { method: 'POST', json: { scenario_id: $('aqScenSel').value } });
        } else {
          const inp = $('aqFiles');
          if (!inp.files.length) return toast('Select at least one .jsonl file.');
          const fd = new FormData();
          for (const f of inp.files) fd.append('files', f);
          if ($('aqRef').files.length) fd.append('reference', $('aqRef').files[0]);
          fd.append('label', $('aqLabel').value.trim());
          fd.append('operator', $('aqOp').value.trim());
          fd.append('source', $('aqSrc').value.trim());
          res = await api(`/api/cases/${S.caseId}/evidence/import`, { method: 'POST', body: fd });
        }
        closeModal();
        await refreshCases(true);
        S.view = 'explorer';
        await loadBundle(S.caseId, res.evidence_id);
        toast(`Acquired evidence ${res.evidence_id}`);
      } catch (err) { toast(err.message); }
    };
  }

  function openSchemaModal() {
    openModal('VESTIGE Evidence Schema v1.0',
      `<div style="max-height:420px;overflow-y:auto;">
        <table class="data-table">
          <thead><tr><th>Field</th><th>Type</th><th>Nullable</th><th>Unit</th><th>Description</th></tr></thead>
          <tbody>${S.schema.map(f => `<tr>
            <td class="mono-xs">${esc(f.name)}</td><td class="mono-xs">${esc(f.type)}</td>
            <td>${f.nullable ? 'Yes' : 'No'}</td><td class="mono-xs">${esc(f.unit || '—')}</td><td>${esc(f.description)}</td>
          </tr>`).join('')}</tbody>
        </table></div>`,
      `<button class="btn btn-sm btn-primary" id="schOk" type="button">Close</button>`);
    $('schOk').onclick = closeModal;
  }

  function openAboutModal() {
    openModal('About VESTIGE',
      `<p style="margin-top:0;"><strong>VESTIGE — Mobile Interaction Forensics</strong> (v${esc(S.version)})<br><em>Every interaction leaves a trace.</em></p>
       <p>Dual-mode digital forensics education and investigation platform combining an ESP32-S3 mobile interaction simulator (2.8" ILI9341 + XPT2046 + internal LittleFS storage; microSD deferred) with an offline local workstation.</p>
       <p class="muted" style="font-size:12px;">Operates locally on 127.0.0.1 with zero cloud dependencies. Original evidence files are preserved read-only upon acquisition; USB acquisition is logical file retrieval, not physical bit-for-bit imaging. <a href="/about" class="text-link">Open full About VESTIGE page →</a></p>`,
      `<button class="btn btn-sm btn-primary" id="abOk" type="button">Close</button>`);
    $('abOk').onclick = closeModal;
  }

  // ---------------- Global Event Wiring ----------------
  document.addEventListener('click', (e) => {
    const trig = e.target.closest('.menu-trigger');
    if (trig) {
      const grp = trig.parentElement;
      const wasOpen = grp.classList.contains('open');
      document.querySelectorAll('.menu-group.open').forEach(g => g.classList.remove('open'));
      if (!wasOpen) grp.classList.add('open');
      return;
    }
    const item = e.target.closest('.menu-item');
    if (item) {
      document.querySelectorAll('.menu-group.open').forEach(g => g.classList.remove('open'));
      const act = item.dataset.action;
      if (act === 'modal-new-case') openNewCaseModal();
      else if (act === 'modal-acquire') openAcquireModal();
      else if (act === 'modal-schema') openSchemaModal();
      else if (act === 'modal-about') openAboutModal();
      else if (act === 'toggle-sidebar') $('sidebar').classList.toggle('collapsed');
      else if (act === 'export-csv') {
        if (S.caseId && S.evidenceId) window.location.href = `/api/cases/${S.caseId}/evidence/${S.evidenceId}/export.csv`;
        else toast('No active evidence to export.');
      } else if (act && act.startsWith('nav-')) switchView(act.slice(4));
      return;
    }
    if (!e.target.closest('.menubar')) {
      document.querySelectorAll('.menu-group.open').forEach(g => g.classList.remove('open'));
    }
  });

  // Keyboard navigation in explorer
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
    if (S.view !== 'explorer' || !S.bundle) return;
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      const rows = filteredEvents();
      if (!rows.length) return;
      e.preventDefault();
      const idx = rows.findIndex(r => r.key === S.selectedKey);
      const next = e.key === 'ArrowDown' ? Math.min(rows.length - 1, idx + 1) : Math.max(0, idx - 1);
      S.selectedKey = rows[next].key;
      S.page = Math.floor(next / S.pageSize) + 1;
      drawExplorerTable();
      drawInspector();
      renderStatusBar();
    }
  });

  function resizeVisiblePlots() {
    if (typeof Plotly === 'undefined') return;
    document.querySelectorAll('.js-plotly-plot').forEach(el => {
      try { Plotly.Plots.resize(el); } catch (_) {}
    });
  }
  window.addEventListener('resize', resizeVisiblePlots);

  $('modalClose').onclick = closeModal;
  $('modalBackdrop').onclick = (e) => { if (e.target === $('modalBackdrop')) closeModal(); };
  $('btnToggleSidebar').onclick = () => { $('sidebar').classList.toggle('collapsed'); setTimeout(resizeVisiblePlots, 60); };
  $('btnNewCase').onclick = openNewCaseModal;
  $('btnAcquire').onclick = openAcquireModal;
  $('ctxCaseSelect').onchange = async (e) => {
    S.caseId = e.target.value || null;
    const c = activeCase();
    S.evidenceId = c && c.evidence && c.evidence[0] ? c.evidence[0].id : null;
    await loadBundle(S.caseId, S.evidenceId);
  };
  $('ctxEvidenceSelect').onchange = async (e) => {
    await loadBundle(S.caseId, e.target.value || null);
  };

  // Resizable sidebar
  const resizer = $('sidebarResizer');
  resizer.addEventListener('mousedown', (e) => {
    e.preventDefault();
    resizer.classList.add('dragging');
    const onMove = (mv) => {
      const w = Math.max(190, Math.min(420, mv.clientX));
      $('sidebar').style.width = w + 'px';
    };
    const onUp = () => {
      resizer.classList.remove('dragging');
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  });

  init();
})();
