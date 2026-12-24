// The reading, drawn for any moment: DocKe.create(...) -> { draw(ms), T }   ms: milliseconds since the camera's light blinked.
// Nothing here has a memory: the same ms always gives the same picture. The real page can use it like that, too: a touch simply stops asking for later moments.
window.DocKe = { async create({ D, A, layer, info, view, H, before, after, under, top, rows, night = false, when, dot, stay, to }) {
  const M = D.MARK, C = night ? M.night : M.day, NS = "http://www.w3.org/2000/svg", T = M.time, see = D.projector(view, H), { clamp, easeOut, easeBoth } = D, L = info.layout, el = (n, a = {}, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p?.append(e); return e; };
  const edge = L.board.z + L.board.d / 2, carton = [info.cardboard, L.box.w, L.box.h, L.box.d, see], face = D.faceOfBlock(...carton), solid = [after.includes(null) ? D.besideDashes(D.boxOfBlock(...carton), face) : face], BLINK = 160, R = A.READING, half = L.total / 2, from = -half - R.margin, end = half + R.margin, v = (end - from) / R.sweep, passes = (x) => BLINK + (x - from) / v;
  const wide = (n) => Math.max(M.tag, 14 + 10 * String(n ?? 0).length), slope = (() => { const a = see(-2, 0, 1.4), b = see(2, 0, 1.4); return (b[1] - a[1]) / (b[0] - a[0]); })();
  // the digits in the tags: the page has this rule in its own css (css/hero.css, .dk) and says so with DocKe.css = true; any other page gets it from here, once and not with every reading
  if (!DocKe.css) { DocKe.css = document.createElement("style"); DocKe.css.textContent = `.dk text{font:700 ${M.digit}px "Mona Sans",sans-serif;font-feature-settings:"tnum" 0}`; document.head.append(DocKe.css); } under.classList.add("dk"); top.classList.add("dk");

  // ---- what there is to mark, product by product, in the order in which the light meets it
  const room = Math.min(...info.tickets.slice(1).map((n, i) => n[0] - info.tickets[i][0] - info.tickets[i][2])), near = room < M.tag + 9 ? room - 4 - M.tag : 5;      // beside the paper ticket; on the phone there is no room, so the tag lies over the end of its own ticket, never over the next one
  const all = []; const P = after.map((count, k) => {
    const z = L.zones[k], kind = count === null ? "unseen" : count ? "seen" : "none", t = info.tickets[k], w = wide(count);
    const units = kind === "seen" ? info.units.filter((u) => u.product === k).map((u) => ({ ...u, box: D.boxOf(u.kind, u.p, 2 * Math.atan2(u.q[1], u.q[3]), see), at: passes(u.p[0] + L.size[u.kind].w / 2 + 0.01) + 25 * u.row })).sort((a, b) => a.at - b.at) : [];
    const block = kind === "none" ? D.boxOfEmpty(z, edge, see) : kind === "unseen" ? D.boxOfBlock(...carton) : null;
    const cx = t[0] + t[2] + near + w / 2, spot = { x: cx - w / 2, y: t[1] + t[3] / 2 + slope * (cx - t[0] - t[2] / 2) - M.tag / 2, w, h: M.tag }, last = units.length ? units.at(-1).at : passes(kind === "none" ? z.x + z.reach : info.cardboard[0] + L.box.w / 2);
    if (kind === "seen") all.push(...units); return { k, kind, count, w, text: count === null ? "–" : String(count), units, block, spot, closed: last + T.done, last };
  });
  for (const p of P) { const n = p.units.length; p.hold = p.closed + 90; p.ready = p.hold + (n ? T.fold : 60); if (n) { const b = p.units.map((u) => D.grow(u.box, M.pad)), x = Math.min(...b.map((q) => q.x)), y = Math.min(...b.map((q) => q.y)); p.group = { x, y, w: Math.max(...b.map((q) => q.x + q.w)) - x, h: Math.max(...b.map((q) => q.y + q.h)) - y }; } }
  const swept = BLINK + R.sweep, allRead = Math.max(swept, ...P.map((p) => p.ready)) + 60, news = P.filter((p) => before[p.k] !== p.count); news.forEach((p, i) => { p.go = allRead + 90 + 90 * i; p.there = p.go + 90 + T.travel; p.open = p.there + T.open; p.gone = p.open + (stay ?? T.stay); });
  const over = (news.length ? Math.max(...news.map((p) => p.gone)) : allRead + 300) + T.off;

  // ---- the pieces: one path pair per product, one tag, one line, one frame
  const hair = (d, w = 4) => ({ d, fill: "none", stroke: C.hair, "stroke-width": w, "stroke-linecap": "square" });
  for (const p of P) {
    p.g = el("g", {}, under); p.hair = el("path", hair("")  , p.g); p.line = el("path", { fill: "none", stroke: C.mark, "stroke-width": M.line, "stroke-linecap": "square" }, p.g);
    if (p.kind === "none") p.line.setAttribute("stroke", night ? "#ff9a94" : C.none); if (p.kind === "unseen") for (const e of [p.hair, p.line]) e.setAttribute("stroke-linecap", "butt"); if (p.kind === "unseen") { p.line.setAttribute("stroke", C.ink); p.line.setAttribute("stroke-width", 1.5); p.line.setAttribute("stroke-dasharray", "5 4"); }
  }
  for (const p of P) {
    const g = (p.tag = el("g", {}, under)); p.halo = el("rect", { fill: "none", stroke: C.hair, "stroke-width": 1, rx: 2.5 }, g); p.r = el("rect", { rx: 2, fill: p.kind === "unseen" ? C.page : p.kind === "none" ? C.none : C.tag }, g); if (p.kind === "unseen") for (const [a, b] of [["stroke", C.ink], ["stroke-width", 1.5], ["stroke-dasharray", "4 3"]]) p.r.setAttribute(a, b);
    p.t = el("text", { "text-anchor": "middle", fill: p.kind === "unseen" ? C.ink : "#fff" }, g); p.way = null;
  }
  for (const p of news) { p.wayHair = el("line", { stroke: C.hair, "stroke-width": 3.5 }, top); p.way = el("line", { stroke: C.mark, "stroke-width": 1.5 }, top); p.frameHair = el("rect", { fill: "none", stroke: C.hair, "stroke-width": 4 }, top); p.frame = el("rect", { fill: "none", stroke: C.mark, "stroke-width": 2 }, top); p.fly = el("g", {}, top); }
  const set = (e, o) => { for (const k in o) e.setAttribute(k, typeof o[k] === "number" ? o[k].toFixed(2) : o[k]); }, show = (e, a) => { e.style.opacity = a >= 1 ? "" : a.toFixed(3); e.style.display = a > 0.003 ? "" : "none"; }, rect = (e, b) => set(e, { x: b.x, y: b.y, width: Math.max(0, b.w), height: Math.max(0, b.h) });
  const mix = (a, b, k) => a + (b - a) * k, between = (a, b, k) => ({ x: mix(a.x, b.x, k), y: mix(a.y, b.y, k), w: mix(a.w, b.w, k), h: mix(a.h, b.h, k) });
  const tagAt = (p, b, text, fill = 1) => { rect(p.r, b); rect(p.halo, { x: b.x - 0.5, y: b.y - 0.5, w: b.w + 1, h: b.h + 1 }); set(p.t, { x: b.x + b.w / 2, y: b.y + b.h / 2 + 5.7 }); if (p.t.textContent !== text) p.t.textContent = text; p.r.style.fillOpacity = fill; };

  // ---- the rows of the list, if this page has them in sight
  const R0 = rows ? P.map((p) => rows(p.k)) : null;

  // the outlines of one product at a moment, with everything that stands before them; and the same lines drawn together towards the tag: the group keeps its shape, so nothing can cross on the way
  const isUp = (u, ms) => ms >= u.at && ms < P[u.product].hold, pathOf = (p, ms) => { const own = p.units.map((u) => ({ box: u.box, ...D.snap(ms - u.at) })).filter((s) => s.reach > 0), rest = all.filter((u) => !p.units.includes(u)); return own.length ? D.outlines(own, { marked: [...rest.filter((u) => isUp(u, ms)), ...own], bodies: all.filter((u) => !isUp(u, ms)).map((u) => u.box), solid }) : ""; };
  const shrink = (d, g, to) => { const a = to.w / g.w, b = to.h / g.h, X = (v) => (to.x + (v - g.x) * a).toFixed(1), Y = (v) => (to.y + (v - g.y) * b).toFixed(1); return d.replace(/M([\d.-]+) ([\d.-]+)([HV])([\d.-]+)/g, (_, x, y, c, v) => `M${X(x)} ${Y(y)}${c}${c === "H" ? X(v) : Y(v)}`); };

  function draw(ms) {
    // the light
    const x = from + v * (ms - BLINK), on = clamp((ms - BLINK) / R.rise) * (1 - clamp((ms - swept) / R.fall)); if (layer) { const run = on > 0; layer.canvas.style.setProperty("display", run ? "block" : "none", "important"); if (run) layer.draw({ x: Math.min(x, end + 0.02), on, night: night ? 1 : 0, unit: 1 / view.s, beauty: layer.beauty }); }
    if (dot) dot.style.opacity = ms < 0 || ms > 420 ? 0 : ms < 200 ? clamp(ms / 40) : 1 - clamp((ms - 200) / 220);
    const up = all.filter((u) => isUp(u, ms));
    for (const p of P) {
      // outlines: corners first, closed, quiet; the tag counts with every one that closes; then the whole group shrinks into the tag, as one: nothing can cross on the way
      const t = ms - p.last; if (p.kind === "seen") {
        const k = easeBoth((ms - p.hold) / T.fold), snaps = p.units.map((u) => D.snap(ms - u.at)); p.now = p.units.filter((u) => ms >= u.at + T.corners).length; p.has = p.now > 0;
        const d = k >= 1 ? "" : k > 0 ? shrink((p.held ??= pathOf(p, p.hold - 1)), p.group, between(p.group, p.spot, k)) : pathOf(p, ms); set(p.hair, { d }); set(p.line, { d }); p.line.style.strokeOpacity = clamp(Math.max(0, ...snaps.map((s) => s.strong))); p.hair.style.strokeOpacity = 1 - k;
      } else {
        const s = D.snap(t), k = clamp((ms - p.hold) / 60), let_ = 1 - clamp((ms - (p.go !== undefined ? p.go + 60 : allRead)) / 140), d = s.reach <= 0 ? "" : p.kind === "none" ? D.outline(D.grow(p.block, M.pad + s.out), [...up.filter((u) => D.byDepth(u.box, p.block) > 0).map((u) => D.grow(u.box, M.pad)), ...solid.filter((q) => D.byDepth(q, p.block) > 0)], 0.5) : D.dashed(p.block, face, all.map((u) => D.grow(u.box, isUp(u, ms) ? M.pad : -7)), s.out); set(p.hair, { d }); set(p.line, { d }); show(p.g, let_ * clamp(t / 60 + 0.4)); p.now = p.count; p.has = k > 0; p.pop = k;
      }
      // the tag: on the rail; if its number is new it runs along its line into the row and opens there
      const isNew = p.go !== undefined; let a = p.has ? 1 : 0; if (!isNew) a *= 1 - clamp((ms - allRead) / 140); if (isNew && ms >= p.go) {
        const row = to ? to(p) : R0[p.k], goal = row.spot(p.w), start = p.spot, k = clamp((ms - p.go - 90) / T.travel), q = easeOut(k) * 0.35 + easeBoth(k) * 0.65, c = (r) => [r.x + r.w / 2, r.y + r.h / 2], a0 = c(start), a2 = c(goal), a1 = row.door ? row.door() : a2, l1 = Math.hypot(a1[0] - a0[0], a1[1] - a0[1]), l2 = Math.hypot(a2[0] - a1[0], a2[1] - a1[1]), s = q * (l1 + l2), first = s < l1, m = first ? [mix(a0[0], a1[0], s / l1), mix(a0[1], a1[1], s / l1)] : [mix(a1[0], a2[0], l2 ? (s - l1) / l2 : 1), mix(a1[1], a2[1], l2 ? (s - l1) / l2 : 1)], b = { x: m[0] - p.w / 2, y: m[1] - M.tag / 2, w: p.w, h: M.tag }, s0 = first ? m : a1, s1 = a1, grown = easeOut((ms - p.go) / 90);
        if (p.tag.parentNode !== top) { top.append(p.tag); } const e0 = { x: s0[0], y: s0[1] }, e1 = { x: mix(s0[0], s1[0], k > 0 ? 1 : grown), y: mix(s0[1], s1[1], k > 0 ? 1 : grown) }; for (const l of [p.wayHair, p.way]) { set(l, { x1: e0.x, y1: e0.y, x2: e1.x, y2: e1.y }); show(l, first && !row.bare ? 1 : 0); }
        const o = clamp((ms - p.there) / T.open), f = row.frame(), off = clamp((ms - p.gone) / T.off); if (o > 0) { const e = easeOut(o), z = between(goal, f, e); for (const l of [p.frameHair, p.frame]) { rect(l, z); show(l, 1 - off); } tagAt(p, z, p.text, clamp(1 - o * 4)); set(p.t, { x: goal.x + goal.w / 2, y: goal.y + goal.h / 2 + 5.7 }); show(p.t, clamp(1 - (ms - p.there) / 70)); /* the digit stays where the number stands */ show(p.halo, 0); if (p.kind === "unseen") p.r.style.strokeOpacity = clamp(1 - o * 2); a = o < 1 ? 1 : 0; } else { for (const l of [p.frameHair, p.frame]) show(l, 0); tagAt(p, b, p.text); show(p.t, 1); show(p.halo, 1); }
        row.at?.(p, { ms, there: p.there, x: b.x, k, travel: p.go + 90 });
      } else { if (p.tag.parentNode !== under) under.append(p.tag); if (isNew) for (const l of [p.wayHair, p.way, p.frameHair, p.frame]) show(l, 0); if (p.has) tagAt(p, p.spot, p.kind === "seen" ? String(p.now) : p.text); show(p.t, 1); show(p.halo, 1); if (isNew && !to) R0[p.k].at?.(p, { ms: -1 }); }
      show(p.tag, a);
    }
    if (when) when(ms >= (news[0]?.there ?? allRead));
  }
  return { draw, over, news, P, T: { swept, allRead, there: news.map((p) => p.there), over }, passes };
} };

// ---- the phone: the numbers stand right under the shelf, one cell under every product; the tag falls straight into its cell
window.DocKe.cells = (D, before) => {
  const state = (n) => (n === null ? "hidden" : n === 0 ? "out" : n <= 2 ? "low" : "in"), fillOf = { in: 100, low: 32, out: 0, hidden: 0 }, digits = (e, n) => { const s = document.createElement("span"); for (const c of String(n ?? "–")) { const i = document.createElement("i"); i.textContent = c; s.append(i); } e.replaceChildren(s); return s; };
  const list = [...document.querySelectorAll(".cells .cell")].map((el, k) => { const n = el.querySelector(".n"), level = el.querySelector(".level"), put = (v) => { if (el.dataset.now === String(v)) return; el.dataset.now = String(v); el.dataset.state = state(v); digits(n, v); level.style.backgroundSize = `100% ${fillOf[state(v)]}%`; }; put(before[k]);
    return { bare: true, spot: (w) => { const r = n.getBoundingClientRect(); return { x: r.x + r.width / 2 - w / 2, y: r.y + r.height / 2 - 12, w, h: 24 }; }, frame: () => { const r = el.getBoundingClientRect(); return { x: r.x + 3, y: r.y + 1, w: r.width - 6, h: r.height - 2 }; }, at(p, { ms, there }) { const o = D.clamp((ms - there + 100) / 100), done = ms > there + 20; put(ms >= 0 && done ? p.count : before[k]); n.style.opacity = ms < 0 ? 1 : done ? D.clamp((ms - there - 20) / 90) : 1 - o; } }; }); return (k) => list[k];
};
// ---- the rows of the draft page as the reading needs them: where the number stands, the frame, and what turns when the tag passes and lands
window.DocKe.rows = (D, before) => {
  const words = { in: "In stock", low: "Low", out: "Out of stock", hidden: "Not in view" }, says = { in: "There are units on the shelf.", low: "Almost gone.", out: "None left.", hidden: "The camera cannot see that place, so we do not guess." }, state = (n) => (n === null ? "hidden" : n === 0 ? "out" : n <= 2 ? "low" : "in"), { clamp, easeOut } = D;
  const cells = (e, n) => { e.replaceChildren(...[...String(n ?? "–")].map((c) => { const i = document.createElement("i"); i.textContent = c; return i; })); }, fillOf = { in: 100, low: 32, out: 0, hidden: 0 };
  const list = [...document.querySelectorAll(".rows li")].map((li, k) => {
    const n = li.querySelector(".n"), level = li.querySelector(".level"), word = li.querySelector(".word"), say = li.querySelector(".says"), tall = parseFloat(getComputedStyle(n).fontSize) || 27, /* the digits are smaller in a low window, larger in a wide one */ old = document.createElement("span"), neu = document.createElement("span"); let now = before[k]; n.replaceChildren(old, neu); li.classList.remove("found"); say.classList.remove("open"); say.style.display = "none";
    const put = (v) => { li.dataset.state = state(v); word.textContent = words[state(v)]; }; put(now); cells(old, now); old.dataset.v = now; level.style.backgroundSize = `100% ${fillOf[state(now)]}%`;
    return { li, spot: (w) => { const r = n.getBoundingClientRect(), h = D.MARK.tag; return { x: r.right - 0.645 * tall * 0.5 - w / 2, y: r.y + r.height / 2 - h / 2 + 1, w, h }; }, door: () => { const r = li.getBoundingClientRect(), q = n.getBoundingClientRect(); return [r.right + 9, q.y + q.height / 2 + 1]; }, frame: () => { const r = li.getBoundingClientRect(); return { x: r.x - 8, y: r.y + 1.5, w: r.width + 16, h: r.height - 1 }; },
      at(p, { ms, there, x: tx }) {
        if (ms < 0) { if (li.dataset.now !== "old") { put(before[k]); cells(old, before[k]); neu.replaceChildren(); old.style.cssText = ""; say.style.display = "none"; level.style.backgroundSize = `100% ${fillOf[state(before[k])]}%`; li.dataset.now = "old"; } return; } li.dataset.now = "new";
        const wr = word.parentNode.getBoundingClientRect(), passed = ms >= there || tx + p.w < wr.x + wr.width * 0.5; if (passed && li.dataset.state !== state(p.count)) put(p.count); if (passed) level.style.backgroundSize = `100% ${D.easeOut ? fillOf[state(before[k])] + (fillOf[state(p.count)] - fillOf[state(before[k])]) * easeOut((ms - there + 60) / 300) : 0}%`;
        const down = p.count === null || before[k] === null || p.count < before[k], o = clamp((ms - there + 130) / 170), e = o * o; old.style.transform = `translateY(${(down ? 95 : -95) * e}%)`; old.style.opacity = 1 - o; if (neu.dataset.v !== String(p.count)) { cells(neu, p.count); neu.dataset.v = String(p.count); } neu.style.opacity = clamp((ms - there - 20) / 90);
        const s = clamp((ms - there - 60) / 240), open = ["low", "out", "hidden"].includes(state(p.count)) && state(p.count) !== state(before[k]); if (open && s > 0) { say.style.display = "grid"; say.classList.add("open"); const line = say.firstElementChild; line.textContent = says[state(p.count)]; line.style.cssText = `visibility:visible;margin:-6px 0 8px;opacity:${clamp(s * 1.6 - 0.4)}`; say.style.overflow = "hidden"; say.style.height = "auto"; const full = line.offsetHeight + 2; /* one line or two: the column is not equally wide everywhere */ say.style.height = `${easeOut(s) * full}px`; } else say.style.display = "none";
      } };
  }); return (k) => list[k];
};
