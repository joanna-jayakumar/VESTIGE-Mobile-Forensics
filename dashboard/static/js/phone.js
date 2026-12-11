/* VESTIGE Reconstructed Mobile Screen Renderer (240x320).
 * Draws a visual reconstruction from logged screen/app/touch fields.
 * Clearly labelled as a reconstruction, NOT a device screenshot.
 */
(function () {
  const TONES = {
    burgundy: '#783D49',
    info: '#526E86',
    verified: '#426C51',
    warning: '#A47936',
    taupe: '#756B65',
  };

  function drawRect(ctx, r, fill, stroke) {
    if (fill) { ctx.fillStyle = fill; ctx.fillRect(r[0], r[1], r[2], r[3]); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1; ctx.strokeRect(r[0] + 0.5, r[1] + 0.5, r[2] - 1, r[3] - 1); }
  }

  function drawHeader(ctx, title, hasBack, actionLabel) {
    drawRect(ctx, [0, 16, 240, 28], '#EAE4DB', '#DDD5CA');
    ctx.fillStyle = '#30282A';
    ctx.font = 'bold 12px sans-serif';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    if (hasBack) {
      ctx.fillStyle = '#783D49';
      ctx.font = 'bold 11px sans-serif';
      ctx.fillText('< Back', 6, 30);
    }
    ctx.fillStyle = '#30282A';
    ctx.font = 'bold 12px sans-serif';
    ctx.fillText(title, hasBack ? 52 : 10, 30);
    if (actionLabel) {
      ctx.fillStyle = '#783D49';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'right';
      ctx.fillText(actionLabel, 232, 30);
      ctx.textAlign = 'left';
    }
  }

  function drawStatusBar(ctx, ev) {
    drawRect(ctx, [0, 0, 240, 16], '#261D1F');
    ctx.fillStyle = '#F4F0E9';
    ctx.font = '9px monospace';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    let timeStr = 'UNSYNC';
    if (ev && ev.utc_ms != null) {
      const d = new Date(ev.utc_ms);
      timeStr = String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0') + 'Z';
    }
    ctx.fillText(timeStr, 6, 8);
    ctx.textAlign = 'right';
    ctx.fillText(ev ? ('REC #' + ev.seq) : 'IDLE', 234, 8);
    ctx.textAlign = 'left';
  }

  function drawNavBar(ctx) {
    drawRect(ctx, [0, 300, 240, 20], '#EAE4DB', '#DDD5CA');
    drawRect(ctx, [86, 308, 68, 4], '#756B65');
  }

  function drawList(ctx, items, labelFn, subFn, highlightId) {
    items.slice(0, 6).forEach((item, idx) => {
      const y = 44 + idx * 40;
      const hi = highlightId && item.id === highlightId;
      drawRect(ctx, [0, y, 240, 40], hi ? '#E6D3D6' : (idx % 2 ? '#FAF7F2' : '#FFFCF7'), '#DDD5CA');
      ctx.fillStyle = '#30282A';
      ctx.font = 'bold 11px sans-serif';
      ctx.fillText(labelFn(item).slice(0, 28), 10, y + 14);
      if (subFn) {
        ctx.fillStyle = '#756B65';
        ctx.font = '10px monospace';
        ctx.fillText(subFn(item).slice(0, 32), 10, y + 29);
      }
    });
  }

  function drawSheet(ctx, title) {
    ctx.fillStyle = 'rgba(38,29,31,0.35)';
    ctx.fillRect(0, 44, 240, 256);
    drawRect(ctx, [8, 206, 224, 92], '#FFFCF7', '#756B65');
    ctx.fillStyle = '#30282A';
    ctx.font = 'bold 10px sans-serif';
    ctx.fillText(title, 16, 220);
    drawRect(ctx, [16, 230, 208, 32], '#B34242');
    ctx.fillStyle = '#FFFCF7';
    ctx.font = 'bold 11px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('Delete', 120, 246);
    drawRect(ctx, [16, 266, 208, 28], '#EAE4DB', '#C5BBB0');
    ctx.fillStyle = '#30282A';
    ctx.fillText('Cancel', 120, 280);
    ctx.textAlign = 'left';
  }

  function renderPhone(canvas, def, ev, deletedSet) {
    if (!canvas || !def) return;
    const ctx = canvas.getContext('2d');
    const W = def.screen.w, H = def.screen.h;
    canvas.width = W;
    canvas.height = H;
    drawRect(ctx, [0, 0, W, H], '#FFFCF7');
    drawStatusBar(ctx, ev);

    const screen = (ev && ev.screen) || 'lock';
    const oid = ev && ev.object_id;
    const del = deletedSet || new Set();

    if (screen === 'lock') {
      drawRect(ctx, [0, 16, W, H - 16], '#F4F0E9');
      ctx.fillStyle = '#783D49';
      ctx.font = 'bold 15px Georgia, serif';
      ctx.textAlign = 'center';
      ctx.fillText('VESTIGE SIM', 120, 88);
      ctx.fillStyle = '#30282A';
      ctx.font = 'bold 26px monospace';
      let t = '--:--';
      if (ev && ev.utc_ms != null) {
        const d = new Date(ev.utc_ms);
        t = String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
      }
      ctx.fillText(t, 120, 134);
      ctx.fillStyle = '#756B65';
      ctx.font = '10px sans-serif';
      ctx.fillText('Swipe up to unlock', 120, 274);
      ctx.textAlign = 'left';
    } else if (screen === 'home') {
      drawRect(ctx, [0, 16, W, H - 36], '#F4F0E9');
      ctx.fillStyle = '#756B65';
      ctx.font = '10px monospace';
      ctx.textAlign = 'center';
      ctx.fillText('SIMULATED HANDSET · 240x320', 120, 56);
      def.home_apps.forEach((appKey, i) => {
        const cell = def.home_cells[i];
        const meta = def.apps[appKey];
        const cx = cell[0] + cell[2] / 2;
        const cy = cell[1] + 24;
        drawRect(ctx, [cx - 19, cy - 19, 38, 38], TONES[meta.tone] || '#783D49');
        ctx.fillStyle = '#FFFCF7';
        ctx.font = 'bold 15px monospace';
        ctx.textAlign = 'center';
        ctx.fillText(meta.glyph, cx, cy + 1);
        ctx.fillStyle = '#30282A';
        ctx.font = '10px sans-serif';
        ctx.fillText(meta.label, cx, cy + 31);
      });
      ctx.textAlign = 'left';
      drawNavBar(ctx);
    } else if (screen === 'messages.list') {
      drawHeader(ctx, 'Messages', false);
      drawList(ctx, def.content.threads, t => t.name, t => t.id + ' · ' + t.messages.length + ' msgs', oid);
      drawNavBar(ctx);
    } else if (screen === 'messages.thread' || screen === 'messages.sheet') {
      const th = def.content.threads.find(t => t.id === oid) ||
        def.content.threads.find(t => t.messages.some(m => m.id === oid)) || def.content.threads[0];
      drawHeader(ctx, th ? th.name : 'Thread', true);
      if (th) {
        const vis = th.messages.filter(m => !del.has(m.id));
        vis.forEach((m, k) => {
          const x = m.out ? 88 : 8;
          const y = 52 + k * 48;
          const hi = oid === m.id;
          drawRect(ctx, [x, y, 144, 42], hi ? '#E6D3D6' : (m.out ? '#EAE4DB' : '#FFFCF7'), hi ? '#783D49' : '#DDD5CA');
          ctx.fillStyle = '#30282A';
          ctx.font = '10px sans-serif';
          ctx.fillText(m.text.slice(0, 22), x + 6, y + 14);
          ctx.fillStyle = '#756B65';
          ctx.font = '9px monospace';
          ctx.fillText(m.id, x + 6, y + 31);
        });
      }
      if (screen === 'messages.sheet') drawSheet(ctx, 'Message options (' + (oid || '') + ')');
      drawNavBar(ctx);
    } else if (screen === 'gallery.grid') {
      drawHeader(ctx, 'Gallery', false);
      const vis = def.content.images.filter(im => !del.has(im.id));
      vis.slice(0, 9).forEach((im, i) => {
        const c = i % 3, r = Math.floor(i / 3);
        const x = 6 + c * 77, y = 50 + r * 77;
        drawRect(ctx, [x, y, 74, 74], TONES[im.tone] || '#756B65', '#DDD5CA');
        ctx.fillStyle = '#FFFCF7';
        ctx.font = 'bold 9.5px monospace';
        ctx.fillText(im.id, x + 5, y + 14);
        ctx.font = '9px sans-serif';
        ctx.fillText(im.title.slice(0, 11), x + 5, y + 62);
      });
      drawNavBar(ctx);
    } else if (screen === 'gallery.view' || screen === 'gallery.sheet') {
      const im = def.content.images.find(x => x.id === oid) || def.content.images[0];
      drawHeader(ctx, im ? im.title : 'Image', true);
      drawRect(ctx, [14, 56, 212, 216], TONES[im ? im.tone : 'taupe'], '#30282A');
      ctx.fillStyle = '#FFFCF7';
      ctx.textAlign = 'center';
      ctx.font = 'bold 13px monospace';
      ctx.fillText(im ? im.id : 'IMG', 120, 150);
      ctx.font = '11px sans-serif';
      ctx.fillText(im ? im.title : '', 120, 172);
      ctx.textAlign = 'left';
      if (screen === 'gallery.sheet') drawSheet(ctx, 'Image options (' + (oid || '') + ')');
      drawNavBar(ctx);
    } else if (screen.startsWith('contacts')) {
      drawHeader(ctx, 'Contacts', screen !== 'contacts.list');
      if (screen === 'contacts.list') {
        drawList(ctx, def.content.contacts, c => c.name, c => c.number, oid);
      } else {
        const c = def.content.contacts.find(x => x.id === oid) || def.content.contacts[0];
        drawRect(ctx, [16, 62, 208, 120], '#F4F0E9', '#DDD5CA');
        ctx.fillStyle = '#30282A';
        ctx.font = 'bold 13px sans-serif';
        ctx.fillText(c.name, 26, 90);
        ctx.font = '11px monospace';
        ctx.fillStyle = '#756B65';
        ctx.fillText(c.number, 26, 114);
        ctx.fillText(c.id, 26, 136);
      }
      drawNavBar(ctx);
    } else if (screen.startsWith('calls')) {
      drawHeader(ctx, 'Call History', screen !== 'calls.list');
      if (screen === 'calls.list') {
        drawList(ctx, def.content.calls, c => c.contact, c => c.dir.toUpperCase() + ' · ' + c.dur_s + 's · ' + c.when, oid);
      } else {
        const c = def.content.calls.find(x => x.id === oid) || def.content.calls[0];
        drawRect(ctx, [16, 62, 208, 120], '#F4F0E9', '#DDD5CA');
        ctx.fillStyle = '#30282A';
        ctx.font = 'bold 13px sans-serif';
        ctx.fillText(c.contact, 26, 88);
        ctx.font = '11px monospace';
        ctx.fillStyle = '#756B65';
        ctx.fillText(c.id + ' · ' + c.dir + ' · ' + c.dur_s + 's', 26, 114);
        ctx.fillText(c.when, 26, 136);
      }
      drawNavBar(ctx);
    } else if (screen.startsWith('files')) {
      drawHeader(ctx, 'Files', screen === 'files.view');
      const vis = def.content.files.filter(f => !del.has(f.id));
      if (screen === 'files.view') {
        const f = def.content.files.find(x => x.id === oid) || def.content.files[0];
        drawRect(ctx, [16, 60, 208, 170], '#F4F0E9', '#DDD5CA');
        ctx.fillStyle = '#30282A';
        ctx.font = 'bold 12px monospace';
        ctx.fillText(f.name, 26, 86);
        ctx.fillStyle = '#756B65';
        ctx.font = '10px monospace';
        ctx.fillText(f.id + ' · ' + f.size, 26, 108);
        ctx.fillText('(simulated file preview)', 26, 136);
      } else {
        drawList(ctx, vis, f => f.name, f => f.id + ' · ' + f.size, oid);
      }
      if (screen === 'files.sheet') drawSheet(ctx, 'File options (' + (oid || '') + ')');
      drawNavBar(ctx);
    } else if (screen.startsWith('notes')) {
      drawHeader(ctx, 'Notes', screen === 'notes.edit', screen === 'notes.list' ? '+ New' : '');
      if (screen === 'notes.list') {
        drawList(ctx, def.content.notes, n => n.title, n => n.id, oid);
      } else {
        drawRect(ctx, [8, 52, 224, 136], '#FFFCF7', '#DDD5CA');
        ctx.fillStyle = '#756B65';
        ctx.font = '10px monospace';
        ctx.fillText('Editing ' + (oid || 'note') + ' (text not stored)', 14, 72);
        def.key_rows.forEach((row, r) => {
          for (let c = 0; c < row.length; c++) {
            const x = def.key_row_x0[r] + c * def.key_geom.w;
            const y = def.key_geom.y0 + r * 34;
            drawRect(ctx, [x + 1, y + 1, def.key_geom.w - 2, def.key_geom.h - 2], '#EAE4DB', '#C5BBB0');
            ctx.fillStyle = '#30282A';
            ctx.font = '10px monospace';
            ctx.textAlign = 'center';
            ctx.fillText(row[c], x + def.key_geom.w / 2, y + 16);
          }
        });
        ctx.textAlign = 'left';
      }
      drawNavBar(ctx);
    } else if (screen.startsWith('settings')) {
      drawHeader(ctx, 'Settings', false);
      def.settings.forEach((s, i) => {
        const y = 44 + i * 40;
        drawRect(ctx, [0, y, 240, 40], '#FFFCF7', '#DDD5CA');
        ctx.fillStyle = '#30282A';
        ctx.font = '11px sans-serif';
        ctx.fillText(s.label, 10, y + 20);
        drawRect(ctx, [180, y + 10, 44, 20], '#EAE4DB', '#783D49');
      });
      ctx.fillStyle = '#30282A';
      ctx.font = '11px sans-serif';
      ctx.fillText('Brightness', 10, 178);
      drawRect(ctx, [24, 194, 192, 4], '#DDD5CA');
      drawRect(ctx, [24, 194, 110, 4], '#783D49');
      drawNavBar(ctx);
    } else if (screen.startsWith('calculator')) {
      drawHeader(ctx, 'Calculator', false);
      drawRect(ctx, [8, 52, 224, 52], '#F4F0E9', '#DDD5CA');
      def.calc_keys.forEach((row, r) => {
        row.forEach((k, c) => {
          const x = c * 60, y = 112 + r * 46;
          drawRect(ctx, [x + 2, y + 2, 56, 42], c === 3 ? '#EAE4DB' : '#FFFCF7', '#C5BBB0');
          ctx.fillStyle = '#30282A';
          ctx.font = 'bold 12px monospace';
          ctx.textAlign = 'center';
          ctx.fillText(k, x + 30, y + 23);
        });
      });
      ctx.textAlign = 'left';
      drawNavBar(ctx);
    } else if (screen.startsWith('browser')) {
      drawHeader(ctx, 'Browser (Local)', screen === 'browser.page' || screen === 'browser.history', screen === 'browser.main' ? 'Hist' : '');
      drawRect(ctx, [8, 48, 224, 24], '#FFFCF7', '#C5BBB0');
      ctx.fillStyle = '#756B65';
      ctx.font = '9.5px monospace';
      ctx.fillText('local://' + (oid || 'home'), 14, 60);
      drawRect(ctx, [8, 78, 224, 180], '#F4F0E9', '#DDD5CA');
      ctx.fillStyle = '#30282A';
      ctx.font = 'bold 11px sans-serif';
      ctx.fillText(screen === 'browser.history' ? 'Local Browsing History' : 'Predefined Local Page', 16, 98);
      ctx.font = '10px monospace';
      ctx.fillStyle = '#756B65';
      ctx.fillText('Object: ' + (oid || 'PAGE-01'), 16, 120);
      ctx.fillText('(offline simulated content)', 16, 140);
      if (screen === 'browser.sheet') drawSheet(ctx, 'Clear browsing history?');
      drawNavBar(ctx);
    } else if (screen.startsWith('evidence')) {
      drawHeader(ctx, 'Evidence Status', false);
      drawRect(ctx, [14, 58, 212, 160], '#F4F0E9', '#DDD5CA');
      ctx.fillStyle = '#30282A';
      ctx.font = '10px monospace';
      ctx.fillText('SESSION: ' + (ev ? ev.session_id : '-'), 24, 82);
      ctx.fillText('SEQ:     ' + (ev ? ev.seq : '-'), 24, 102);
      ctx.fillText('CLOCK:   ' + (ev ? ev.clock_sync : '-'), 24, 122);
      ctx.fillText('BOOT:    ' + (ev ? ev.boot_id : '-'), 24, 142);
      drawRect(ctx, [24, 240, 192, 34], '#783D49');
      ctx.fillStyle = '#FFFCF7';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('End Logging Session', 120, 257);
      ctx.textAlign = 'left';
      drawNavBar(ctx);
    } else {
      drawHeader(ctx, screen, false);
      drawNavBar(ctx);
    }

    // Touch overlay (only if coordinates exist in the event)
    if (ev && ev.touch_x0 != null && ev.touch_y0 != null) {
      const x0 = ev.touch_x0, y0 = ev.touch_y0;
      const x1 = ev.touch_x1 != null ? ev.touch_x1 : x0;
      const y1 = ev.touch_y1 != null ? ev.touch_y1 : y0;
      const moved = Math.hypot(x1 - x0, y1 - y0) > 5;
      if (moved) {
        // Dashed line explicitly indicating start-to-end linear approximation
        ctx.save();
        ctx.strokeStyle = '#783D49';
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        ctx.stroke();
        ctx.restore();
        // End point ring
        ctx.beginPath();
        ctx.arc(x1, y1, 6, 0, Math.PI * 2);
        ctx.strokeStyle = '#783D49';
        ctx.lineWidth = 2;
        ctx.stroke();
      }
      // Start point filled marker
      ctx.beginPath();
      ctx.arc(x0, y0, 7, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(120, 61, 73, 0.35)';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x0, y0, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = '#783D49';
      ctx.fill();
    }
  }

  window.VestigePhone = { render: renderPhone };
})();
