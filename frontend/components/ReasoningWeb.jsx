"use client";

import { useEffect, useRef } from 'react'
import { traceEventKey, traceIdsForRoster } from '../lib/trace-event.mjs'
import { BRAIN_NAME, NETWORK_NAME } from '../lib/branding'
import { createAnchoredFlock, advanceAnchoredFlock } from '../lib/anchored-flock.mjs'

// Apex's reasoning web — the lean-orchestrator brain. Two modes:
//   mode="full"  → the whole circuit-brain constellation (front / overview). Orbit rings + PCB
//                  traces + neuron texture + the asymmetric roster, weighted by responsibility
//                  (Chief of staff biggest + closest). On a reasoning turn the consulted nodes
//                  light and cyan particles flow the path.
//   mode="mini"  → chat mode. The core stays calm; only the 1–3 helpers Apex actually consulted
//                  BLOOM out for a beat (pulse + label) then retract. Keeps the corner uncluttered.
// `coreless` hides Apex's own core (used in front mode, layered over the 3D particle orb, so there
// is one bright centre, not two). Driven by the backend `trace` WS event. See APEX_ARCHITECTURE.md.
//
// Aesthetic (ref: navy AI-brain): thin lines, small cyan particles, structured-chaos glow.
// Pure SVG + rAF, built imperatively; decorative (pointer-events none).

// Site adaptation: `roster`, `anchor` and `viewBox` are optional overrides so a
// caller can re-arrange the constellation (the pitch deck parks Apex to one side
// and needs the roster hanging below the core, not wrapped around it). Omit them
// and this behaves exactly as the app copy does.
const NS = 'http://www.w3.org/2000/svg'
const AX_DEFAULT = 340, AY_DEFAULT = 240   // exact viewBox centre = the orb's world-origin anchor (where the 3D particle
                           // ball is centred), so the spoke hub originates from the particle cluster's centre
const COL = { consultant: '#00e5ff', doer: '#f5a623', tool: '#7f9bb3' }

// Right side re-spaced into a clean vertical ladder (drive→finance→editor→memory→email→design)
// so no label collides with a neighbouring circle. Left/bottom unchanged.
const ROSTER = [
  ['chief_of_staff', 'Chief of staff', 'consultant', 250, 212, true, 18, 9],
  ['memory', 'Memory', 'consultant', 452, 250, true, -18, 8],
  ['strategist', 'Strategist', 'consultant', 296, 118, true, -22, 6.5],
  ['researcher', 'Researcher', 'consultant', 182, 150, true, 24, 6.5],
  ['finance', 'Finance', 'consultant', 436, 148, true, -20, 6.5],
  ['editor', 'Editor', 'consultant', 584, 208, true, -26, 6.5],
  ['sales', 'Sales', 'doer', 158, 266, true, 22, 6.5],
  ['marketing', 'Marketing', 'doer', 195, 298, true, 22, 6.5],
  ['ops', 'Ops', 'doer', 232, 330, true, 20, 6.5],
  ['social_media', 'Social', 'doer', 330, 374, true, -16, 6.5],
  ['engineering', 'Engineering', 'doer', 426, 350, true, -18, 6.5],
  ['design', 'Design', 'doer', 502, 312, true, -22, 6.5],
  ['developer', 'Developer', 'doer', 118, 356, false, 26, 6],
  ['analytics', 'Analytics', 'tool', 256, 388, false, 20, 5.5],
  ['crm', 'CRM', 'tool', 414, 392, true, -18, 5.5],
  ['calendar', 'Calendar', 'tool', 560, 356, true, -24, 5.5],
  ['email', 'Email', 'tool', 608, 286, false, -26, 5.5],
  ['drive', 'Drive', 'tool', 582, 132, false, 24, 5.5],
]
const META = {}; ROSTER.forEach((r) => { META[r[0]] = { label: r[1], col: COL[r[2]] } })

const LEVEL = { standby: 0.32, listening: 0.6, processing: 0.85, reasoning: 0.95, speaking: 0.78 }

export default function ReasoningWeb({ state = 'standby', trace = null, mode = 'full', coreless = false, motionEnabled = false, onSelect = null, light = false, roster = null, anchor = null, viewBox = null, traces = true }) {
  const svgRef = useRef(null)
  const apiRef = useRef(null)
  const stateRef = useRef(state)
  stateRef.current = state
  const onSelectRef = useRef(onSelect); onSelectRef.current = onSelect   // click a node → open its cockpit

  useEffect(() => {
    const svg = svgRef.current
    if (!svg || apiRef.current) return
    const AX = anchor ? anchor[0] : AX_DEFAULT
    const AY = anchor ? anchor[1] : AY_DEFAULT
    const NODES = roster || ROSTER
    let running = false
    let latestIds = []
    let pointer = null, flock = [], flockStart = [], flockElements = []
    const pointerHost=svg.closest('.network')||svg.parentElement
    const movePointer=e=>{
      if(!running||mode!=='full')return
      const matrix=svg.getScreenCTM()
      if(!matrix)return
      const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY
      const q=p.matrixTransform(matrix.inverse())
      if(Number.isFinite(q.x)&&Number.isFinite(q.y))pointer={x:q.x,y:q.y}
    }
    const leavePointer=()=>{pointer=null}
    pointerHost?.addEventListener('pointermove',movePointer,{passive:true})
    pointerHost?.addEventListener('pointerleave',leavePointer)
    pointerHost?.addEventListener('pointercancel',leavePointer)
    const paintFlock=(next)=>{
      next.forEach((a,i)=>{
        const label=`translate(${a.x.toFixed(3)} ${a.y.toFixed(3)})`
        if(flockElements[i].getAttribute('transform')!==label)flockElements[i].setAttribute('transform',label)
      })
      flock=next
    }
    let resetTrace = () => {}
    let markStatic = () => {}
    const timers = new Set()
    const schedule = (fn, delay) => {
      const id = setTimeout(() => { timers.delete(id); fn() }, delay)
      timers.add(id)
      return id
    }
    // Day-mode palette (P5) — every structural color routes through P so the web is legible on the
    // light paper bg (labels were white-on-light = invisible). Remounted via key={theme} upstream.
    const P = light ? {
      ring: '#93a9bb', pcb: '#5d7f97', pcbDot: '#0e7490', fieldMesh: '#9db1c0', fieldDot: '#0e7490',
      mesh: '#8ba2b4', spoke: '#46708e', spokeHot: '#0891b2', link: '#0d9488',
      label: '#1f2d3a', labelMinor: '#55677a', labelDorm: '#8a99a8', mote: '#0aa9c8', moteHot: '#067a96',
      col: { consultant: '#067a96', doer: '#b26d05', tool: '#64748b' },
    } : {
      ring: '#1b5f78', pcb: '#1c5f7a', pcbDot: '#37d6ef', fieldMesh: '#143f4f', fieldDot: '#2bd0e6',
      mesh: '#1a5468', spoke: '#22566b', spokeHot: '#33eaff', link: '#5eead4',
      label: '#dfeaf3', labelMinor: '#93a8ba', labelDorm: '#546a7d', mote: '#5fe0f2', moteHot: '#bff6ff',
      col: { consultant: '#00e5ff', doer: '#f5a623', tool: '#7f9bb3' },
    }
    const mk = (t, a = {}) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e }
    const defs = mk('defs')
    defs.innerHTML = '<filter id="rw-glow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter><filter id="rw-soft" x="-150%" y="-150%" width="400%" height="400%"><feGaussianBlur stdDeviation="9"/></filter><filter id="rw-line" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="1.9" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    const flockG=mk('g',{'data-flock':'','data-flock-state':'anchored','aria-hidden':'true','pointer-events':'none'})
    const ringsG = mk('g'), pcbG = mk('g'), fillG = mk('g'), meshG = mk('g'), spokesG = mk('g'), pulsesG = mk('g'), nodesG = mk('g'), coreG = mk('g')
    svg.append(defs, pcbG, ringsG, fillG, meshG, spokesG, flockG, pulsesG, nodesG, coreG)
    // Soft glow on the connective tissue (lines/traces) so the whole web shimmers (ref look). Text
    // labels live in nodesG (unfiltered) so they stay crisp.
    // Dark mode: glow the connective tissue (the shimmer look). Light mode: NO blur — crisp thin
    // lines read as a blueprint on paper; the glow was what made them look foggy gray (Ruben).
    if (!light) [pcbG, meshG, spokesG].forEach((grp) => grp.setAttribute('filter', 'url(#rw-line)'))
    let seed = 11; const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280
    const pathD = (bx, by, bend) => {
      const mx = (AX + bx) / 2, my = (AY + by) / 2, dx = bx - AX, dy = by - AY, l = Math.hypot(dx, dy) || 1
      return `M${AX} ${AY} Q${mx + (-dy / l) * bend} ${my + (dx / l) * bend} ${bx} ${by}`
    }

    // ── shared particle system — small cyan particles flowing a spoke ──
    const live = []
    let allNodes = []           // full-mode roster, for per-node pulsing
    const spawn = (spoke, faint) => {
      const el = mk('circle', { r: faint ? 0.9 : 1.4, fill: faint ? P.mote : P.moteHot, filter: 'url(#rw-glow)' })
      pulsesG.append(el); live.push({ el, born: performance.now(), spoke, L: spoke.getTotalLength(), faint })
    }

    // ── Apex core (unless layered over the 3D orb) ──
    let halo, ring, gold, hot
    if (!coreless) {
      halo = mk('circle', { cx: AX, cy: AY, r: 30, fill: '#0bd0ff', opacity: 0.14, filter: 'url(#rw-soft)' })
      ring = mk('circle', { cx: AX, cy: AY, r: 18, fill: 'none', stroke: '#7df1ff', 'stroke-width': 1.2, opacity: 0.6 })
      gold = mk('circle', { cx: AX, cy: AY, r: 11, fill: '#ffcf6b', filter: 'url(#rw-glow)' })
      hot = mk('circle', { cx: AX, cy: AY, r: 4, fill: '#ffffff', filter: 'url(#rw-glow)' })
      const lab = mk('text', { x: AX, y: AY + 34, 'text-anchor': 'middle', 'font-size': 12, 'font-family': 'inherit', fill: '#ffcf6b' })
      lab.textContent = BRAIN_NAME
      coreG.append(halo, ring, gold, hot, lab)
    }

    let fire
    if (mode === 'full') {
      // Concentric orbit rings + PCB circuit traces — thin, faint, "structured chaos".
      ;[72, 128, 186].forEach((r) => ringsG.append(mk('circle', { cx: AX, cy: AY, r, fill: 'none', stroke: P.ring, opacity: 0.32, 'stroke-width': 1, 'stroke-dasharray': '1 7' })))
      // Long PCB traces fanning right out to the edges (start just outside the orb ring), each ending
      // in a glowing terminal circle. Mid-band vertically.
      // Site adaptation: `traces={false}` drops them - beside a slide they read as
      // stray rules across the text rather than as circuitry.
      ;[-1, 1].forEach((side) => { if (!traces) return; for (let i = 0; i < 6; i++) {
        const y = AY + (i - 2.5) * 52 + (rnd() * 16 - 8)
        const startX = AX + side * (126 + rnd() * 34)
        const midX = side < 0 ? (40 + rnd() * 56) : (584 + rnd() * 56)
        const y2 = y + (rnd() * 30 - 15)
        const jogX = side < 0 ? (10 + rnd() * 18) : (652 + rnd() * 18)
        pcbG.append(mk('path', { d: `M${startX} ${y} H${midX} V${y2} H${jogX}`, fill: 'none', stroke: P.pcb, opacity: 0.5, 'stroke-width': 1 }))
        pcbG.append(mk('circle', { cx: jogX, cy: y2, r: 2.4, fill: P.pcbDot, opacity: 0.85 }))   // glowing end (via group glow)
        pcbG.append(mk('circle', { cx: startX, cy: y, r: 1.3, fill: P.fieldDot, opacity: 0.45 }))
      } })
      // Ordered chaos: keep the neuron texture sparse + LOCAL so it never tangles into the spokes.
      const fill = []; for (let i = 0; i < 15; i++) { const x = 36 + rnd() * 608, y = 34 + rnd() * 412; if (Math.hypot(x - AX, y - AY) > 175) fill.push({ x, y }) }
      fill.forEach((f) => {
        let near = null, nd = 1e9
        fill.forEach((g) => { if (g !== f) { const d = Math.hypot(g.x - f.x, g.y - f.y); if (d < nd) { nd = d; near = g } } })
        if (near && nd < 110) meshG.append(mk('line', { x1: f.x, y1: f.y, x2: near.x, y2: near.y, stroke: P.fieldMesh, 'stroke-width': 1, opacity: 0.45 }))
        const c = mk('circle', { cx: f.x, cy: f.y, r: 1.1, fill: P.fieldDot })
        c.style.animation = `rwTwinkle 4s ease-in-out ${(rnd() * 4).toFixed(2)}s infinite`
        fillG.append(c)
      })
      const map = {}, pts = []
      NODES.forEach((r) => { const n = { id: r[0], label: r[1], layer: r[2], x: r[3], y: r[4], live: r[5], bend: r[6], r: r[7], col: P.col[r[2]] || COL[r[2]] }; map[r[0]] = n; pts.push(n) })
      // Keep a clear moat around the centre so no node sits ON the orb — push the inner ring out.
      const MINR = 128
      pts.forEach((n) => { const dx = n.x - AX, dy = n.y - AY, d = Math.hypot(dx, dy) || 1; if (d < MINR) { n.x = AX + dx / d * MINR; n.y = AY + dy / d * MINR } })
      // Only the SINGLE nearest neighbour per node — enough to feel networked without a tangle.
      pts.forEach((n) => {
        const o = pts.filter((m) => m !== n).map((m) => ({ m, d: Math.hypot(m.x - n.x, m.y - n.y) })).sort((a, b) => a.d - b.d)[0]
        if (o && n.id < o.m.id && o.d < 150) meshG.append(mk('line', { x1: n.x, y1: n.y, x2: o.m.x, y2: o.m.y, stroke: P.mesh, 'stroke-width': 1, opacity: 0.5 }))
      })
      pts.forEach((n) => {
        n.spoke = mk('path', { d: pathD(n.x, n.y, n.bend), fill: 'none', stroke: P.spoke, 'stroke-width': 1, opacity: n.live ? 0.78 : 0.4 })
        spokesG.append(n.spoke)
        // Glowing ring (circumference only) — soft halo behind (pulses on its own phase), hollow ring on top.
        const rr = n.live ? n.r : 5.5
        n.haloR = rr + 1.5; n.phase = rnd() * 6.283
        n.halo = mk('circle', { cx: n.x, cy: n.y, r: n.haloR, fill: n.col, filter: 'url(#rw-glow)', opacity: n.live ? 0.34 : 0.2 })
        nodesG.append(n.halo)
        n.circ = mk('circle', { cx: n.x, cy: n.y, r: rr, fill: 'none', stroke: n.col, 'stroke-width': n.live ? 2 : 1.3, opacity: n.live ? 1 : 0.6 })
        if (!n.live) n.circ.setAttribute('stroke-dasharray', '2 2')
        nodesG.append(n.circ)
        const dx = n.x - AX, dy = n.y - AY, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d, off = rr + 11
        // Bottom-most nodes: label ABOVE the node so it doesn't drop into the STANDBY bar below.
        const above = uy > 0.82
        // Visual hierarchy (UI sweep): tool dorms + unbuilt nodes must not carry the same label weight
        // as live AGENTS — a dashed "Drive" reading as big as "Design" was misleading the map.
        const minor = !n.live || n.layer === 'tool'
        const t = mk('text', {
          x: above ? n.x : n.x + ux * off,
          y: above ? n.y - (rr + 9) : n.y + uy * off + (Math.abs(uy) < 0.3 ? 4 : 0),
          'text-anchor': above ? 'middle' : (ux > 0.3 ? 'start' : (ux < -0.3 ? 'end' : 'middle')),
          'font-size': minor ? 9.5 : 12, 'font-family': 'inherit',
          fill: !n.live ? P.labelDorm : (minor ? P.labelMinor : P.label),
          opacity: !n.live ? 0.75 : 1 })
        t.textContent = n.label
        nodesG.append(t)
        // Clickable: a generous transparent hit target over the node opens its cockpit. The SVG is
        // pointer-events:none (decorative), but this child re-enables events for itself only.
        const hit = mk('circle', { cx: n.x, cy: n.y, r: Math.max(rr + 13, 17), fill: 'transparent' })
        hit.style.pointerEvents = 'all'; hit.style.cursor = 'pointer'   // 'all' captures over a transparent fill ('auto' needs visible paint)
        const select = () => onSelectRef.current?.({ name: n.label, key: n.id, color: n.col })
        hit.setAttribute('role', 'button')
        hit.setAttribute('tabindex', '0')
        hit.setAttribute('aria-label', n.label)
        hit.setAttribute('aria-haspopup', 'dialog')
        hit.addEventListener('click', select)
        hit.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select() } })
        hit.addEventListener('focus', () => { hit.setAttribute('stroke', n.col); hit.setAttribute('stroke-width', '2') })
        hit.addEventListener('blur', () => hit.removeAttribute('stroke'))
        t.style.pointerEvents = 'all'; t.style.cursor = 'pointer'
        t.addEventListener('click', select)
        nodesG.append(hit)
      })
      resetTrace = () => pts.forEach(n => {
        n.spoke.setAttribute('stroke', P.spoke); n.spoke.setAttribute('stroke-width', 1)
        n.spoke.setAttribute('opacity', n.live ? 0.78 : 0.4)
        n.circ.removeAttribute('filter'); n.circ.setAttribute('r', n.live ? n.r : 5.5)
        n.circ.setAttribute('stroke-width', n.live ? 2 : 1.3); n.circ.setAttribute('opacity', n.live ? 1 : 0.6)
        n.halo.setAttribute('r', n.haloR); n.halo.setAttribute('opacity', n.live ? 0.34 : 0.2)
      })
      markStatic = (ids) => {
        resetTrace()
        ids.forEach(id => { const n = map[id]; if (n) { n.spoke.setAttribute('stroke', P.spokeHot); n.spoke.setAttribute('stroke-width', 1.6) } })
      }
      fire = (ids) => {
        ids.forEach((id, k) => {
          const n = map[id]; if (!n) return
          schedule(() => {
            n.spoke.setAttribute('stroke', P.spokeHot); n.spoke.setAttribute('stroke-width', 1.6)
            n.spoke.setAttribute('opacity', 0.7)
            n._until = performance.now() + 1150
            const stream = () => { if (running && performance.now() < n._until) { spawn(n.spoke, false); schedule(stream, 105) } }
            stream()
            schedule(() => { n.circ.setAttribute('filter', 'url(#rw-glow)'); n.circ.setAttribute('r', (n.live ? n.r : 5.5) + 3); n.circ.setAttribute('stroke-width', n.live ? 3 : 2); n.circ.setAttribute('opacity', 1) }, 560)
            schedule(() => {
              n.spoke.setAttribute('stroke', P.spoke); n.spoke.setAttribute('stroke-width', 1)
              n.spoke.setAttribute('opacity', n.live ? 0.78 : 0.4)
              n.circ.removeAttribute('filter'); n.circ.setAttribute('r', n.live ? n.r : 5.5); n.circ.setAttribute('stroke-width', n.live ? 2 : 1.3); n.circ.setAttribute('opacity', n.live ? 1 : 0.6)
            }, 2050)
          }, k * 210)
        })
        // connections between co-active agents — a transient link so multiple agents working the same turn
        // READ as collaborating (not just Apex→each). Auto-removed after ~2.4s.
        const co = ids.map((id) => map[id]).filter(Boolean)
        for (let i = 0; i < co.length - 1; i++) {
          const a = co[i], b = co[i + 1]
          const ln = mk('line', {
            x1: +a.circ.getAttribute('cx'), y1: +a.circ.getAttribute('cy'),
            x2: +b.circ.getAttribute('cx'), y2: +b.circ.getAttribute('cy'),
            stroke: P.link, 'stroke-width': 1.3, opacity: 0,   // solid agent↔agent link (no dashes)
          })
          pulsesG.append(ln)
          schedule(() => ln.setAttribute('opacity', 0.6), 560)
          schedule(() => ln.remove(), 2400)
        }
      }
      // Decorative flock groups orbit near fixed semantic anchors; their
      // location never represents a prediction, action, or additional agent.
      flockStart=createAnchoredFlock(pts,AX,AY)
      flockElements=flockStart.map((_,i)=>{
        const e=mk('g',{'data-flock-agent':String(i),'aria-hidden':'true','pointer-events':'none'})
        e.append(mk('circle',{r:2.2,fill:P.mote,opacity:.58}),mk('circle',{r:4.2,fill:'none',stroke:P.mote,'stroke-width':.6,opacity:.23}))
        flockG.append(e);return e
      })
      paintFlock(flockStart)
      allNodes = pts
      apiRef.current = { fire, liveNodes: pts.filter((p) => p.live), allSpokes: pts.map((p) => p.spoke) }
    } else {
      // mini — calm core, on-demand bloom.
      ;[34, 64].forEach((r) => ringsG.append(mk('circle', { cx: AX, cy: AY, r, fill: 'none', stroke: P.ring, opacity: 0.3, 'stroke-width': 1, 'stroke-dasharray': '1 7' })))
      const bloomEls = []; let fadeT = null
      const bloomOne = (id, angDeg, store) => {
        const info = META[id]; if (!info) return
        const a = angDeg * Math.PI / 180, R = 98
        const nx = AX + R * Math.cos(a), ny = AY + R * Math.sin(a)
        const cpx = AX + (nx - AX) * 0.5 - (ny - AY) * 0.18, cpy = AY + (ny - AY) * 0.5 + (nx - AX) * 0.18
        const sp = mk('path', { d: `M${AX} ${AY} Q${cpx} ${cpy} ${nx} ${ny}`, fill: 'none', stroke: info.col, 'stroke-width': 1.6, opacity: 0 })
        spokesG.append(sp); store.push(sp); sp.style.transition = 'opacity .3s'; requestAnimationFrame(() => sp.setAttribute('opacity', 0.5))
        const until = performance.now() + 1100
        const stream = () => { if (running && performance.now() < until) { spawn(sp, false); schedule(stream, 105) } }
        stream()
        schedule(() => {
          const g = mk('circle', { cx: nx, cy: ny, r: 0, fill: info.col, filter: 'url(#rw-glow)' }); nodesG.append(g); store.push(g)
          g.style.transition = 'r .3s'; requestAnimationFrame(() => g.setAttribute('r', 6.5))
          const ux = (nx - AX) / R, uy = (ny - AY) / R
          const t = mk('text', { x: nx + ux * 13, y: ny + uy * 13 + (Math.abs(uy) < 0.3 ? 4 : 0), 'text-anchor': ux > 0.3 ? 'start' : (ux < -0.3 ? 'end' : 'middle'), 'font-size': 12, 'font-family': 'inherit', fill: P.label, opacity: 0 })
          t.textContent = info.label; nodesG.append(t); store.push(t); t.style.transition = 'opacity .35s'; requestAnimationFrame(() => t.setAttribute('opacity', 1))
        }, 520)
      }
      fire = (ids) => {
        if (fadeT) clearTimeout(fadeT)
        bloomEls.forEach((e) => e.remove()); bloomEls.length = 0
        const c = ids.length, layouts = { 1: [-48], 2: [-74, -20], 3: [-118, -62, -8] }
        const angs = layouts[c] || ids.map((_, j) => -90 + (j - (c - 1) / 2) * 46)
        ids.forEach((id, k) => schedule(() => bloomOne(id, angs[k], bloomEls), k * 200))
        fadeT = schedule(() => {
          bloomEls.forEach((e) => { e.style.transition = 'opacity .6s'; e.setAttribute('opacity', 0) })
          schedule(() => { bloomEls.forEach((e) => e.remove()); bloomEls.length = 0 }, 650)
        }, c * 200 + 2600)
      }
      apiRef.current = { fire, liveNodes: [] }
    }

    let raf = 0, last = performance.now(), phase = 0
    const loop = (t) => {
      if (!running) return
      const elapsed = Math.max(0, (t - last) / 1000); last = t
      const dt = Math.min(0.05, elapsed)
      const lvl = LEVEL[stateRef.current] ?? 0.4
      const awake = stateRef.current !== 'standby'
      // One phase clock that runs FASTER when Apex is awake — drives all the glow/pulsing, so the
      // whole web visibly quickens the moment Apex wakes (no period jump: we accumulate phase).
      phase += dt * (0.85 + 1.9 * lvl)
      const k = (Math.sin(phase) + 1) / 2
      if (!coreless) {
        gold.setAttribute('r', (9 + 4 * lvl) + (1.4 + 1.8 * lvl) * k)
        hot.setAttribute('r', 3.4 + 1.2 * lvl + 1 * k)
        halo.setAttribute('r', 26 + 8 * lvl + 5 * k); halo.setAttribute('opacity', (0.08 + 0.1 * lvl) + 0.06 * k)
        ring.setAttribute('r', 18 + 2.4 * k); ring.setAttribute('opacity', (0.4 + 0.25 * lvl) + 0.18 * k)
      }
      // Every node breathes on its OWN phase (ordered chaos — never all at once).
      for (let i = 0; i < allNodes.length; i++) {
        const n = allNodes[i]; if (!n.halo) continue
        const kk = (Math.sin(phase * 0.85 + n.phase) + 1) / 2
        n.halo.setAttribute('opacity', (n.live ? 0.16 : 0.09) + (n.live ? 0.30 : 0.18) * kk)
        n.halo.setAttribute('r', n.haloR + 2 * kk)
      }
      // Reuse the existing frame loop. Replace random ambient spoke
      // particles with bounded anchored decoration. Actual receipt-driven
      // trace particles remain separate and are never spawned by the cursor.
      if(mode==='full'&&flock.length&&(awake||pointer||flock.some((a,i)=>a!==flockStart[i]))){
        const next=advanceAnchoredFlock(flock,elapsed,{pointer,active:awake,phase})
        // Use the original objects once settled, eliminating idle writes.
        paintFlock(next.map((a,i)=>a.x===a.homeX&&a.y===a.homeY&&a.vx===0&&a.vy===0?flockStart[i]:a))
      }
      // Local diagnostic state changes only when engagement/return changes.
      // Never expose pointer coordinates, market values, or task contents.
      const flockState=awake?'task_active':pointer?'pointer_active':flock.some((a,i)=>a!==flockStart[i])?'returning':'anchored'
      if(mode==='full'&&flock.length&&flockG.getAttribute('data-flock-state')!==flockState)flockG.setAttribute('data-flock-state',flockState)
      for (let i = live.length - 1; i >= 0; i--) {
        const p = live[i], pr = (t - p.born) / 620
        if (pr >= 1) { p.el.remove(); live.splice(i, 1); continue }
        const q = p.spoke.getPointAtLength(pr * p.L)
        p.el.setAttribute('cx', q.x); p.el.setAttribute('cy', q.y)
        p.el.setAttribute('opacity', (p.faint ? 0.4 : 0.9) * Math.sin(pr * Math.PI))
      }
      raf = requestAnimationFrame(loop)
    }
    const stop = () => {
      running = false; cancelAnimationFrame(raf); raf = 0
      timers.forEach(clearTimeout); timers.clear(); live.length = 0; pulsesG.replaceChildren()
      pointer=null;paintFlock(flockStart)
      flockG.setAttribute('data-flock-state','anchored')
    }
    apiRef.current.fire = (ids) => {
      latestIds = ids
      if (running) fire(ids)
      else markStatic(ids)
    }
    apiRef.current.setMotion = (enabled) => {
      if (enabled === running) return
      if (!enabled) { stop(); markStatic(latestIds); return }
      resetTrace(); running = true; last = performance.now()
      raf = requestAnimationFrame(loop)
    }
    return () => { stop(); pointerHost?.removeEventListener('pointermove',movePointer);pointerHost?.removeEventListener('pointerleave',leavePointer);pointerHost?.removeEventListener('pointercancel',leavePointer);apiRef.current = null; svg.replaceChildren() }
  }, [mode, coreless, roster, anchor, viewBox, traces, light])

  // The parent recreates trace objects on status polling. Use the value
  // identity so identical observations do not re-fire the animation, while
  // changed helper IDs or a rebuilt graph receive the current observation.
  useEffect(() => { apiRef.current?.setMotion(motionEnabled) }, [motionEnabled, mode, coreless, roster, anchor, viewBox, traces, light])
  const traceEvent = traceEventKey(trace)
  useEffect(() => {
    if (!apiRef.current) return
    const ids = traceEvent ? traceIdsForRoster(traceEvent, roster || ROSTER) : []
    apiRef.current.fire(ids)
  }, [traceEvent, roster, mode, coreless, anchor, viewBox, traces, light])

  return (
    <>
      <style>{`@keyframes rwTwinkle{0%,100%{opacity:.14}50%{opacity:.42}}@keyframes rwFlow{to{stroke-dashoffset:-14}}`}</style>
      <svg ref={svgRef} width="100%" height="100%" viewBox={viewBox || "0 0 680 480"}
           preserveAspectRatio="xMidYMid meet"
           style={{ fontFamily: 'inherit', pointerEvents: 'none', overflow: 'visible' }}
           data-motion-running={String(motionEnabled)} role={onSelect ? "group" : "img"} aria-label={NETWORK_NAME} />
    </>
  )
}
