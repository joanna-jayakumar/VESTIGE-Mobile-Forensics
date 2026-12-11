/* VESTIGE Explore Mode — Interactive Educational Forensic Experiences (A–E)
 * Reuses VestigePhone (phone.js) and VestigeCharts (charts.js) with real backend
 * SHA-256 hash chaining, deletion reconstruction, and tamper verification.
 */
(function () {
  const E = {
    csrf: document.body.dataset.csrf || '',
    phone: null,
    state: null,
    demoReplay: null,
    activeExp: 'A',
    showTech: false,
    // Experience C replay
    rpSource: 'demo',
    rpIndex: 0,
    rpTimer: null,
    // Experience E heatmap
    hmSource: 'virtual',
    hmOverlay: true,
  };

  const EXPERIENCES = [
    { id: 'A', title: 'A. The Invisible Digital Trail' },
    { id: 'B', title: 'B. Deleted but Not Forgotten' },
    { id: 'C', title: 'C. Reconstructing the Past' },
    { id: 'D', title: 'D. Can Evidence Be Trusted?' },
    { id: 'E', title: 'E. Where Did You Touch?' },
  ];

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
    toastTimer = setTimeout(() => el.classList.add('hidden'), 3200);
  }

  async function api(url, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    if (opts.method && opts.method !== 'GET') headers['X-VESTIGE-Token'] = E.csrf;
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

  function stopReplay() {
    if (E.rpTimer) { clearInterval(E.rpTimer); E.rpTimer = null; }
  }

  async function init() {
    try {
      const res = await api('/api/explore/state');
      E.csrf = res.csrf_token || E.csrf;
      E.phone = res.phone;
      E.state = res.state;
      renderAll();
    } catch (err) {
      toast('Could not load Explore Mode: ' + err.message);
    }
  }

  function updateStatusBar() {
    const st = E.state;
    if (!st) return;
    $('exStSession').textContent = `Virtual Session: ${st.session_id} (${st.device_id})`;
    $('exStEvents').textContent = `Recorded Events: ${st.events.length}`;
    $('exStIntegrity').textContent = `Hash Chain: ${st.integrity.consistent ? 'Internally consistent' : 'Failure'} (${st.integrity.sha256.slice(0, 12)}…)`;
  }

  function renderProgressBar() {
    const prog = (E.state && E.state.progress) || {};
    const doneCount = Object.values(prog).filter(Boolean).length;
    $('expProgressBar').innerHTML = `
      <span class="mono-xs muted" style="margin-right:4px;">Progress: <strong>${doneCount}/5</strong></span>
      ${EXPERIENCES.map(x => `
        <button type="button" class="exp-step-btn ${E.activeExp === x.id ? 'active' : ''} ${prog[x.id] ? 'done' : ''}" data-exp="${x.id}">
          <span class="exp-step-dot">${prog[x.id] ? '✓' : x.id}</span>
          <span>${esc(x.title)}</span>
        </button>`).join('')}
      <label style="margin-left:auto;font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;">
        <input type="checkbox" id="exTechToggle" ${E.showTech ? 'checked' : ''}> Show technical fields
      </label>
      <button type="button" class="btn btn-xs" id="exResetAll">Reset Sandbox</button>`;

    $('expProgressBar').querySelectorAll('[data-exp]').forEach(btn => {
      btn.onclick = () => switchExp(btn.dataset.exp);
    });
    $('exTechToggle').onchange = (e) => { E.showTech = e.target.checked; renderStage(); };
    $('exResetAll').onclick = async () => {
      stopReplay();
      const res = await api('/api/explore/reset', { method: 'POST', json: { scope: 'all' } });
      E.state = res.state;
      E.rpIndex = 0;
      toast('Explore sandbox reset');
      renderAll();
    };
  }

  async function switchExp(id) {
    stopReplay();
    E.activeExp = id;
    if ((id === 'C' || id === 'E') && !E.demoReplay) {
      try { E.demoReplay = await api('/api/explore/demo-replay'); } catch (_) {}
    }
    if (id === 'C' || id === 'E') {
      try {
        const pr = await api('/api/explore/progress', { method: 'POST', json: { experience: id } });
        if (E.state) E.state.progress = pr.progress;
      } catch (_) {}
    }
    renderAll();
  }

  function renderAll() {
    renderProgressBar();
    updateStatusBar();
    renderStage();
  }

  function renderStage() {
    const host = $('exploreStage');
    if (!E.state) return;
    if (E.activeExp === 'A' || E.activeExp === 'B') renderHandsetExperience(host, E.activeExp);
    else if (E.activeExp === 'C') renderReplayExperience(host);
    else if (E.activeExp === 'D') renderTamperExperience(host);
    else if (E.activeExp === 'E') renderHeatmapExperience(host);
  }

  // =========================================================================
  // EXPERIENCES A & B — Interactive Virtual Handset + Live Explanation Feed
  // =========================================================================
  function renderHandsetExperience(host, mode) {
    const st = E.state;
    const isB = (mode === 'B');
    const ds = st.deletion_stats || { confirmed: 0, cancelled_attempts: 0 };
    const head = isB ? {
      eyebrow: 'EXPERIENCE B · DELETION RECONSTRUCTION',
      title: 'Deleted but Not Forgotten',
      obj: 'Open Messages (or Gallery), select a conversation or image, tap or hold an item, and choose Delete. Watch it disappear from the phone screen while its deletion event stays permanently recorded in the forensic log.',
      sig: 'Investigators often find evidence that an item was deleted even when it is no longer visible in the app. Deleting a simulated message does not erase the historical interaction log.',
      lim: 'Important distinction: this reconstructs a retained deletion event — it does NOT recover deleted file contents from unallocated phone storage, and cannot prove intent.',
    } : {
      eyebrow: 'EXPERIENCE A · INTERACTION TRACES',
      title: 'The Invisible Digital Trail',
      obj: 'Swipe up on the Lock screen (or click Unlock), then tap Messages, Gallery, Contacts, or Notes to browse simulated items. Every single tap and screen transition generates a cryptographically chained evidence record.',
      sig: 'Everyday actions — unlocking, opening an app, viewing a message or contact — create an ordered digital trail that forensic examiners use to establish what happened on a device.',
      lim: 'Interaction metadata shows what occurred on the screen, not who was physically holding the handset or why they performed an action.',
    };

    const feedEvs = st.events.slice().reverse();
    const delObjs = (st.deleted_activity || []).filter(d => d.deleted || (d.cancelled && d.cancelled.length));

    host.innerHTML = `
      <div class="explore-card-head">
        <div>
          <div class="landing-eyebrow mono-xs">${head.eyebrow}</div>
          <h1>${head.title}</h1>
          <p><strong>Instructions:</strong> ${head.obj}</p>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <button type="button" class="btn btn-xs" id="exResetPhone">Restart Virtual Handset</button>
          <button type="button" class="btn btn-xs btn-primary" id="exNextStep">${isB ? 'Next: C. Reconstruct →' : 'Next: B. Deletions →'}</button>
        </div>
      </div>

      ${isB ? `<div class="notice-box ${ds.confirmed > 0 ? 'ok' : 'warn'}" style="margin-top:10px;margin-bottom:0;">
        <strong>Retained Deletion Trail:</strong> Confirmed deletions: <strong>${ds.confirmed}</strong> · Cancelled deletion attempts: <strong>${ds.cancelled_attempts}</strong>.
        ${delObjs.length ? ' Recorded objects: ' + delObjs.map(d => `<span class="mono-xs">${esc(d.object_id)} (${esc(d.status)})</span>`).join(', ') : ' Try opening Messages → selecting a thread → clicking a message bubble → tapping Delete.'}
      </div>` : ''}

      <div class="explore-handset-grid" style="margin-top:10px;">
        <div class="virtual-phone-stage">
          <div class="phone-frame">
            <canvas id="exPhoneCanvas" width="240" height="320" style="width:240px;height:320px;"></canvas>
            <div class="phone-caption">VIRTUAL HANDSET · CLICK OR DRAG</div>
          </div>
          <div class="mono-xs muted" style="text-align:center;">
            Screen: <strong>${esc(st.screen)}</strong> · App: <strong>${esc(st.app)}</strong>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:center;">
            <button type="button" class="btn btn-xs" id="vpUnlock" ${st.screen !== 'lock' ? 'disabled' : ''}>Swipe Up (Unlock)</button>
            <button type="button" class="btn btn-xs" id="vpBack" ${['lock', 'home'].includes(st.screen) ? 'disabled' : ''}>Back</button>
            <button type="button" class="btn btn-xs" id="vpHome" ${['lock', 'home'].includes(st.screen) ? 'disabled' : ''}>Home</button>
          </div>
          <div class="muted" style="font-size:11px;text-align:center;line-height:1.35;">
            Supported apps in Explore Mode: <strong>Messages</strong>, <strong>Gallery</strong>, <strong>Contacts</strong>, and <strong>Notes</strong>. Tap an item or press &amp; hold to trigger options.
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <h2 class="panel-title">Live Forensic Interaction Feed (${st.events.length} records · SHA-256 Chained)</h2>
            ${badgeHtml(st.integrity.consistent ? 'verified' : 'failed', st.integrity.consistent ? 'Hash Chain Consistent' : 'Chain Failure')}
          </div>
          <div style="max-height:460px;overflow-y:auto;">
            ${feedEvs.map(ev => {
              const ex = ev.explanation || {};
              return `<div class="feed-card">
                <div class="feed-card-top">
                  <span><strong>#${ev.seq}</strong> · ${esc(ex.what_happened)}</span>
                  <span class="mono-xs muted">${esc(ev.event_type)} · ${esc(ev.app)}</span>
                </div>
                <div class="feed-explain-grid">
                  <div><strong>What was recorded</strong>${esc(ex.what_recorded)}</div>
                  <div><strong>Why it could matter</strong>${esc(ex.why_it_matters)}</div>
                  <div style="grid-column:1 / -1;"><strong>What cannot be inferred</strong><span class="muted">${esc(ex.cannot_infer)}</span></div>
                </div>
                ${E.showTech ? `<details open style="margin-top:6px;"><summary class="mono-xs" style="cursor:pointer;color:var(--accent);">Technical Evidence Record</summary>
                  <div class="mono-xs" style="margin-top:4px;padding:6px;background:var(--bg-main);border:1px solid var(--border);word-break:break-all;">
                    event_id=${esc(ev.event_id)} · seq=${ev.seq} · utc=${esc(fmtUtc(ev.utc_ms))} · uptime=${ev.uptime_ms}ms<br>
                    screen=${esc(ev.prev_screen || 'null')} → ${esc(ev.screen || 'null')} · gesture=${esc(ev.gesture || 'null')} ${ev.touch_x0 != null ? `(${ev.touch_x0},${ev.touch_y0})→(${ev.touch_x1},${ev.touch_y1}) ${ev.duration_ms}ms` : ''}<br>
                    prev_hash=${esc(ev.prev_hash)}<br>
                    hash=${esc(ev.hash)}
                  </div></details>` : ''}
              </div>`;
            }).join('')}
          </div>
        </div>
      </div>

      <div class="landing-facts" style="margin-top:10px;grid-template-columns:1fr 1fr;">
        <div class="fact-item"><h3>Forensic Significance</h3><p>${head.sig}</p></div>
        <div class="fact-item"><h3>Limitations</h3><p>${head.lim}</p></div>
      </div>`;

    const canvas = $('exPhoneCanvas');
    VestigePhone.render(canvas, E.phone, st.preview_record, new Set(st.deleted_ids || []));

    // Real pointer-down / pointer-up gesture capture on the 240x320 virtual screen
    let ptrDown = null;
    canvas.onpointerdown = (ev) => {
      const rect = canvas.getBoundingClientRect();
      const x = Math.round(((ev.clientX - rect.left) / rect.width) * 240);
      const y = Math.round(((ev.clientY - rect.top) / rect.height) * 320);
      ptrDown = { x, y, t: performance.now() };
      canvas.setPointerCapture && canvas.setPointerCapture(ev.pointerId);
    };
    canvas.onpointerup = async (ev) => {
      if (!ptrDown) return;
      const rect = canvas.getBoundingClientRect();
      const x1 = Math.round(((ev.clientX - rect.left) / rect.width) * 240);
      const y1 = Math.round(((ev.clientY - rect.top) / rect.height) * 320);
      const dur = Math.max(30, Math.round(performance.now() - ptrDown.t));
      const dx = x1 - ptrDown.x, dy = y1 - ptrDown.y;
      const dist = Math.hypot(dx, dy);
      let gesture = 'TAP';
      if (dist >= 32) {
        if (Math.abs(dx) >= Math.abs(dy)) gesture = dx > 0 ? 'SWIPE_RIGHT' : 'SWIPE_LEFT';
        else gesture = dy > 0 ? 'SWIPE_DOWN' : 'SWIPE_UP';
      } else if (dur >= 450) {
        gesture = 'LONG_PRESS';
      }
      const p0 = ptrDown;
      ptrDown = null;
      await sendVirtualGesture(gesture, p0.x, p0.y, x1, y1, dur);
    };

    $('vpUnlock').onclick = () => sendVirtualGesture('SWIPE_UP', 120, 285, 120, 125, 190);
    $('vpBack').onclick = () => sendVirtualGesture('TAP', 22, 28, 22, 28, 80);
    $('vpHome').onclick = () => sendVirtualGesture('SWIPE_UP', 120, 310, 120, 150, 180);
    $('exResetPhone').onclick = async () => {
      const res = await api('/api/explore/reset', { method: 'POST', json: { scope: 'virtual' } });
      E.state = res.state;
      toast('Virtual handset restarted');
      renderAll();
    };
    $('exNextStep').onclick = () => switchExp(isB ? 'C' : 'B');
  }

  async function sendVirtualGesture(gesture, x0, y0, x1, y1, duration_ms) {
    try {
      const res = await api('/api/explore/interact', {
        method: 'POST', json: { gesture, x0, y0, x1, y1, duration_ms }
      });
      E.state = res.state;
      renderAll();
    } catch (err) {
      toast(err.message);
    }
  }

  // =========================================================================
  // EXPERIENCE C — Reconstructing the Past (Timeline + Screen Replay)
  // =========================================================================
  function renderReplayExperience(host) {
    const useVirtual = E.rpSource === 'virtual' && E.state.events.length > 1;
    const evs = useVirtual ? E.state.events : ((E.demoReplay && E.demoReplay.events) || E.state.events);
    if (E.rpIndex >= evs.length) E.rpIndex = Math.max(0, evs.length - 1);

    host.innerHTML = `
      <div class="explore-card-head">
        <div>
          <div class="landing-eyebrow mono-xs">EXPERIENCE C · TIMELINE &amp; SCREEN RECONSTRUCTION</div>
          <h1>Reconstructing the Past</h1>
          <p><strong>Instructions:</strong> Press <strong>Play</strong> or drag the timeline slider to step through a recorded session. Notice how investigators combine sequence numbers, timestamps, screen transitions, and touch coordinates to reconstruct the exact order of events.</p>
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
          <select id="exRpSrc">
            <option value="demo" ${!useVirtual ? 'selected' : ''}>Synthetic Demo Session (s02_deleted_items)</option>
            <option value="virtual" ${useVirtual ? 'selected' : ''} ${E.state.events.length <= 1 ? 'disabled' : ''}>Your Virtual Handset Session (${E.state.events.length} events)</option>
          </select>
          <button type="button" class="btn btn-xs btn-primary" id="exNextD">Next: D. Integrity →</button>
        </div>
      </div>

      <div class="explore-handset-grid" style="margin-top:10px;">
        <div class="virtual-phone-stage">
          <div class="phone-frame">
            <canvas id="exRpCanvas" width="240" height="320" style="width:240px;height:320px;"></canvas>
            <div class="phone-caption">RECONSTRUCTION · NOT A SCREENSHOT</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:center;">
            <button type="button" class="btn btn-xs" id="exRpRestart">Restart</button>
            <button type="button" class="btn btn-xs" id="exRpPrev">Prev</button>
            <button type="button" class="btn btn-xs btn-primary" id="exRpPlay">${E.rpTimer ? 'Pause' : 'Play'}</button>
            <button type="button" class="btn btn-xs" id="exRpNext">Next</button>
          </div>
          <input type="range" id="exRpScrub" class="replay-scrubber" style="width:100%;" min="0" max="${Math.max(0, evs.length - 1)}" value="${E.rpIndex}">
          <div class="mono-xs muted" id="exRpCounter">1 / ${evs.length}</div>
        </div>

        <div style="display:flex;flex-direction:column;gap:10px;">
          <div class="panel">
            <div class="panel-header"><h2 class="panel-title">Chronological Event Explanation</h2>
              <span class="badge badge-warning">${useVirtual ? 'Simulated Virtual Session' : 'Synthetic Demo Session'}</span></div>
            <div style="padding:12px;" id="exRpExplain"></div>
          </div>
          <div class="chart-box" id="exRpTimeline" style="min-height:340px;"></div>
        </div>
      </div>

      <div class="landing-facts" style="margin-top:10px;grid-template-columns:1fr 1fr;">
        <div class="fact-item"><h3>How Order Is Established</h3><p>Each record carries a monotonic sequence number (<span class="mono-xs">seq</span>), monotonic uptime, and a hash link to the previous record. Even if a device clock is unsynchronized, sequence order within a boot remains reliable.</p></div>
        <div class="fact-item"><h3>Limitations</h3><p>Displayed screens are visual reconstructions derived from logged coordinates and state transitions, not actual device screenshots. Dashed swipe lines are linear approximations between start and end points.</p></div>
      </div>`;

    const deletedBeforeIdx = (idx) => {
      const s = new Set();
      for (let i = 0; i < idx; i++) {
        if (evs[i].event_type === 'OBJECT_DELETE' && evs[i].object_id) s.add(evs[i].object_id);
      }
      return s;
    };

    const drawFrame = () => {
      const ev = evs[E.rpIndex];
      if (!ev) return;
      VestigePhone.render($('exRpCanvas'), E.phone, ev, deletedBeforeIdx(E.rpIndex));
      $('exRpScrub').value = E.rpIndex;
      $('exRpCounter').textContent = `Event ${E.rpIndex + 1} of ${evs.length} (seq #${ev.seq})`;
      const ex = ev.explanation || {};
      $('exRpExplain').innerHTML = `
        <p style="margin:0 0 8px;font-size:13.5px;"><strong>${esc(ex.what_happened)}</strong></p>
        <div class="feed-explain-grid">
          <div><strong>What was recorded</strong>${esc(ex.what_recorded)}</div>
          <div><strong>Why it matters</strong>${esc(ex.why_it_matters)}</div>
          <div style="grid-column:1 / -1;"><strong>Limitation</strong><span class="muted">${esc(ex.cannot_infer)}</span></div>
        </div>
        ${E.showTech ? `<div class="mono-xs" style="margin-top:8px;padding:6px;background:var(--bg-main);border:1px solid var(--border);word-break:break-all;">
          ${esc(ev.event_id)} · utc=${esc(fmtUtc(ev.utc_ms))} · uptime=${ev.uptime_ms}ms · hash=${esc(ev.hash)}</div>` : ''}`;
    };

    VestigeCharts.renderTimeline($('exRpTimeline'), evs, [], 'seq', (key) => {
      const idx = evs.findIndex(x => x.key === key);
      if (idx >= 0) { E.rpIndex = idx; drawFrame(); }
    });

    $('exRpSrc').onchange = (e) => { stopReplay(); E.rpSource = e.target.value; E.rpIndex = 0; renderReplayExperience(host); };
    $('exRpRestart').onclick = () => { stopReplay(); $('exRpPlay').textContent = 'Play'; E.rpIndex = 0; drawFrame(); };
    $('exRpPrev').onclick = () => { stopReplay(); $('exRpPlay').textContent = 'Play'; E.rpIndex = Math.max(0, E.rpIndex - 1); drawFrame(); };
    $('exRpNext').onclick = () => { stopReplay(); $('exRpPlay').textContent = 'Play'; E.rpIndex = Math.min(evs.length - 1, E.rpIndex + 1); drawFrame(); };
    $('exRpScrub').oninput = (e) => { E.rpIndex = Number(e.target.value); drawFrame(); };
    $('exRpPlay').onclick = () => {
      if (E.rpTimer) { stopReplay(); $('exRpPlay').textContent = 'Play'; return; }
      if (E.rpIndex >= evs.length - 1) E.rpIndex = 0;
      $('exRpPlay').textContent = 'Pause';
      E.rpTimer = setInterval(() => {
        if (E.rpIndex < evs.length - 1) { E.rpIndex++; drawFrame(); }
        else { stopReplay(); if ($('exRpPlay')) $('exRpPlay').textContent = 'Play'; }
      }, 650);
    };
    $('exNextD').onclick = () => switchExp('D');
    drawFrame();
  }

  // =========================================================================
  // EXPERIENCE D — Can Evidence Be Trusted? (Real Tamper Verification)
  // =========================================================================
  function renderTamperExperience(host) {
    const t = E.state.tamper;
    const d = t.disposable;
    const o = t.original;
    const cls = d.state === 'verified' ? 'ok' : (d.state === 'failed' || d.state === 'ref_failed') ? 'fail' : 'warn';

    host.innerHTML = `
      <div class="explore-card-head">
        <div>
          <div class="landing-eyebrow mono-xs">EXPERIENCE D · CRYPTOGRAPHIC INTEGRITY &amp; TAMPER DETECTION</div>
          <h1>Can Evidence Be Trusted?</h1>
          <p><strong>Instructions:</strong> Try modifying, removing, or reordering records in the <strong>disposable working copy</strong> below — then click <strong>Recompute Hash Chain</strong> to see why hash chaining alone is not enough without a separately preserved trusted reference.</p>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <button type="button" class="btn btn-xs" id="exTmpReset">Reset Copy</button>
          <button type="button" class="btn btn-xs btn-primary" id="exNextE">Next: E. Touch Heatmap →</button>
        </div>
      </div>

      <div class="panel" style="margin-top:10px;padding:10px 12px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <span class="ctx-label">Try tampering on disposable copy:</span>
          <button type="button" class="btn btn-sm" data-tamper="modify">1. Modify a Record</button>
          <button type="button" class="btn btn-sm" data-tamper="delete">2. Remove a Record</button>
          <button type="button" class="btn btn-sm" data-tamper="reorder">3. Reorder Records</button>
          <button type="button" class="btn btn-sm btn-danger" data-tamper="recompute">4. Recompute Hash Chain</button>
          <button type="button" class="btn btn-sm" data-tamper="reset">Reset to Original</button>
        </div>
      </div>

      <div class="notice-box ${cls}" style="margin-top:10px;margin-bottom:0;">
        <strong>Real Verification Engine Result:</strong> ${badgeHtml(d.state, d.label)} — ${esc(t.last_action)}<br>
        <span class="mono-xs">Internal hash chain: <strong>${d.internal_consistent ? 'CONSISTENT' : 'BROKEN'}</strong> · Trusted reference match: <strong>${d.reference_match ? 'MATCH' : 'MISMATCH'}</strong></span>
      </div>

      <div class="lab-split" style="margin-top:10px;">
        <div class="panel">
          <div class="panel-header"><h2 class="panel-title">Preserved Original (Read-Only · ${o.count} records)</h2>${badgeHtml(o.state, 'Untouched Original')}</div>
          ${E.showTech ? `<div class="mono-xs muted" style="padding:6px 10px;border-bottom:1px solid var(--border);word-break:break-all;">SHA-256: ${esc(o.sha256)}</div>` : ''}
          <div class="table-wrap" style="max-height:280px;">
            <table class="data-table"><thead><tr><th>Seq</th><th>Type</th><th>Action / Object</th><th>Outcome</th></tr></thead>
            <tbody>${o.records.map(r => `<tr>
              <td class="mono-xs">${r.seq}</td><td class="mono-xs">${esc(r.event_type)}</td>
              <td>${esc(r.action || '—')}${r.object_id ? ` · <span class="mono-xs">${esc(r.object_id)}</span>` : ''}</td>
              <td class="mono-xs">${esc(r.outcome || '—')}</td>
            </tr>`).join('')}</tbody></table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h2 class="panel-title">Disposable Working Copy (${d.count} records)</h2>${badgeHtml(d.state, d.label)}</div>
          ${E.showTech ? `<div class="mono-xs muted" style="padding:6px 10px;border-bottom:1px solid var(--border);word-break:break-all;">SHA-256: ${esc(d.sha256)}</div>` : ''}
          <div class="table-wrap" style="max-height:280px;">
            <table class="data-table"><thead><tr><th>Seq</th><th>Type</th><th>Action / Object</th><th>Verification</th></tr></thead>
            <tbody>${d.records.map(r => `<tr class="${r.codes && r.codes.length ? 'diff-delete' : ''}">
              <td class="mono-xs">${r.seq}</td><td class="mono-xs">${esc(r.event_type)}</td>
              <td>${esc(r.action || '—')}${r.object_id ? ` · <span class="mono-xs">${esc(r.object_id)}</span>` : ''} (${esc(r.outcome || '—')})</td>
              <td>${r.codes && r.codes.length ? badgeHtml('failed', r.codes.join(', ')) : badgeHtml('verified', 'Chain OK')}</td>
            </tr>`).join('')}</tbody></table>
          </div>
        </div>
      </div>

      ${d.findings.length ? `<div class="panel" style="margin-top:10px;">
        <div class="panel-header"><h2 class="panel-title">Detected Integrity Findings (${d.findings.length})</h2></div>
        <table class="data-table"><thead><tr><th>Line</th><th>Code</th><th>Severity</th><th>Plain-Language Explanation</th></tr></thead>
        <tbody>${d.findings.map(f => `<tr>
          <td class="mono-xs">${f.line_no || '—'}</td><td class="mono-xs">${esc(f.code)}</td>
          <td>${badgeHtml(f.severity, f.severity)}</td><td>${esc(f.message)}</td>
        </tr>`).join('')}</tbody></table>
      </div>` : ''}

      <div class="landing-facts" style="margin-top:10px;grid-template-columns:1fr 1fr;">
        <div class="fact-item"><h3>Why SHA-256 + Trusted References Matter</h3><p>Every record's SHA-256 hash depends on its exact fields AND the previous record's hash. Editing, removing, or swapping a record breaks the chain immediately. If an attacker rewrites the whole log and recomputes the chain, only an <strong>independently preserved trusted reference</strong> catches the forgery.</p></div>
        <div class="fact-item"><h3>Critical Limitation</h3><p>A consistent hash chain never proves authorship or identity by itself. It confirms mathematical consistency of bytes — never who created them.</p></div>
      </div>`;

    const runOp = async (op) => {
      try {
        const res = await api('/api/explore/tamper', { method: 'POST', json: { op } });
        E.state.tamper = res.tamper;
        E.state.progress = res.progress;
        renderAll();
      } catch (err) { toast(err.message); }
    };
    host.querySelectorAll('[data-tamper]').forEach(btn => { btn.onclick = () => runOp(btn.dataset.tamper); });
    $('exTmpReset').onclick = () => runOp('reset');
    $('exNextE').onclick = () => switchExp('E');
  }

  // =========================================================================
  // EXPERIENCE E — Where Did You Touch? (Spatial Touch Heatmap)
  // =========================================================================
  function renderHeatmapExperience(host) {
    const vTouches = E.state.events.filter(e => e.gesture);
    const dTouches = ((E.demoReplay && E.demoReplay.events) || []).filter(e => e.gesture);
    if (E.hmSource === 'virtual' && vTouches.length === 0 && dTouches.length > 0) {
      E.hmSource = 'demo';
    }
    const useVirtual = E.hmSource === 'virtual';
    const touches = useVirtual ? vTouches : dTouches;

    host.innerHTML = `
      <div class="explore-card-head">
        <div>
          <div class="landing-eyebrow mono-xs">EXPERIENCE E · SPATIAL INTERACTION ANALYSIS</div>
          <h1>Where Did You Touch?</h1>
          <p><strong>Instructions:</strong> Inspect the 240×320 touch-down density heatmap below. Toggle the simulated screen layout overlay to see how clusters align with buttons, navigation bars, and list rows.</p>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <select id="exHmSrc">
            <option value="virtual" ${useVirtual ? 'selected' : ''}>Your Virtual Handset Touches (${vTouches.length})</option>
            <option value="demo" ${!useVirtual ? 'selected' : ''}>Synthetic Demo Dataset (${dTouches.length} touches)</option>
          </select>
          <label style="font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;">
            <input type="checkbox" id="exHmOv" ${E.hmOverlay ? 'checked' : ''}> Screen overlay
          </label>
          <a href="/investigator" class="btn btn-xs btn-primary" style="text-decoration:none;">Open Investigator Mode →</a>
        </div>
      </div>

      <div class="charts-grid" style="margin-top:10px;">
        <div class="chart-box tall" id="exHmPlot"></div>
        <div class="chart-box" id="exHmGest"></div>
      </div>

      <div class="landing-facts" style="margin-top:10px;grid-template-columns:1fr 1fr;">
        <div class="fact-item"><h3>Forensic Significance</h3><p>Spatial density maps help examiners correlate recorded coordinates against known interface targets (such as Back buttons, confirmation dialogs, or keypad regions) to corroborate screen-state transitions.</p></div>
        <div class="fact-item"><h3>Strict Limitation</h3><p>A touch heatmap shows where contact coordinates fell on the 240×320 display. It <strong>never</strong> proves physical user identity, biometric authorship, or criminal intent.</p></div>
      </div>`;

    VestigeCharts.renderTouchHeatmap($('exHmPlot'), touches, E.hmOverlay);
    VestigeCharts.renderGestureFreq($('exHmGest'), touches);
    $('exHmSrc').onchange = (e) => { E.hmSource = e.target.value; renderHeatmapExperience(host); };
    $('exHmOv').onchange = (e) => { E.hmOverlay = e.target.checked; VestigeCharts.renderTouchHeatmap($('exHmPlot'), touches, E.hmOverlay); };
  }

  init();
})();
