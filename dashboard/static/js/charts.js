/* VESTIGE Plotly Forensic Visualisations (Offline)
 * Restrained Parchment & Burgundy palette; exact 240x320 screen boundaries,
 * optional simulated-screen overlay, and explicit physical/count units.
 */
(function () {
  const LAYOUT_BASE = {
    paper_bgcolor: '#FFFCF7',
    plot_bgcolor: '#FFFCF7',
    autosize: true,
    font: { family: "Inter, 'Source Sans 3', 'Segoe UI', sans-serif", size: 11, color: '#30282A' },
    margin: { l: 58, r: 20, t: 42, b: 48 },
  };
  const CONFIG = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d'] };

  function renderTimeline(el, events, anomalies, axisMode, onSelect) {
    if (!el || typeof Plotly === 'undefined') return;
    if (!events.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No events match the active filters.</p>'; return; }

    const anomKeys = new Set();
    (anomalies || []).forEach(a => (a.keys || []).forEach(k => anomKeys.add(k)));

    const useUtc = axisMode === 'utc' && events.some(e => e.utc_ms != null);
    const xVal = (e) => {
      if (useUtc && e.utc_ms != null) return new Date(e.utc_ms).toISOString();
      if (axisMode === 'uptime') return e.uptime_ms / 1000.0;
      return e.idx + 1;
    };

    const tracks = [
      { name: 'Anomalies', color: '#B34242', symbol: 'diamond', match: e => anomKeys.has(e.key) },
      { name: 'Clock sync', color: '#526E86', symbol: 'triangle-up', match: e => e.event_type === 'CLOCK_SYNC' },
      { name: 'Session bounds', color: '#30282A', symbol: 'square', match: e => ['SESSION_START', 'SESSION_END', 'RESTART_DETECTED', 'LOCK', 'UNLOCK'].includes(e.event_type) },
      { name: 'Deletions', color: '#A47936', symbol: 'x', match: e => e.event_type === 'OBJECT_DELETE' || e.outcome === 'cancelled' },
      { name: 'Touch gestures', color: '#783D49', symbol: 'circle', match: e => Boolean(e.gesture) },
      { name: 'Screens & objects', color: '#756B65', symbol: 'circle-open', match: e => ['OBJECT_VIEW', 'OBJECT_CREATE', 'TEXT_ENTRY', 'SETTING_CHANGE', 'SCREEN_CHANGE'].includes(e.event_type) },
      { name: 'Applications', color: '#426C51', symbol: 'triangle-right', match: e => ['APP_OPEN', 'APP_CLOSE'].includes(e.event_type) },
    ];

    const traces = tracks.map(tr => {
      const pts = events.filter(e => (!useUtc || e.utc_ms != null) && tr.match(e));
      return {
        type: 'scatter',
        mode: 'markers',
        name: tr.name,
        x: pts.map(xVal),
        y: pts.map(() => tr.name),
        customdata: pts.map(e => e.key),
        text: pts.map(e =>
          `${e.event_id} (seq ${e.seq})<br>` +
          `Type: ${e.event_type} · App: ${e.app}<br>` +
          `Action: ${e.action || '-'} · Object: ${e.object_id || '-'}<br>` +
          `UTC: ${e.utc_ms != null ? new Date(e.utc_ms).toISOString() : 'Unsynced (null)'}<br>` +
          `Uptime: ${e.uptime_ms} ms`
        ),
        hovertemplate: '%{text}<extra></extra>',
        marker: { color: tr.color, size: 9, symbol: tr.symbol, line: { width: 0.7, color: '#30282A' } },
      };
    });

    const xTitle = useUtc ? 'Recorded UTC Timestamp (unsynced events omitted in UTC mode)' :
      (axisMode === 'uptime' ? 'Monotonic Uptime (seconds since boot)' : 'Reconstructed Sequence Order (event index)');

    const layout = Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Forensic Event Timeline (' + (useUtc ? 'Recorded UTC' : axisMode === 'uptime' ? 'Monotonic Uptime' : 'Sequence Order') + ')', font: { size: 13 }, x: 0.01 },
      margin: { l: 128, r: 20, t: 42, b: 56 },
      height: 375,
      xaxis: { title: xTitle, gridcolor: '#EAE4DB', linecolor: '#DDD5CA', automargin: true },
      yaxis: { categoryorder: 'array', categoryarray: tracks.map(t => t.name).reverse(), gridcolor: '#EAE4DB', automargin: true },
      legend: { orientation: 'h', y: -0.24 },
      hovermode: 'closest',
    });

    Plotly.react(el, traces, layout, CONFIG);
    el.removeAllListeners && el.removeAllListeners('plotly_click');
    el.on('plotly_click', (d) => {
      if (d && d.points && d.points[0] && onSelect) onSelect(d.points[0].customdata);
    });
  }

  function renderTouchHeatmap(el, touches, showOverlay) {
    if (!el || typeof Plotly === 'undefined') return;
    if (!touches.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No touch coordinates match the active filters.</p>'; return; }
    const xs = touches.map(e => e.touch_x0);
    const ys = touches.map(e => e.touch_y0);

    const shapes = [
      // Exact 240x320 simulated screen perimeter
      { type: 'rect', x0: 0, y0: 0, x1: 240, y1: 320, line: { color: '#30282A', width: 1.5 }, fillcolor: 'rgba(0,0,0,0)' },
    ];
    const annotations = [];
    if (showOverlay) {
      // Status bar (0..16), Header (16..44), Nav bar (300..320), Home 3x3 grid guides (92..296)
      shapes.push(
        { type: 'rect', x0: 0, y0: 0, x1: 240, y1: 16, fillcolor: 'rgba(38,29,31,0.14)', line: { color: '#756B65', width: 0.8 } },
        { type: 'rect', x0: 0, y0: 16, x1: 240, y1: 44, fillcolor: 'rgba(234,228,219,0.35)', line: { color: '#756B65', width: 0.8 } },
        { type: 'rect', x0: 0, y0: 300, x1: 240, y1: 320, fillcolor: 'rgba(234,228,219,0.45)', line: { color: '#756B65', width: 0.8 } },
        { type: 'line', x0: 80, y0: 92, x1: 80, y1: 296, line: { color: '#756B65', width: 0.7, dash: 'dot' } },
        { type: 'line', x0: 160, y0: 92, x1: 160, y1: 296, line: { color: '#756B65', width: 0.7, dash: 'dot' } },
        { type: 'line', x0: 0, y0: 92, x1: 240, y1: 92, line: { color: '#756B65', width: 0.7, dash: 'dot' } },
        { type: 'line', x0: 0, y0: 160, x1: 240, y1: 160, line: { color: '#756B65', width: 0.7, dash: 'dot' } },
        { type: 'line', x0: 0, y0: 228, x1: 240, y1: 228, line: { color: '#756B65', width: 0.7, dash: 'dot' } }
      );
      annotations.push(
        { x: 120, y: 8, text: 'Status Bar', showarrow: false, font: { size: 8.5, color: '#30282A' } },
        { x: 120, y: 30, text: 'App Header / Back', showarrow: false, font: { size: 8.5, color: '#30282A' } },
        { x: 120, y: 310, text: 'Home Nav Bar', showarrow: false, font: { size: 8.5, color: '#30282A' } }
      );
    }

    const traces = [
      {
        type: 'histogram2d',
        x: xs, y: ys,
        autobinx: false, xbins: { start: 0, end: 240, size: 20 },
        autobiny: false, ybins: { start: 0, end: 320, size: 20 },
        colorscale: [[0, '#FFFCF7'], [0.25, '#E6D3D6'], [0.6, '#A66A77'], [1, '#783D49']],
        colorbar: { title: { text: 'Touches<br>(count)', side: 'top' }, thickness: 12, len: 0.85 },
        hovertemplate: 'X bin: %{x} px<br>Y bin: %{y} px<br>Touches: %{z} count<extra></extra>',
      },
      {
        type: 'scatter', mode: 'markers', name: 'Touch-down',
        x: xs, y: ys,
        text: touches.map(e => `${e.event_id}: ${e.gesture} (${e.touch_x0} px, ${e.touch_y0} px) in ${e.app}`),
        hovertemplate: '%{text}<extra></extra>',
        marker: { color: '#30282A', size: 4.5, opacity: 0.55 },
      },
    ];
    const layout = Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Touch-Down Density (240 × 320 px, origin top-left)', font: { size: 12.5 }, x: 0.02 },
      height: 410,
      margin: { l: 56, r: 24, t: 44, b: 48 },
      xaxis: {
        title: 'Screen X Coordinate (px, 0–239)',
        range: [0, 240], dtick: 40, fixedrange: true, constrain: 'domain',
        gridcolor: '#EAE4DB', zeroline: false,
      },
      yaxis: {
        title: 'Screen Y Coordinate (px, 0–319)',
        range: [320, 0], dtick: 40, fixedrange: true, constrain: 'domain',
        scaleanchor: 'x', scaleratio: 1, gridcolor: '#EAE4DB', zeroline: false,
      },
      shapes,
      annotations,
      showlegend: false,
    });
    Plotly.react(el, traces, layout, CONFIG);
  }

  function renderGestureFreq(el, touches) {
    if (!el || typeof Plotly === 'undefined') return;
    if (!touches.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No gesture records match the active filters.</p>'; return; }
    const counts = {};
    touches.forEach(e => { counts[e.gesture] = (counts[e.gesture] || 0) + 1; });
    const keys = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
    Plotly.react(el, [{
      type: 'bar', orientation: 'h',
      y: keys, x: keys.map(k => counts[k]),
      marker: { color: '#783D49' },
      hovertemplate: '%{y}: %{x} touch events<extra></extra>',
    }], Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Gesture Frequency (count)', font: { size: 12.5 }, x: 0.02 },
      margin: { l: 110, r: 20, t: 42, b: 44 },
      height: 320,
      xaxis: { title: 'Recorded Touch Events (count)', gridcolor: '#EAE4DB', automargin: true },
      yaxis: { autorange: 'reversed', automargin: true },
    }), CONFIG);
  }

  function renderDurationHist(el, touches) {
    if (!el || typeof Plotly === 'undefined') return;
    if (!touches.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No touch duration records match the active filters.</p>'; return; }
    Plotly.react(el, [{
      type: 'histogram',
      x: touches.map(e => e.duration_ms),
      marker: { color: '#526E86', line: { color: '#30282A', width: 0.5 } },
      hovertemplate: 'Duration %{x} ms: %{y} touch events<extra></extra>',
    }], Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Touch Duration Distribution (ms)', font: { size: 12.5 }, x: 0.02 },
      height: 320,
      xaxis: { title: 'Touch Duration (ms)', gridcolor: '#EAE4DB', automargin: true },
      yaxis: { title: 'Touch Events (count)', gridcolor: '#EAE4DB', automargin: true },
    }), CONFIG);
  }

  function renderSwipeMetrics(el, touches) {
    if (!el || typeof Plotly === 'undefined') return;
    const swipes = touches.filter(e => e.gesture && (e.gesture.startsWith('SWIPE_') || e.gesture === 'DRAG'));
    if (!swipes.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No swipe or drag gestures match the active filters.</p>'; return; }
    const palette = { SWIPE_UP: '#783D49', SWIPE_DOWN: '#A47936', SWIPE_LEFT: '#526E86', SWIPE_RIGHT: '#426C51', DRAG: '#756B65' };
    const groups = {};
    swipes.forEach(e => { (groups[e.gesture] = groups[e.gesture] || []).push(e); });
    const traces = Object.keys(groups).map(g => ({
      type: 'scatter', mode: 'markers', name: g,
      x: groups[g].map(e => e.distance_px),
      y: groups[g].map(e => e.speed_pxps),
      text: groups[g].map(e =>
        `${e.event_id}: ${g}<br>` +
        `Distance: ${e.distance_px} px · Speed: ${e.speed_pxps} px/s<br>` +
        `Duration: ${e.duration_ms} ms · Direction: ${e.direction_deg}°`
      ),
      hovertemplate: '%{text}<extra></extra>',
      marker: { color: palette[g] || '#783D49', size: 8.5, line: { color: '#30282A', width: 0.5 } },
    }));
    Plotly.react(el, traces, Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Swipe & Drag Kinematics (Distance in px vs Speed in px/s)', font: { size: 12.5 }, x: 0.02 },
      margin: { l: 64, r: 20, t: 42, b: 64 },
      height: 320,
      xaxis: { title: 'Euclidean Displacement Distance (px)', gridcolor: '#EAE4DB', automargin: true },
      yaxis: { title: 'Average Displacement Speed (px/s)', gridcolor: '#EAE4DB', automargin: true },
      legend: { orientation: 'h', y: -0.28 },
    }), CONFIG);
  }

  function renderAppInteractions(el, touches) {
    if (!el || typeof Plotly === 'undefined') return;
    if (!touches.length) { el.innerHTML = '<p class="muted" style="padding:16px;">No application touch events match the active filters.</p>'; return; }
    const counts = {};
    touches.forEach(e => { counts[e.app] = (counts[e.app] || 0) + 1; });
    const keys = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
    Plotly.react(el, [{
      type: 'bar', x: keys, y: keys.map(k => counts[k]),
      marker: { color: '#756B65' },
      hovertemplate: '%{x}: %{y} touch events<extra></extra>',
    }], Object.assign({}, LAYOUT_BASE, {
      title: { text: 'Touch Interactions by Application (count)', font: { size: 12.5 }, x: 0.02 },
      height: 320,
      xaxis: { title: 'Simulated Application', automargin: true },
      yaxis: { title: 'Touch Events (count)', gridcolor: '#EAE4DB', automargin: true },
    }), CONFIG);
  }

  window.VestigeCharts = {
    renderTimeline, renderTouchHeatmap, renderGestureFreq,
    renderDurationHist, renderSwipeMetrics, renderAppInteractions,
  };
})();
