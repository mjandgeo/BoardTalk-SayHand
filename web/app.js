/* BoardTalk front-end — no external libraries. */
(function () {
  'use strict';

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const DATA = window.__BOARD_DATA__;
  const LESSONS = window.__LESSONS_DATA__;
  const QA = window.__QA_DATA__;

  const $ = (id) => document.getElementById(id);
  const svg = $('board-svg');

  const state = {
    boardId: 'M1',
    mode: 'lesson',
    compareMode: false,
    step: 0,
    selectedRef: null,
    selectedNet: null,
    view: { x: 0, y: 0, w: 100, h: 100 },
    layers: { fcu: true, bcu: true, labels: true },
    focusRefs: new Set(),
    highlightNets: new Set(),
    quizPlayed: {},
    autoTimer: null,
    autoOn: false,
    pointer: null,
    compEls: new Map(),
    compBoxes: new Map(),
    netEls: [],
    compIndex: null,
    qaIndex: null,
    compareStep: null,
    voice: null,
    voiceOn: false,
    drag: null,
    anim: null
  };

  function svgEl(tag, attrs) {
    const e = document.createElementNS(SVG_NS, tag);
    if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function clearNode(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function board(id) { return DATA.boards[id || state.boardId]; }

  // ---------- indexing ----------
  function buildIndices() {
    const compIndex = {};
    const qaIndex = [];
    for (const bid of Object.keys(DATA.boards)) {
      const b = DATA.boards[bid];
      const byRef = {};
      for (const c of b.components) byRef[c.ref] = c;
      const nets = {};
      for (const n of b.nets) { nets[n.name] = n; nets[n.short] = n; }
      compIndex[bid] = { byRef, nets };
    }
    state.compIndex = compIndex;
    const norm = (s) => String(s || '').toLowerCase().replace(/[\s\u3000，。、；：？！,.;:?!\"'“”‘’（）()【】\[\]{}<>《》/\\|_\-]+/g, '');
    const bigrams = (s) => {
      const t = norm(s);
      if (t.length < 2) return t ? [t] : [];
      const out = new Set();
      for (let i = 0; i < t.length - 1; i++) out.add(t.substr(i, 2));
      return Array.from(out);
    };
    for (const e of QA.entries) {
      qaIndex.push({
        e: e,
        board: e.board,
        refs: (e.refs || []).map(x => String(x).toLowerCase()),
        kws: (e.keywords || []).map(k => [norm(k), norm(k).length]).filter(x => x[0]),
        qn: norm(e.question),
        qbag: new Set(bigrams(e.question)),
        curated: e.source === 'curated'
      });
    }
    state.qaIndex = { norm, bigrams, items: qaIndex };
  }

  // ---------- viewBox / camera ----------
  function fitRectOfBoard(b) {
    const bb = b.bounds;
    const pad = Math.max(bb[2] - bb[0], bb[3] - bb[1]) * 0.035;
    return { x: bb[0] - pad, y: bb[1] - pad, w: (bb[2] - bb[0]) + 2 * pad, h: (bb[3] - bb[1]) + 2 * pad };
  }
  function setView(v) {
    state.view = { x: v.x, y: v.y, w: v.w, h: v.h };
    svg.setAttribute('viewBox', `${v.x} ${v.y} ${v.w} ${v.h}`);
    const b = board();
    if (b) svg.classList.toggle('zoom-detail', v.w < (b.bounds[2] - b.bounds[0]) * 0.48);
    updatePointerGeometry();
  }
  function fitBoard() {
    cancelAnim();
    const b = board();
    setView(fitRectOfBoard(b));
  }
  function cancelAnim() { if (state.anim) { cancelAnimationFrame(state.anim); state.anim = null; } }
  function flyTo(rect, duration) {
    if (!rect || !isFinite(rect.x) || !isFinite(rect.y) || !isFinite(rect.w) || !isFinite(rect.h) || rect.w <= 0 || rect.h <= 0) return;
    const b = board();
    const bb = b.bounds;
    const bw = bb[2] - bb[0], bh = bb[3] - bb[1];
    const w = Math.max(rect.w, bw * 0.08);
    const h = Math.max(rect.h, bh * 0.08);
    const target = { x: rect.x, y: rect.y, w: w, h: h };
    cancelAnim();
    const start = { x: state.view.x, y: state.view.y, w: state.view.w, h: state.view.h };
    const dur = duration == null ? 650 : duration;
    if (dur <= 0 || typeof requestAnimationFrame !== 'function') { setView(target); return; }
    const t0 = performance.now();
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    function frame(now) {
      const t = Math.min(1, (now - t0) / dur);
      const k = ease(t);
      setView({
        x: start.x + (target.x - start.x) * k,
        y: start.y + (target.y - start.y) * k,
        w: start.w + (target.w - start.w) * k,
        h: start.h + (target.h - start.h) * k
      });
      if (t < 1) state.anim = requestAnimationFrame(frame); else state.anim = null;
    }
    state.anim = requestAnimationFrame(frame);
  }
  function worldToClient(x, y) {
    const r = svg.getBoundingClientRect();
    const v = state.view;
    const scale = Math.min(r.width / v.w, r.height / v.h);
    const ox = (r.width - v.w * scale) / 2;
    const oy = (r.height - v.h * scale) / 2;
    return { x: r.left + ox + (x - v.x) * scale, y: r.top + oy + (y - v.y) * scale, scale };
  }
  function clientToWorld(cx, cy) {
    const r = svg.getBoundingClientRect();
    const v = state.view;
    const scale = Math.min(r.width / v.w, r.height / v.h);
    const ox = (r.width - v.w * scale) / 2;
    const oy = (r.height - v.h * scale) / 2;
    return { x: v.x + (cx - r.left - ox) / scale, y: v.y + (cy - r.top - oy) / scale };
  }
  function zoomAt(cx, cy, factor) {
    cancelAnim();
    const wpt = clientToWorld(cx, cy);
    const b = board();
    const bb = b.bounds;
    const bw = bb[2] - bb[0], bh = bb[3] - bb[1];
    let w = Math.min(Math.max(state.view.w * factor, bw * 0.06), bw * 1.5);
    let h = state.view.h * (w / state.view.w);
    const k = w / state.view.w;
    const nx = wpt.x - (wpt.x - state.view.x) * k;
    const ny = wpt.y - (wpt.y - state.view.y) * k;
    setView({ x: nx, y: ny, w: w, h: h });
  }
  function zoomCenter(factor) {
    const r = svg.getBoundingClientRect();
    zoomAt(r.left + r.width / 2, r.top + r.height / 2, factor);
  }
  function bboxOfRefs(b, refs, pad) {
    const by = state.compIndex[b.id].byRef;
    let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity, n = 0;
    for (const r of refs) {
      const c = by[r];
      if (!c) continue;
      x1 = Math.min(x1, c.x); y1 = Math.min(y1, c.y);
      x2 = Math.max(x2, c.x); y2 = Math.max(y2, c.y); n++;
    }
    if (!n) return null;
    const p = pad == null ? 10 : pad;
    const bb = b.bounds;
    const rx = Math.max(bb[0], x1 - p), ry = Math.max(bb[1], y1 - p);
    const rw = Math.max(22, Math.min(bb[2], x2 + p) - rx), rh = Math.max(16, Math.min(bb[3], y2 + p) - ry);
    return { x: rx, y: ry, w: rw, h: rh };
  }
  function flyToRefs(refs, pad) {
    const b = board();
    const rect = bboxOfRefs(b, refs, pad);
    if (rect) flyTo(rect);
  }

  // ---------- pointer ring ----------
  function showPointer(x, y, label) {
    state.pointer = { x: x, y: y, label: label || '' };
    updatePointerGeometry();
  }
  function hidePointer() {
    state.pointer = null;
    updatePointerGeometry();
  }
  function updatePointerGeometry() {
    const g = $('pointer-layer');
    const lab = $('pointer-label');
    if (!g) return;
    const p = state.pointer;
    if (!p) { g.style.display = 'none'; if (lab) lab.style.display = 'none'; return; }
    g.style.display = '';
    const r = Math.max(2.2, Math.min(22, state.view.w * 0.045));
    const ring = g.querySelector('circle.ring1');
    const ring2 = g.querySelector('circle.ring2');
    const dot = g.querySelector('circle.dot');
    g.setAttribute('transform', `translate(${p.x} ${p.y})`);
    if (ring) ring.setAttribute('r', r);
    if (ring2) ring2.setAttribute('r', r);
    if (dot) dot.setAttribute('r', Math.max(0.6, r * 0.16));
    if (lab) {
      const pos = worldToClient(p.x, p.y);
      const vr = $('board-viewport').getBoundingClientRect();
      lab.style.display = 'block';
      lab.textContent = p.label || '';
      if (!p.label) lab.style.display = 'none';
      lab.style.left = Math.max(6, Math.min(vr.width - 140, pos.x - vr.left + r * pos.scale + 8)) + 'px';
      lab.style.top = Math.max(6, pos.y - vr.top - 12) + 'px';
    }
  }

  // ---------- render board SVG ----------
  function padBox(c) {
    let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
    for (const p of c.pads || []) {
      const w = p.w || 1, h = p.h || 1;
      x1 = Math.min(x1, p.x - w / 2); x2 = Math.max(x2, p.x + w / 2);
      y1 = Math.min(y1, p.y - h / 2); y2 = Math.max(y2, p.y + h / 2);
    }
    if (!isFinite(x1)) { x1 = c.x - 2; x2 = c.x + 2; y1 = c.y - 2; y2 = c.y + 2; }
    const pad = 0.6;
    return [x1 - pad, y1 - pad, x2 + pad, y2 + pad];
  }

  function renderBoard() {
    const b = board();
    clearNode(svg);
    state.compEls.clear();
    state.compBoxes.clear();
    state.netEls = [];
    state.pointer = null;

    const defs = svgEl('defs');
    defs.innerHTML = '<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="0.9" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>';
    svg.appendChild(defs);

    const bb = b.bounds;
    const bg = svgEl('rect', { x: bb[0] - 40, y: bb[1] - 40, width: (bb[2] - bb[0]) + 80, height: (bb[3] - bb[1]) + 80, class: 'board-svg-bg' });
    svg.appendChild(bg);

    // outline
    if (b.outline && b.outline.length > 2) {
      const d = 'M ' + b.outline.map(p => p[0] + ' ' + p[1]).join(' L ') + ' Z';
      svg.appendChild(svgEl('path', { d: d, class: 'board-outline' }));
    } else if (b.outline_segments) {
      for (const l of b.outline_segments) svg.appendChild(svgEl('line', { x1: l[0], y1: l[1], x2: l[2], y2: l[3], class: 'edge-line' }));
    }

    // tracks
    const gTracksF = svgEl('g', { id: 'tracks-f' });
    const gTracksB = svgEl('g', { id: 'tracks-b' });
    for (const t of b.tracks) {
      const isF = t.layer === 'F.Cu';
      const line = svgEl('line', {
        x1: t.x1, y1: t.y1, x2: t.x2, y2: t.y2,
        'stroke-width': Math.max(0.1, t.w || 0.25),
        class: 'track ' + (isF ? 'fcu' : 'bcu'),
        'data-net': t.net || ''
      });
      (isF ? gTracksF : gTracksB).appendChild(line);
      if (t.net) state.netEls.push({ el: line, net: t.net });
    }
    svg.appendChild(gTracksF);
    svg.appendChild(gTracksB);

    // vias
    const gVias = svgEl('g', { id: 'vias' });
    for (const v of b.vias) {
      const c = svgEl('circle', { cx: v.x, cy: v.y, r: Math.max(0.25, (v.size || 0.6) / 2), class: 'via', 'data-net': v.net || '' });
      gVias.appendChild(c);
      if (v.net) state.netEls.push({ el: c, net: v.net });
    }
    svg.appendChild(gVias);

    // region highlight layer
    svg.appendChild(svgEl('g', { id: 'region-layer' }));

    // components
    const gComps = svgEl('g', { id: 'components' });
    for (const c of b.components) {
      const box = padBox(c);
      const g = svgEl('g', { class: 'comp', 'data-ref': c.ref });
      const cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2;
      const hit = svgEl('rect', { x: box[0] - 0.6, y: box[1] - 0.6, width: (box[2] - box[0]) + 1.2, height: (box[3] - box[1]) + 1.2, class: 'comp-hit', rx: 0.4 });
      hit.addEventListener('pointerenter', (ev) => showTooltip(ev, c));
      hit.addEventListener('pointermove', (ev) => moveTooltip(ev));
      hit.addEventListener('pointerleave', hideTooltip);
      hit.addEventListener('click', (ev) => {
        ev.stopPropagation();
        if (state.drag && state.drag.moved) return;
        selectComponent(c.ref, { fly: false });
      });
      g.appendChild(hit);
      g.appendChild(svgEl('rect', { x: box[0], y: box[1], width: box[2] - box[0], height: box[3] - box[1], class: 'comp-box', rx: 0.4 }));
      // pads
      for (const p of c.pads || []) {
        const shape = p.shape || 'rect';
        let pe;
        if (shape === 'circle' || shape === 'round') {
          pe = svgEl('circle', { cx: p.x, cy: p.y, r: Math.max(p.w, p.h) / 2, class: 'pad ' + (p.layer === 'B.Cu' ? 'bcu' : 'fcu'), 'data-net': p.net || '' });
        } else {
          pe = svgEl('rect', { x: p.x - (p.w || 1) / 2, y: p.y - (p.h || 1) / 2, width: p.w || 1, height: p.h || 1, rx: Math.min((p.w || 1), (p.h || 1)) * 0.18, class: 'pad ' + (p.layer === 'B.Cu' ? 'bcu' : 'fcu'), 'data-net': p.net || '' });
        }
        g.appendChild(pe);
        if (p.net) state.netEls.push({ el: pe, net: p.net });
      }
      // label
      const smallCat = ['passive', 'test', 'mechanical'].includes(c.category) || /^(R|C|TP|H)/.test(c.ref);
      const label = svgEl('text', {
        x: box[0] + 0.2, y: box[1] - 0.35,
        'font-size': smallCat ? 0.95 : 1.55,
        'font-weight': smallCat ? 400 : 700,
        class: 'comp-label' + (smallCat ? ' small' : '')
      });
      label.textContent = c.ref;
      g.appendChild(label);
      gComps.appendChild(g);
      state.compEls.set(c.ref, g);
      state.compBoxes.set(c.ref, box);
    }
    svg.appendChild(gComps);

    // pointer layer
    const gp = svgEl('g', { id: 'pointer-layer', style: 'display:none' });
    gp.appendChild(svgEl('circle', { r: 6, class: 'ring2' }));
    gp.appendChild(svgEl('circle', { r: 6, class: 'ring1' }));
    gp.appendChild(svgEl('circle', { r: 1, class: 'dot' }));
    gp.appendChild(svgEl('text', { x: 0, y: 0, fill: 'none' }));
    svg.appendChild(gp);

    // initial view
    const initial = fitRectOfBoard(b);
    state.view = initial;
    svg.setAttribute('viewBox', `${initial.x} ${initial.y} ${initial.w} ${initial.h}`);
    applyLayerVisibility();
    applyHighlightClasses();
    updatePointerGeometry();
  }

  function applyLayerVisibility() {
    svg.classList.toggle('hide-fcu', !state.layers.fcu);
    svg.classList.toggle('hide-bcu', !state.layers.bcu);
    svg.classList.toggle('labels-off', !state.layers.labels);
    const tf = $('tracks-f'), tb = $('tracks-b');
    if (tf) tf.style.display = state.layers.fcu ? '' : 'none';
    if (tb) tb.style.display = state.layers.bcu ? '' : 'none';
    for (const g of state.compEls.values()) {
      for (const el of g.querySelectorAll('.pad.bcu')) el.style.display = state.layers.bcu ? '' : 'none';
    }
  }
  // CSS classes for hidden layers
  (function addDynamicCss() {
    const style = document.createElement('style');
    style.textContent = '.labels-off .comp-label{display:none}.net-dim{opacity:.12}';
    document.head.appendChild(style);
  })();

  function applyHighlightClasses() {
    for (const [ref, g] of state.compEls) {
      g.classList.toggle('selected', state.selectedRef === ref);
      g.classList.toggle('focus', state.focusRefs.has(ref));
    }
    const nets = state.highlightNets;
    for (const item of state.netEls) {
      item.el.classList.toggle('net-dim', nets.size > 0 && !nets.has(item.net));
    }
    // region box
    const rl = $('region-layer');
    if (rl) {
      clearNode(rl);
      const reg = state.focusRegion;
      if (reg) {
        rl.appendChild(svgEl('rect', { x: reg[0], y: reg[1], width: reg[2], height: reg[3], rx: 1.5, class: 'region-box' }));
      }
    }
  }
  function setHighlightNets(nets) {
    state.highlightNets = new Set((nets || []).filter(x => x && x !== 'unconnected'));
    applyHighlightClasses();
  }
  function clearHighlights() {
    state.focusRefs = new Set();
    state.focusRegion = null;
    state.highlightNets = new Set();
    applyHighlightClasses();
  }

  // ---------- tooltip ----------
  function showTooltip(ev, c) {
    const tip = $('tooltip');
    tip.style.display = 'block';
    tip.innerHTML = `<strong>${c.ref}</strong> · ${esc(c.value || '')}<br><span style="color:#8aa8c4">${esc(c.role || '')}</span><br>${esc((c.summary || '').slice(0, 110))}${(c.summary || '').length > 110 ? '…' : ''}`;
    moveTooltip(ev);
  }
  function moveTooltip(ev) {
    const tip = $('tooltip');
    const vr = $('board-viewport').getBoundingClientRect();
    let x = ev.clientX - vr.left + 14, y = ev.clientY - vr.top + 14;
    if (x + 290 > vr.width) x = Math.max(4, x - 310);
    if (y + 100 > vr.height) y = Math.max(4, y - 110);
    tip.style.left = x + 'px';
    tip.style.top = y + 'px';
  }
  function hideTooltip() { $('tooltip').style.display = 'none'; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }

  // ---------- component selection ----------
  function selectComponent(ref, opts) {
    opts = opts || {};
    // switch board if needed
    let targetBoard = state.boardId;
    if (!state.compIndex[targetBoard].byRef[ref]) {
      for (const bid of Object.keys(DATA.boards)) {
        if (state.compIndex[bid].byRef[ref]) { targetBoard = bid; break; }
      }
    }
    if (targetBoard !== state.boardId) {
      state.boardId = targetBoard;
      syncBoardTabs();
      renderBoard();
      const b = board();
      $('board-name').textContent = b.name;
      $('board-desc').textContent = b.subtitle;
      $('banner-text').textContent = b.status;
      if (state.mode === 'lesson' && !state.compareMode) { state.step = 0; loadLessonStep(0, { noFly: true }); }
    }
    const c = state.compIndex[state.boardId].byRef[ref];
    if (!c) return false;
    state.selectedRef = ref;
    state.selectedNet = null;
    state.focusRefs = new Set([ref]);
    state.focusRegion = null;
    setHighlightNets(c.nets);
    const box = state.compBoxes.get(ref);
    if (box) {
      const cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2;
      showPointer(cx, cy, `${c.ref} ${c.role || ''}`);
      if (opts.fly !== false) {
        const pad = Math.max(12, Math.max(box[2] - box[0], box[3] - box[1]) * 0.9);
        flyTo(bboxOfRefs(board(), [ref], pad));
      }
    }
    renderCompInfo(c);
    setStatus(`已选中 ${c.ref}（${c.value || ''}）· ${c.role || ''}`);
    stopAuto();
    return true;
  }
  function clearSelection() {
    state.selectedRef = null;
    state.selectedNet = null;
    $('comp-info').hidden = true;
    $('comp-empty').style.display = '';
    if (state.mode === 'lesson' && !state.compareMode) loadLessonStep(state.step, { noFly: true });
    else { clearHighlights(); hidePointer(); }
  }
  function renderCompInfo(c) {
    $('comp-empty').style.display = 'none';
    $('comp-info').hidden = false;
    $('comp-ref').textContent = c.ref;
    $('comp-role').textContent = c.role || '';
    $('comp-meta').textContent = `${c.value || ''} · ${c.short_footprint || c.footprint || ''} · (${c.x}, ${c.y})mm · ${c.layer || ''}`;
    $('comp-summary').textContent = c.summary || '';
    const nets = $('comp-nets');
    clearNode(nets);
    for (const n of c.nets || []) {
      if (!n || n.startsWith('unconnected')) continue;
      const full = state.compIndex[state.boardId].nets[n] ? state.compIndex[state.boardId].nets[n].name : n;
      const chip = document.createElement('span');
      chip.className = 'net-chip';
      chip.textContent = shortNet(n);
      chip.title = '点击高亮该网络';
      chip.addEventListener('click', () => selectNet(full));
      nets.appendChild(chip);
    }
    const rel = $('related-qa');
    clearNode(rel);
    const hits = state.qaIndex.items.filter(it => it.refs.includes(c.ref.toLowerCase())).slice(0, 3);
    if (hits.length) {
      const h = document.createElement('div');
      h.className = 'muted';
      h.textContent = '相关问答（本地）';
      rel.appendChild(h);
      for (const it of hits) {
        const d = document.createElement('div');
        d.className = 'rq-item';
        d.textContent = it.e.question;
        d.addEventListener('click', () => showQAEntry(it.e, 0));
        rel.appendChild(d);
      }
    }
  }
  function shortNet(n) { return String(n || '').split('/').pop(); }
  function selectNet(name) {
    const idx = state.compIndex[state.boardId];
    const net = idx.nets[name] || idx.nets[shortNet(name)];
    if (!net) return;
    state.selectedNet = net.name;
    state.selectedRef = null;
    state.focusRefs = new Set((net.pins || []).map(p => p.ref).filter(r => idx.byRef[r]));
    state.focusRegion = null;
    setHighlightNets([net.name]);
    // fly to net pads
    const pts = [];
    for (const c of board().components) {
      for (const p of c.pads || []) if (p.net === net.name) pts.push(p);
    }
    if (pts.length) {
      let x1 = Math.min(...pts.map(p => p.x)), y1 = Math.min(...pts.map(p => p.y));
      let x2 = Math.max(...pts.map(p => p.x)), y2 = Math.max(...pts.map(p => p.y));
      const pad = 12;
      flyTo({ x: x1 - pad, y: y1 - pad, w: Math.max(30, x2 - x1 + 2 * pad), h: Math.max(22, y2 - y1 + 2 * pad) });
      showPointer((x1 + x2) / 2, (y1 + y2) / 2, `网络 ${shortNet(net.name)}`);
    }
    setStatus(`高亮网络 ${net.name} · ${net.pin_count || (net.pins || []).length} 个引脚 · ${net.description || ''}`);
    stopAuto();
  }

  // ---------- board tabs / modes ----------
  function syncBoardTabs() {
    document.querySelectorAll('.board-tab').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.board === state.boardId && !state.compareMode);
    });
    $('btn-compare').classList.toggle('active', state.compareMode);
  }
  function switchBoard(id) {
    if (!DATA.boards[id]) return;
    state.compareMode = false;
    state.boardId = id;
    state.selectedRef = null;
    state.selectedNet = null;
    state.quizPlayed = {};
    syncBoardTabs();
    $('lesson-card').hidden = false;
    $('compare-card').hidden = true;
    $('comp-info').hidden = true;
    $('comp-empty').style.display = '';
    const b = board();
    $('board-name').textContent = b.name;
    $('board-desc').textContent = b.subtitle;
    $('banner-text').textContent = b.status;
    renderBoard();
    if (state.mode === 'lesson') { state.step = 0; loadLessonStep(0); }
    renderQASuggestions();
  }
  function setMode(mode) {
    state.mode = mode;
    document.querySelectorAll('.mode-tab').forEach(btn => btn.classList.toggle('active', btn.dataset.mode === mode));
    if (mode === 'qa') { $('qa-input').focus(); }
    if (mode === 'lesson' && !state.compareMode) loadLessonStep(state.step);
    if (mode === 'explore') { stopAuto(); if (!state.selectedRef) { clearHighlights(); hidePointer(); } }
  }

  // ---------- lesson ----------
  function currentSteps() { return LESSONS.boards[state.boardId].steps; }
  function loadLessonStep(index, opts) {
    opts = opts || {};
    if (state.compareMode) return;
    const steps = currentSteps();
    if (!steps || !steps.length) return;
    state.step = Math.max(0, Math.min(steps.length - 1, index));
    const s = steps[state.step];
    const lb = LESSONS.boards[state.boardId];
    $('step-progress').textContent = `${state.step + 1} / ${steps.length}`;
    $('progress-fill').style.width = `${((state.step + 1) / steps.length) * 100}%`;
    $('lesson-title').textContent = s.title;
    $('lesson-intro').textContent = state.step === 0 ? lb.intro : '';
    $('lesson-analogy').textContent = s.analogy || '';
    $('lesson-narration').textContent = s.narration || '';
    const cc = $('lesson-concepts'); clearNode(cc);
    for (const t of s.concepts || []) {
      const sp = document.createElement('span'); sp.className = 'concept-tag'; sp.textContent = t; cc.appendChild(sp);
    }
    const fr = $('lesson-focus'); clearNode(fr);
    for (const r of (s.focus && s.focus.refs) || []) {
      const b = document.createElement('button'); b.className = 'focus-ref'; b.textContent = r;
      b.title = '点击查看该器件';
      b.addEventListener('click', () => selectComponent(r, { fly: true }));
      fr.appendChild(b);
    }
    renderQuiz(s);
    // highlights / pointer / camera
    state.selectedRef = null;
    state.selectedNet = null;
    $('comp-info').hidden = true;
    $('comp-empty').style.display = '';
    state.focusRefs = new Set((s.focus && s.focus.refs) || []);
    state.focusRegion = (s.focus && s.focus.region) || null;
    setHighlightNets((s.focus && s.focus.nets) || []);
    const firstRef = (s.focus && s.focus.refs || [])[0];
    state.pointer = null;
    if (s.focus && s.focus.region && state.focusRefs.size === 0) {
      const r = s.focus.region;
      showPointer(r[0] + r[2] / 2, r[1] + r[3] / 2, s.title);
    } else if (firstRef) {
      const box = state.compBoxes.get(firstRef);
      if (box) {
        const cx = (box[0] + box[2]) / 2, cy = (box[1] + box[3]) / 2;
        showPointer(cx, cy, `${firstRef} · ${(state.compIndex[state.boardId].byRef[firstRef] || {}).role || ''}`);
      }
    }
    if (!opts.noFly) {
      let cam = s.camera;
      if (!cam && s.focus && s.focus.region) cam = { x: s.focus.region[0], y: s.focus.region[1], w: s.focus.region[2], h: s.focus.region[3] };
      if (!cam) {
        const rect = bboxOfRefs(board(), (s.focus && s.focus.refs) || [], 12);
        if (rect) cam = rect;
      }
      if (cam) flyTo(cam);
    }
    setStatus(`课程 ${state.step + 1}/${steps.length}：${s.title}`);
    renderQASuggestions();
  }

  function renderQuiz(s) {
    const q = $('lesson-quiz');
    clearNode(q);
    if (!s.quiz) { q.style.display = 'none'; return; }
    q.style.display = '';
    const quiz = s.quiz;
    const played = state.quizPlayed[s.id];
    const t = document.createElement('div');
    t.className = 'q-title';
    t.textContent = '小测：' + quiz.question;
    q.appendChild(t);
    quiz.options.forEach((opt, i) => {
      const btn = document.createElement('button');
      btn.className = 'quiz-option';
      btn.textContent = String.fromCharCode(65 + i) + '. ' + opt;
      if (played != null) {
        if (i === quiz.answer) btn.classList.add('correct');
        if (i === played && played !== quiz.answer) btn.classList.add('wrong');
      }
      btn.addEventListener('click', () => {
        state.quizPlayed[s.id] = i;
        renderQuiz(s);
      });
      q.appendChild(btn);
    });
    if (played != null) {
      const ex = document.createElement('div');
      ex.className = 'quiz-explain';
      ex.textContent = (played === quiz.answer ? '答对了！' : '再想想：') + (quiz.explain || '');
      q.appendChild(ex);
    }
  }

  function nextStep() {
    if (state.compareMode) return;
    const steps = currentSteps();
    if (state.step >= steps.length - 1) {
      setStatus('已经是最后一步。可切换到 M2 或打开对比模式继续学习。');
      stopAuto();
      return;
    }
    loadLessonStep(state.step + 1);
  }
  function prevStep() {
    if (state.compareMode) return;
    if (state.step <= 0) return;
    loadLessonStep(state.step - 1);
  }
  function startAuto() {
    stopAuto();
    state.autoOn = true;
    $('btn-auto').classList.add('active');
    $('btn-auto').textContent = '⏸ 暂停';
    state.autoTimer = setInterval(() => {
      const steps = currentSteps();
      if (state.step >= steps.length - 1) { stopAuto(); setStatus('自动播放结束。'); return; }
      loadLessonStep(state.step + 1);
    }, 14000);
  }
  function stopAuto() {
    if (state.autoTimer) { clearInterval(state.autoTimer); state.autoTimer = null; }
    state.autoOn = false;
    const btn = $('btn-auto');
    if (btn) { btn.classList.remove('active'); btn.textContent = '▶ 自动'; }
  }
  function toggleAuto() { if (state.autoOn) stopAuto(); else startAuto(); }

  // ---------- compare mode ----------
  function enterCompare() {
    state.compareMode = true;
    stopAuto();
    syncBoardTabs();
    $('compare-card').hidden = false;
    $('lesson-card').hidden = true;
    renderCompare();
  }
  function exitCompare(silent) {
    state.compareMode = false;
    $('compare-card').hidden = true;
    $('lesson-card').hidden = false;
    syncBoardTabs();
    if (!silent) loadLessonStep(state.step);
  }
  function renderCompare() {
    const box = $('compare-content');
    clearNode(box);
    const cmp = DATA.comparison || {};
    const intro = document.createElement('div');
    intro.className = 'muted';
    intro.textContent = '点击下面任一步骤，板上会高亮对应器件并自动切到含该器件的版本；对比表格来自真实板文件与工程评审报告。';
    box.appendChild(intro);
    const table = document.createElement('table');
    table.innerHTML = '<tr><th>项目</th><th>M1</th><th>M2</th></tr>' +
      (cmp.metrics || []).map(m => `<tr><td>${esc(m.label)}</td><td>${esc(m.M1)}</td><td>${esc(m.M2)}</td></tr>`).join('');
    box.appendChild(table);
    const h1 = document.createElement('div'); h1.className = 'card-kicker'; h1.textContent = '关键改动（为什么 RevB 要改）'; box.appendChild(h1);
    for (const f of cmp.keyFixes || []) {
      const d = document.createElement('div'); d.className = 'fix-item';
      d.innerHTML = `<b>${esc(f.issue)}</b>M1：${esc(f.M1)}<br>M2：${esc(f.M2)}`;
      box.appendChild(d);
    }
    const h2 = document.createElement('div'); h2.className = 'card-kicker'; h2.textContent = '对比讲解'; box.appendChild(h2);
    for (const s of LESSONS.compareSteps || []) {
      const d = document.createElement('div'); d.className = 'cmp-step';
      d.innerHTML = `<div class="cs-title">${esc(s.title)}</div><div style="color:#9dbbd6;margin-top:2px">${esc(s.narration)}</div>`;
      d.addEventListener('click', () => activateCompareStep(s));
      box.appendChild(d);
    }
    if (state.compareStep) {
      const cur = (LESSONS.compareSteps || []).find(x => x.id === state.compareStep);
      if (cur) activateCompareStep(cur, true);
    }
  }
  function activateCompareStep(s, keep) {
    state.compareStep = s.id;
    document.querySelectorAll('.cmp-step').forEach(el => {
      el.classList.toggle('active', el.querySelector('.cs-title') && el.querySelector('.cs-title').textContent === s.title);
    });
    // choose board containing most refs
    const m1 = state.compIndex.M1.byRef, m2 = state.compIndex.M2.byRef;
    let target = 'M1';
    const inM1 = (s.M1Refs || s.refs || []).filter(r => m1[r]).length;
    const inM2 = (s.M2Refs || s.refs || []).filter(r => m2[r]).length;
    if (inM2 > inM1) target = 'M2';
    if (state.boardId !== target) {
      state.boardId = target;
      state.selectedRef = null;
      const b = board();
      $('board-name').textContent = b.name;
      $('board-desc').textContent = b.subtitle;
      $('banner-text').textContent = b.status;
      renderBoard();
    }
    const refs = (target === 'M2' ? (s.M2Refs || s.refs) : (s.M1Refs || s.refs)).filter(r => state.compIndex[target].byRef[r]);
    state.focusRefs = new Set(refs);
    state.focusRegion = null;
    setHighlightNets([]);
    if (refs.length) {
      const first = state.compIndex[target].byRef[refs[0]];
      showPointer(first.x, first.y, `${refs[0]} · ${first.role || ''}`);
      if (!keep) flyToRefs(refs, 12);
      setStatus(`对比：${s.title} · 当前显示 ${target} 上相关器件：${refs.join('、')}`);
    }
  }

  // ---------- QA (local retrieval, same algorithm as engine/qa.py) ----------
  function searchQA(query, boardId, top) {
    const idx = state.qaIndex;
    const qn = idx.norm(query);
    const qbag = new Set(idx.bigrams(query));
    const raw = String(query || '');
    const refTokens = new Set((raw.match(/[A-Za-z]+\d+|[A-Za-z]{2,}/g) || []).map(x => x.toUpperCase()));
    const res = [];
    for (const it of idx.items) {
      if (boardId && it.board !== boardId && it.board !== 'BOTH') continue;
      let score = 0;
      for (const r of it.refs) {
        const ru = r.toUpperCase();
        if (refTokens.has(ru) || new RegExp('(?:^|[^A-Za-z0-9])' + ru.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![0-9])', 'i').test(raw)) score += 120;
      }
      for (const [kn, kl] of it.kws) {
        if (!kn) continue;
        if (qn.indexOf(kn) >= 0 || (qn.length >= 2 && kn.indexOf(qn) >= 0)) score += 14 + 3 * Math.min(kl, 8);
        else if (kn.length >= 2 && raw.toLowerCase().indexOf(kn) >= 0) score += 8;
      }
      if (qbag.size && it.qbag.size) {
        let inter = 0;
        for (const b of qbag) if (it.qbag.has(b)) inter++;
        if (inter) {
          score += 26 * inter / Math.max(1, qbag.size);
          if (qn && qn === it.qn) score += 80;
          else if (qn && (it.qn.indexOf(qn) >= 0 || qn.indexOf(it.qn) >= 0)) score += 18;
        }
      }
      if (it.curated) score += 4;
      if (boardId && it.board === boardId) score += 3;
      if (score > 0) res.push({ score, e: it.e });
    }
    res.sort((a, b) => b.score - a.score);
    return res.slice(0, top || 3);
  }
  function askQA(query, opts) {
    opts = opts || {};
    const t0 = performance.now();
    let q = String(query || '').trim();
    if (!q) return;
    let hits = searchQA(q, state.compareMode ? null : state.boardId, 3);
    if (!hits.length) hits = searchQA(q, null, 3);
    const ms = performance.now() - t0;
    $('qa-timing').textContent = hits.length ? `本地检索 ${ms.toFixed(1)} ms · 预生成答案直接命中（无需等待模型）` : `本地检索 ${ms.toFixed(1)} ms · 没有找到足够接近的预生成问答`;
    if (!hits.length) {
      $('qa-answer').innerHTML = '<div class="muted">换个说法试试，例如“U401是什么”“电源怎么进来”“为什么晶振要靠近MCU”“布局原则”。也可以点击课程步骤逐步学习。</div>';
      return null;
    }
    showQAEntry(hits[0].e, hits[0].score);
    if (opts.scroll) { $('qa-card').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
    return hits[0];
  }
  function showQAEntry(entry, score) {
    const box = $('qa-answer');
    box.innerHTML = '';
    const q = document.createElement('div'); q.className = 'qa-q';
    q.innerHTML = `<span class="si-tag">${esc(entry.board === 'BOTH' ? '通用' : entry.board)}</span>${esc(entry.question)}`;
    box.appendChild(q);
    const a = document.createElement('div'); a.textContent = entry.answer;
    box.appendChild(a);
    const refs = document.createElement('div'); refs.className = 'qa-refs';
    for (const r of entry.refs || []) {
      const chip = document.createElement('span'); chip.className = 'net-chip'; chip.textContent = '定位 ' + r;
      chip.addEventListener('click', () => selectComponent(r, { fly: true }));
      refs.appendChild(chip);
    }
    if (refs.children.length) box.appendChild(refs);
    $('qa-timing').textContent = `本地预生成命中${score != null ? ' · score ' + Math.round(score) : ''} · 毫秒级返回`;
  }
  function renderQASuggestions() {
    const box = $('qa-suggest');
    clearNode(box);
    const base = ['这块板是干什么的', '电源怎么进来', '为什么晶振要靠近MCU', 'DRV8425散热怎么做', '布局原则', 'M1和M2区别'];
    const extra = state.boardId === 'M1' ? ['D202有什么问题', 'L201有什么隐患', 'RS-485终端电阻'] : ['M2改了什么', 'Q201怎么防反接', 'SN74LVC1T45是什么'];
    for (const q of base.concat(extra)) {
      const b = document.createElement('button'); b.textContent = q;
      b.addEventListener('click', () => { $('qa-input').value = q; askQA(q, { scroll: true }); });
      box.appendChild(b);
    }
  }

  // ---------- global search ----------
  function initSearch() {
    const inp = $('global-search');
    const res = $('search-results');
    let timer = null;
    function run() {
      const q = inp.value.trim();
      if (!q) { res.hidden = true; clearNode(res); return; }
      const ql = q.toLowerCase();
      const items = [];
      for (const bid of Object.keys(DATA.boards)) {
        const b = DATA.boards[bid];
        for (const c of b.components) {
          if (c.ref.toLowerCase() === ql) items.push({ tag: bid + ' 器件', title: `${c.ref} ${c.value}`, sub: c.role + ' · ' + c.summary.slice(0, 60), kind: 'comp', ref: c.ref, board: bid, score: 100 });
          else if (c.ref.toLowerCase().indexOf(ql) === 0 || (c.value || '').toLowerCase().indexOf(ql) >= 0 || (c.role || '').toLowerCase().indexOf(ql) >= 0) {
            items.push({ tag: bid + ' 器件', title: `${c.ref} ${c.value}`, sub: c.role + ' · ' + c.summary.slice(0, 60), kind: 'comp', ref: c.ref, board: bid, score: 60 });
          }
        }
        for (const n of b.nets) {
          if (n.name.toLowerCase().indexOf(ql) >= 0 || n.short.toLowerCase().indexOf(ql) >= 0 || (n.description || '').toLowerCase().indexOf(ql) >= 0) {
            items.push({ tag: bid + ' 网络', title: n.name, sub: `${n.pin_count || n.pins.length} 引脚 · ${n.description}`, kind: 'net', net: n.name, board: bid, score: 50 });
          }
        }
      }
      for (const h of searchQA(q, null, 6)) {
        items.push({ tag: (h.e.board === 'BOTH' ? '通用' : h.e.board) + ' 问答', title: h.e.question, sub: h.e.answer.slice(0, 70), kind: 'qa', entry: h.e, score: h.score + 10 });
      }
      items.sort((a, b) => b.score - a.score);
      const top = items.slice(0, 12);
      clearNode(res);
      if (!top.length) { res.hidden = true; return; }
      for (const it of top) {
        const d = document.createElement('div'); d.className = 'search-item';
        d.innerHTML = `<span class="si-tag">${esc(it.tag)}</span>${esc(it.title)}<div class="si-sub">${esc(it.sub || '')}</div>`;
        d.addEventListener('mousedown', (ev) => {
          ev.preventDefault();
          res.hidden = true;
          if (it.kind === 'comp') { if (state.compareMode) exitCompare(true); selectComponent(it.ref, { fly: true }); }
          else if (it.kind === 'net') { if (state.compareMode) exitCompare(true); if (state.boardId !== it.board) switchBoard(it.board); selectNet(it.net); }
          else { showQAEntry(it.entry, null); $('qa-card').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
          inp.value = '';
        });
        res.appendChild(d);
      }
      res.hidden = false;
    }
    inp.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 80); });
    inp.addEventListener('focus', run);
    inp.addEventListener('blur', () => setTimeout(() => { res.hidden = true; }, 160));
    inp.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        const q = inp.value.trim();
        if (!q) return;
        const refMatch = q.match(/^([A-Za-z]+\d+)$/);
        if (refMatch) {
          const ref = refMatch[1].toUpperCase();
          if (selectComponent(ref, { fly: true })) { res.hidden = true; inp.value = ''; return; }
        }
        askQA(q, { scroll: true });
        $('qa-input').value = q;
        res.hidden = true;
      } else if (ev.key === 'Escape') { res.hidden = true; inp.blur(); }
    });
  }

  // ---------- voice ----------
  function initVoice() {
    const btn = $('btn-voice');
    const ind = $('voice-indicator');
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      btn.addEventListener('click', () => setStatus('当前浏览器不支持语音识别，请用 Chrome/Edge 并允许麦克风；文字输入与点击仍可正常使用。'));
      return;
    }
    btn.addEventListener('click', () => {
      if (state.voiceOn) { stopVoice(); return; }
      try {
        const rec = new SR();
        rec.lang = 'zh-CN';
        rec.continuous = true;
        rec.interimResults = true;
        rec.onstart = () => { state.voiceOn = true; btn.classList.add('listening'); ind.classList.add('on'); ind.textContent = '🎙 正在听… 你可以说：下一步 / 讲解 U401 / 为什么晶振要靠近MCU'; };
        rec.onend = () => {
          if (state.voiceOn) { try { rec.start(); } catch (e) {} }
          else { btn.classList.remove('listening'); ind.classList.remove('on'); }
        };
        rec.onerror = (ev) => {
          if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
            state.voiceOn = false; btn.classList.remove('listening'); ind.classList.remove('on');
            setStatus('麦克风权限被拒绝：请允许浏览器使用麦克风，或使用文字/点击。');
          }
        };
        rec.onresult = (ev) => {
          let text = '';
          for (let i = ev.resultIndex; i < ev.results.length; i++) text += ev.results[i][0].transcript;
          text = text.trim();
          if (!text) return;
          setStatus('语音识别：' + text);
          handleVoiceCommand(text);
        };
        state.voice = rec;
        state.voiceOn = true;
        rec.start();
      } catch (e) {
        setStatus('语音启动失败：' + e.message);
      }
    });
    function stopVoice() {
      state.voiceOn = false;
      btn.classList.remove('listening');
      ind.classList.remove('on');
      if (state.voice) { try { state.voice.stop(); } catch (e) {} }
    }
    window.__stopVoice = stopVoice;
  }
  function handleVoiceCommand(raw) {
    const t = String(raw || '').toLowerCase().replace(/\s+/g, '');
    if (!t) return;
    if (/下一步|下一个|继续|往下/.test(t)) { if (state.compareMode) exitCompare(false); else nextStep(); return; }
    if (/上一步|上一个|退一步|返回/.test(t)) { prevStep(); return; }
    if (/暂停|停止|别动/.test(t)) { stopAuto(); setStatus('已暂停自动播放。'); return; }
    if (/(自动播放|自动|播放)/.test(t)) { toggleAuto(); setStatus(state.autoOn ? '已开启自动播放。' : '已暂停自动播放。'); return; }
    if (/对比|区别|差异/.test(t)) { enterCompare(); setStatus('已进入 M1 vs M2 对比模式。'); return; }
    if (/自由探索|探索/.test(t)) { if (state.compareMode) exitCompare(false); setMode('explore'); return; }
    if (/问答|提问/.test(t)) { setMode('qa'); return; }
    if (/m1|a版|第一版|一版/.test(t)) { switchBoard('M1'); setStatus('已切换到 M1。'); return; }
    if (/m2|b版|第二版|二版|revb/.test(t)) { switchBoard('M2'); setStatus('已切换到 M2。'); return; }
    if (/开始|课程讲解|课程|学习/.test(t)) { if (state.compareMode) exitCompare(true); setMode('lesson'); state.step = 0; loadLessonStep(0); return; }
    const refM = t.match(/(?:讲解|看看|显示|定位|找到|选中|讲一下)?([a-z]+\d+)/);
    if (refM && refM[1]) {
      const ref = refM[1].toUpperCase();
      if (selectComponent(ref, { fly: true })) { $('qa-input').value = ref + '是什么'; askQA(ref + '是什么', { scroll: true }); return; }
    }
    // concept jump: find lesson step whose title/concepts matches
    const concepts = ['电源', '主控', '驱动', '通信', '布局', '地平面', '晶振', '散热', '限流', '对比'];
    for (const c of concepts) {
      if (t.indexOf(c) >= 0) {
        const steps = currentSteps();
        const idx = steps.findIndex(s => (s.title + (s.concepts || []).join('')).indexOf(c) >= 0);
        if (idx >= 0) { if (state.compareMode) exitCompare(true); loadLessonStep(idx); }
        break;
      }
    }
    $('qa-input').value = raw;
    askQA(raw, { scroll: true });
  }

  // ---------- status ----------
  function setStatus(t) { $('status-line').textContent = t; }

  // ---------- binding ----------
  function bind() {
    document.querySelectorAll('.board-tab[data-board]').forEach(btn => btn.addEventListener('click', () => switchBoard(btn.dataset.board)));
    $('btn-compare').addEventListener('click', () => { if (state.compareMode) exitCompare(false); else enterCompare(); });
    document.querySelectorAll('.mode-tab').forEach(btn => btn.addEventListener('click', () => { if (state.compareMode && btn.dataset.mode !== 'qa') exitCompare(true); setMode(btn.dataset.mode); }));
    $('btn-prev').addEventListener('click', () => { stopAuto(); prevStep(); });
    $('btn-next').addEventListener('click', () => { stopAuto(); nextStep(); });
    $('btn-auto').addEventListener('click', toggleAuto);
    $('btn-clear-sel').addEventListener('click', clearSelection);
    $('btn-zoom-in').addEventListener('click', () => zoomCenter(0.72));
    $('btn-zoom-out').addEventListener('click', () => zoomCenter(1.38));
    $('btn-fit').addEventListener('click', fitBoard);
    $('chk-fcu').addEventListener('change', (e) => { state.layers.fcu = e.target.checked; applyLayerVisibility(); });
    $('chk-bcu').addEventListener('change', (e) => { state.layers.bcu = e.target.checked; applyLayerVisibility(); });
    $('chk-labels').addEventListener('change', (e) => { state.layers.labels = e.target.checked; applyLayerVisibility(); });
    $('qa-send').addEventListener('click', () => { const q = $('qa-input').value; if (q.trim()) askQA(q); });
    $('qa-input').addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { const q = $('qa-input').value; if (q.trim()) askQA(q); } });
    document.querySelectorAll('#quick-chips button').forEach(btn => btn.addEventListener('click', () => {
      const q = btn.dataset.q;
      $('qa-input').value = q;
      askQA(q, { scroll: true });
    }));
    window.addEventListener('keydown', (ev) => {
      if (ev.target && (ev.target.tagName === 'INPUT' || ev.target.tagName === 'TEXTAREA')) return;
      if (ev.key === 'ArrowRight') { stopAuto(); nextStep(); }
      else if (ev.key === 'ArrowLeft') { stopAuto(); prevStep(); }
      else if (ev.key === 'Escape') { clearSelection(); }
    });
    // SVG wheel zoom + drag pan
    svg.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      zoomAt(ev.clientX, ev.clientY, ev.deltaY > 0 ? 1.15 : 0.87);
    }, { passive: false });
    svg.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      // clicking a component must reach its own click handler (pointer capture would retarget it to the svg)
      if (ev.target && ev.target.closest && ev.target.closest('.comp')) return;
      hideTooltip();
      state.drag = { x: ev.clientX, y: ev.clientY, moved: false, view: Object.assign({}, state.view) };
      svg.setPointerCapture(ev.pointerId);
      svg.classList.add('dragging');
    });
    svg.addEventListener('pointermove', (ev) => {
      if (!state.drag) return;
      const dx = ev.clientX - state.drag.x, dy = ev.clientY - state.drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) state.drag.moved = true;
      if (!state.drag.moved) return;
      cancelAnim();
      const r = svg.getBoundingClientRect();
      const v = state.drag.view;
      const scale = Math.min(r.width / v.w, r.height / v.h);
      setView({ x: v.x - dx / scale, y: v.y - dy / scale, w: v.w, h: v.h });
    });
    function endDrag(ev) {
      if (!state.drag) return;
      const moved = state.drag.moved;
      svg.classList.remove('dragging');
      try { svg.releasePointerCapture(ev.pointerId); } catch (e) {}
      state.drag = null;
      if (!moved) {
        // click on empty area
        if (state.selectedRef) clearSelection();
      }
    }
    svg.addEventListener('pointerup', endDrag);
    svg.addEventListener('pointercancel', endDrag);
    window.addEventListener('resize', () => updatePointerGeometry());
  }

  function init() {
    if (!DATA || !DATA.boards || !DATA.boards.M1 || !LESSONS || !QA) {
      $('banner-text').textContent = '数据未加载：请确认 web/data.js / data/boards.json 已生成（运行 engine/build_models.py 与 build_content.py）。';
      return;
    }
    buildIndices();
    bind();
    initSearch();
    initVoice();
    switchBoard('M1');
    setMode('lesson');
    loadLessonStep(0);
    setStatus('欢迎使用 BoardTalk 板书：点击“下一步”开始课程，或点击板上任意器件查看讲解；顶部搜索框可查位号/网络/问答。');
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
