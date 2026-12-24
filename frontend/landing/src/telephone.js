// The telephone that leans on the left end of the shelf: in the closing it is the last light of the evening, and it still stands there on the log in page at night. One object for both places.
// Its page is film/phone-page.js, scrolled past the photo: the same list as beside the shelf, from the last reading and from nothing else.
import { BufferAttribute, BufferGeometry, CanvasTexture, DataTexture, DoubleSide, GLSL3, Group, LinearFilter, LinearMipmapLinearFilter, Matrix4, Mesh, Quaternion, RawShaderMaterial, SRGBColorSpace, Vector3 } from "three";
import { turn } from "./rehearse.js";
import { CURVE, HEAD, ROOM } from "./three/glsl.js";
import { U } from "./three/light.js";
import { thingMaterial } from "./three/materials.js";
import { toGeometry } from "./three/pack.js";
import { MATERIALS } from "./data.gen.js";
import { IDS, paint } from "./film/phone-page.js";

const RAD = Math.PI / 180,
  LEAN = 22, // degrees it leans back against the price rail, and is turned to the left
  TURN = 3,
  LONG = 1.535, // the telephone: its length; half the width, half the length and the corners of its screen, how high that lies over its back
  SCREEN = [0.3335, 0.7335],
  ROUND = 0.078,
  UP = 0.0805,
  SIZE = [780, 1716]; // its page in pixels: three to four times as fine as it is seen, or the numbers would sparkle while the view moves
// Its body, by formula and not from the 3D model: that one has four corners where a round one should be, right for the view "side"; in the closing the telephone is the largest thing in the window. Numbers as there: it lies on its
// back, the screen up, the upper end at -z. Frame: a band with soft edges; on it the black glass
const BODY = { half: [0.3675, 0.7675], round: 0.108, thick: 0.078, soft: 0.022, glass: [0.3515, 0.7515, 0.092, 0.0792] };
function body() {
  const P = [],
    N = [],
    M = [],
    I = [],
    of = (name) => MATERIALS.findIndex((m) => m.name === "SET_phone_" + name),
    // the outline, counted from the middle: places and the way out, ten steps a corner
    ring = (w, l, r) =>
      Array.from({ length: 44 }, (_, i) => {
        const c = Math.floor(i / 11),
          a = ((c + (i % 11) / 10) * Math.PI) / 2,
          x = Math.sin(a),
          z = Math.cos(a);
        return [(c < 2 ? 1 : -1) * (w - r) + r * x, (c === 0 || c === 3 ? 1 : -1) * (l - r) + r * z, x, z];
      }),
    row = (list, inset, y, up, name) => {
      const at = P.length / 3,
        k = Math.sqrt(1 - up * up);
      for (const [x, z, a, b] of list) {
        P.push(x - a * inset, y, z - b * inset);
        N.push(a * k, up, b * k);
        M.push(of(name));
      }
      return at;
    },
    lid = (at, up) => {
      for (let i = 1; i < 43; i++) up ? I.push(at, at + i, at + i + 1) : I.push(at, at + i + 1, at + i);
    };
  const { half, round, thick, soft, glass } = BODY,
    edge = ring(...half, round);
  let last = null;
  for (let j = 0; j <= 11; j++) {
    const a = (Math.min(j, 5) / 5 + Math.max(0, j - 6) / 5) * (Math.PI / 2), // up over the front edge, down the side, round the back one
      up = Math.cos(a),
      y = j < 6 ? thick - soft * (1 - up) : soft * (1 + up),
      at = row(edge, soft * (1 - Math.sin(a)), y, up, "frame");
    if (last !== null) for (let i = 0; i < 44; i++) { const n = (i + 1) % 44; I.push(last + i, at + i, at + n, last + i, at + n, last + n); }
    last = at;
  }
  lid(row(ring(half[0] - soft, half[1] - soft, round - soft), 0, 0, -1, "back"), false);
  lid(row(ring(...glass.slice(0, 3)), 0, glass[3], 1, "glass"), true);
  return toGeometry({ P: Float32Array.from(P), N: Float32Array.from(N), M: Uint8Array.from(M), I: Uint16Array.from(I) });
}
// What throws its shadow: only its back, thin. The front edge hangs 3 mm over the counter, and with the whole body the shadow picture would lay a dark line there where the low sun shines in under it
function back() {
  const [w, l] = BODY.half,
    r = BODY.round * 0.45,
    q = [[-w, l - r], [r - w, l], [w - r, l], [w, l - r], [w, r - l], [w - r, -l], [r - w, -l], [-w, r - l]],
    g = new BufferGeometry(),
    P = [0.004, 0.02].flatMap((y) => q.flatMap(([x, z]) => [x, y, z, 1])),
    I = [];
  for (let i = 0; i < 8; i++) {
    const n = (i + 1) % 8;
    I.push(i, n, 8 + n, i, 8 + n, 8 + i);
    if (i > 0 && i < 7) I.push(0, i + 1, i, 8, 8 + i, 8 + i + 1);
  }
  g.setAttribute("position", new BufferAttribute(Float32Array.from(P), 4));
  g.setIndex(I);
  g.userData.size = 1;
  return g;
}
const toLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

// The lit screen: its picture is its light; the glass over it mirrors the room. The corners are round by a formula, so they are smooth at any size
const screenMaterial = (map, show) =>
  new RawShaderMaterial({
    glslVersion: GLSL3,
    uniforms: { uMirror: U.uMirror, uMap: { value: map }, uShow: show },
    transparent: true,
    premultipliedAlpha: true,
    vertexShader:
      "in vec3 position; in vec2 uv; uniform mat4 projectionMatrix, viewMatrix, modelMatrix; out vec3 vP, vN; out vec2 vUv; void main() { vec4 w = modelMatrix * vec4(position, 1.0); vP = w.xyz; vN = mat3(modelMatrix) * vec3(0.0, 1.0, 0.0); vUv = uv; gl_Position = projectionMatrix * viewMatrix * w; }",
    fragmentShader:
      HEAD +
      CURVE +
      ROOM +
      /* glsl */ `uniform sampler2D uMap; uniform float uShow; uniform vec3 cameraPosition; in vec3 vP, vN; in vec2 vUv; out vec4 color;
void main() {
  const vec2 HALF = vec2(${SCREEN[0]}, ${SCREEN[1]}); const float R = ${ROUND};
  vec2 q = abs(vUv * 2.0 - 1.0) * HALF - HALF + R; float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - R, a = clamp(0.5 - d / max(length(vec2(dFdx(d), dFdy(d))), 1e-5), 0.0, 1.0) * uShow;
  vec3 n = normalize(vN), v = normalize(cameraPosition - vP); float f = 0.04 + 0.96 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
  color = vec4(toScreen(neutral(texture(uMap, vUv).rgb + f * mirror(reflect(-v, n), 0.05))) + grain(gl_FragCoord.xy) / 255.0, 1.0) * a;
}`,
  });

// What it takes from the counter: how much of the room it hides from each place there, summed up once over its own shape (Lambert's sum over the outline one sees of it from that place). On the line it stands on that is everything: the thin
// dark trace by which one sees that it stands and does not float. A centimetre in front of it a third is left, and that melts away.
// The picture is finest where it stands: columns from the round corner outwards (both halves are the same), rows from that line to the front and to the back
const FOOT = { n: 48, x: 1.7, z: 1.7, from: 0.15 },
  TOUCH = [BODY.soft * (1 - Math.sin(LEAN * RAD)), BODY.half[1] - BODY.soft * (1 - Math.cos(LEAN * RAD))]; // the line it stands on: the lowest place of its round back edge (over its back, along it)
async function hidden() {
  const { n, x: wide, z: deep, from } = FOOT,
    { half, round, thick, soft } = BODY,
    [w, l] = half,
    [up, on] = [Math.sin(LEAN * RAD), Math.cos(LEAN * RAD)],
    flat = soft * (1 - Math.SQRT1_2),
    arc = (way, ...angles) => angles.map((a) => [way * (w - round + round * Math.sin(a * RAD)), l - round + round * Math.cos(a * RAD), way * Math.sin(a * RAD), Math.cos(a * RAD)]),
    // its outline, round only where it stands, and its edge from the back to the front
    outline = [...arc(1, 90, 60, 30, 0), ...arc(-1, 0, 30, 60, 90), [-w, -l, -1, 0], [w, -l, 1, 0]],
    edge = [[0, soft], [flat, flat], [soft, 0], [thick - soft, 0], [thick - flat, flat], [thick, soft]],
    m = outline.length,
    r = edge.length,
    P = [], // corners, counted from the line it stands on: along it, up, out in front of it
    F = [], // faces: which way they look, how far from there
    E = []; // edges: two corners, the two faces that meet there, which way round
  for (const [y, inset] of edge)
    for (const [x, z, a, b] of outline) {
      const h = y - TOUCH[0],
        k = z - b * inset - TOUCH[1];
      P.push([x - a * inset, h * up - k * on + 5e-4, h * on + k * up]);
    }
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    less = (a, b) => a.map((v, i) => v - b[i]),
    middle = P.reduce((s, p) => s.map((v, i) => v + p[i] / P.length), [0, 0, 0]),
    face = (...c) => {
      const [a, b, d] = c.map((i) => P[i]),
        q = cross(less(b, a), less(d, a)),
        out = dot(q, less(a, middle)) < 0 ? -1 : 1;
      return F.push([...q.map((v) => v * out), -dot(q, a) * out, c]) - 1;
    },
    at = (j, i) => j * m + ((i + m) % m),
    side = Array.from({ length: r - 1 }, (_, j) => outline.map((_, i) => face(at(j, i), at(j, i + 1), at(j + 1, i)))),
    back = face(0, 3, m - 1),
    front = face(at(r - 1, 0), at(r - 1, 3), at(r - 1, m - 1)),
    join = (a, b, f, g) => {
      const inside = less(F[f][4].map((i) => P[i]).reduce((s, p) => s.map((v, i) => v + p[i] / 3), [0, 0, 0]), P[a]);
      E.push([a, b, f, g, dot(cross(less(P[b], P[a]), inside), F[f]) > 0 ? 1 : -1]);
    };
  for (let j = 0; j < r; j++) for (let i = 0; i < m; i++) join(at(j, i), at(j, i + 1), j ? side[j - 1][i] : back, j < r - 1 ? side[j][i] : front);
  for (let j = 0; j < r - 1; j++) for (let i = 0; i < m; i++) join(at(j, i), at(j + 1, i), side[j][i], side[j][(i + m - 1) % m]);
  const px = new Uint8Array(n * n * 4),
    seen = new Uint8Array(F.length),
    [corners, planes, edges] = [Float64Array.from(P.flat()), Float64Array.from(F.flatMap((f) => f.slice(0, 4))), Int16Array.from(E.flat())]; // (plain rows of numbers: ten times as fast)
  for (let k = 0; k < n; k++) {
    if (k % 4 === 0) await turn();
    for (let i = 0; i < n; i++) {
      const v = (2 * k) / (n - 1) - 1,
        x = from + (i / (n - 1)) ** 2 * (wide - from),
        z = v * Math.abs(v) * deep;
      for (let f = 0; f < seen.length; f++) seen[f] = planes[4 * f] * x + planes[4 * f + 2] * z + planes[4 * f + 3] > 0 ? 1 : 0;
      let sum = 0;
      for (let e = 0; e < edges.length; e += 5) {
        const f = edges[e + 2];
        if (seen[f] === seen[edges[e + 3]]) continue; // not on the outline
        const a = 3 * edges[e],
          b = 3 * edges[e + 1],
          ax = corners[a] - x,
          ay = corners[a + 1],
          az = corners[a + 2] - z,
          bx = corners[b] - x,
          by = corners[b + 1],
          bz = corners[b + 2] - z,
          cx = ay * bz - az * by,
          cy = az * bx - ax * bz,
          cz = ax * by - ay * bx,
          long = Math.sqrt(cx * cx + cy * cy + cz * cz);
        sum += ((Math.atan2(long, ax * bx + ay * by + az * bz) * cy) / Math.max(long, 1e-9)) * (seen[f] ? edges[e + 4] : -edges[e + 4]);
      }
      const ends = Math.min(1, (6 * Math.min(n - 1 - i, k, n - 1 - k)) / n); // it runs out before the picture ends
      px[(k * n + i) * 4 + 3] = Math.round((255 * ends * Math.abs(sum)) / (2 * Math.PI));
    }
  }
  const map = new DataTexture(px, n, n);
  map.minFilter = map.magFilter = LinearFilter;
  map.needsUpdate = true;
  return map;
}
// The sun it does not hide here (that is the shadow picture's business), therefore a little less of it, and least at night: then most of the light in front of it comes from its own screen. Right at the foot nothing gets in, whatever shines
const footMaterial = (map, show) =>
  new RawShaderMaterial({
    glslVersion: GLSL3,
    uniforms: { uMap: { value: map }, uShow: show, uNight: U.uNight },
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    vertexShader: "in vec3 position; in vec2 uv; uniform mat4 projectionMatrix, viewMatrix, modelMatrix; out vec2 vAt; void main() { vAt = uv; gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(position, 1.0); }",
    fragmentShader: /* glsl */ `precision highp float; uniform sampler2D uMap; uniform float uShow, uNight; in vec2 vAt; out vec4 color;
float g(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))) - 0.5; }
void main() {
  const float N = ${FOOT.n.toFixed(1)}, FROM = ${FOOT.from.toFixed(3)};
  vec2 q = vec2(sqrt(max(abs(vAt.x) - FROM, 0.0) / (${FOOT.x.toFixed(3)} - FROM)), 0.5 + 0.5 * sign(vAt.y) * sqrt(abs(vAt.y) / ${FOOT.z.toFixed(3)}));
  float h = texture(uMap, (q * (N - 1.0) + 0.5) / N).a, a = h * mix(mix(0.75, 0.4, uNight), 0.96, smoothstep(0.3, 0.9, h)) * uShow;
  color = vec4(0.0, 0.0, 0.0, a > 0.003 ? a + g(gl_FragCoord.xy) / 255.0 : 0.0);
}`,
  });

// The little pictures of the list in the page (css/hero.css), as pictures for a canvas
const pictures = async () => {
  const one = async (id) => {
    const e = document.querySelector(`.rows .pic.${id}`),
      url = e && /url\(["']?(.+?)["']?\)/.exec(getComputedStyle(e).backgroundImage)?.[1];
    if (!url) return null;
    const im = new Image();
    im.src = url;
    await im.decode();
    return im;
  };
  const all = await Promise.all(IDS.map((id) => one(id).catch(() => null)));
  return Object.fromEntries(IDS.map((id, i) => [id, all[i]]).filter(([, im]) => im));
};

export class Telephone {
  // the one telephone of the page
  static of(page) {
    return (page.telephone ??= new Telephone(page));
  }
  constructor(page) {
    this.page = page;
    this.show = { value: 0 }; // how much of it is there, 0..1 (furniture.js)
    this.cv = Object.assign(document.createElement("canvas"), { width: SIZE[0], height: SIZE[1] });
    this.cv.getContext("2d", { willReadFrequently: true }); // kept in the computer's own memory: painted by the graphics card it would have to be fetched back from there, and that held the page for 0.15 s
    this.map = new CanvasTexture(this.cv);
    Object.assign(this.map, { flipY: false, colorSpace: SRGBColorSpace, generateMipmaps: true, minFilter: LinearMipmapLinearFilter, anisotropy: page.stage.anisotropy });
    this.light = [0, 0, 0];
    this.due = []; // what is still to do after painting: the page goes to the graphics card, its light is counted
    this.stale = true;
    this.frozen = false; // somebody looks at it: its page stays as it is
    // (the photo, too: found out of date only when the closing begins, the page would be painted in the middle of the flight, 0.07 s)
    for (const news of [page.onReading, page.onPhoto])
      news.add(() => {
        this.stale = true;
        this.later();
      });
  }
  // Once per arrangement of the shelf. Whoever comes second (closing, door) waits for the same
  build(world) {
    if (this.world === world) return this.making;
    this.world = world;
    return (this.making = (async () => {
      const { stage, furniture, shop } = this.page,
        g = new Group();
      this.body = new Mesh((this.shape ??= body()), thingMaterial({ show: this.show }));
      this.body.renderOrder = 7;
      const [w, l] = SCREEN,
        q = new BufferGeometry();
      q.setAttribute("position", new BufferAttribute(new Float32Array([-w, UP, l, w, UP, l, w, UP, -l, -w, UP, -l]), 3));
      q.setAttribute("uv", new BufferAttribute(new Float32Array([0, 1, 1, 1, 1, 0, 0, 0]), 2));
      q.setIndex([0, 1, 2, 0, 2, 3]);
      this.screen = new Mesh(q, screenMaterial(this.map, this.show));
      this.screen.renderOrder = 8;
      for (const m of [this.body, this.screen]) m.frustumCulled = false;
      g.add(this.body, this.screen);
      this.stand(g, shop.layout);
      const [x, z] = this.foot,
        // turned with it, a hair over the counter
        round = [[-1, 1], [1, 1], [1, -1], [-1, -1]].map(([a, b]) => [a * FOOT.x, b * FOOT.z]),
        [c, s] = [Math.cos(TURN * RAD), Math.sin(TURN * RAD)],
        f = new BufferGeometry();
      f.setAttribute("position", new BufferAttribute(new Float32Array(round.flatMap(([a, b]) => [x + a * c - b * s, shop.layout.floor + 0.004, z + a * s + b * c])), 3));
      f.setAttribute("uv", new BufferAttribute(new Float32Array(round.flat()), 2));
      f.setIndex([0, 1, 2, 0, 2, 3]);
      const foot = new Mesh(f, footMaterial((this.hides ??= await hidden()), this.show)),
        both = new Group();
      foot.renderOrder = 6.5; // after the counter, before the telephone
      foot.frustumCulled = false;
      both.add(foot, g);
      this.lean = g;
      this.pics ??= await pictures();
      await Promise.all(["600", "500"].map((n) => document.fonts.load(`${n} 24px "Mona Sans"`))).catch(() => {});
      await stage.gl.compileAsync(both, stage.camera, stage.scene);
      if (this.world !== world) return;
      this.group = both;
      both.visible = false;
      world.add(both);
      furniture.add("telephone", both, this.show, [0, 0.25]);
      this.shade();
      this.stale = true;
      if (/closing|door/.test(this.page.director.lead?.id)) this.fresh(true); // somebody was faster: he stands before it already
      else this.later();
    })().catch((e) => {
      this.world = null; // the next one who needs it tries again
      throw e;
    }));
  }
  // its place: just inside the left end of the shelf, its foot on the counter, its back against the upper rim of the price rail
  stand(g, L) {
    const b = LEAN * RAD,
      h = LONG / 2,
      down = BODY.soft * (Math.sin(b) + Math.cos(b) - 1), // its edge is round: with its corner on the counter it hung in the air by the breadth of two hairs, and one saw it
      rim = L.board.z + L.board.d / 2 + 0.045,
      z = rim + (0.07 - L.floor + down) * Math.tan(b);
    g.position.set(-L.board.w / 2 + (L.narrow ? 0.62 : 0.38), L.floor + h * Math.cos(b) - down, z - h * Math.sin(b));
    g.quaternion.setFromAxisAngle(new Vector3(0, 1, 0), -TURN * RAD).multiply(new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), (90 - LEAN) * RAD));
    g.updateMatrixWorld(true);
    const m = new Matrix4().copy(g.matrixWorld),
      [w, l] = SCREEN;
    const corners = (a, b, up) => [[-a, b], [a, b], [a, -b], [-a, -b]].map(([p, q]) => new Vector3(p, up, q).applyMatrix4(m)); // as one sees it from its lit side: lower left, lower right, upper right, upper left
    this.at = corners(w, l, UP).map((v) => v.toArray());
    this.sheet = corners(0.359, h, 0.04); // the whole telephone
    const on = new Vector3(0, ...TOUCH).applyMatrix4(m);
    this.foot = [on.x, on.z]; // the middle of the line it stands on
  }
  // it throws a shadow like everything else on the counter
  shade() {
    const s = this.page.shop.shade;
    if (!s || !this.group) return;
    // the shadow picture follows places and "visible": its place is that of the leaning part, whether it is there says the whole
    if (s.list.some(([, f]) => f === this.follow)) return;
    const { lean, group } = this;
    this.follow = { matrixWorld: lean.matrixWorld, updateMatrixWorld: () => lean.updateMatrixWorld(true), get visible() { return group.visible; } };
    s.add((this.sheetOf ??= back()), { follow: this.follow, side: DoubleSide });
  }
  // another step of quality: the shadow picture is another one, the materials are made anew
  redress() {
    if (!this.group) return;
    this.body.material = thingMaterial({ show: this.show });
    this.shade();
  }
  // its page: what the last reading found, in the words of the list. 20 to 40 ms: in quiet moments, one piece after the other, or at the latest in the first picture that needs it (fresh)
  later() {
    if (!this.group || this.waiting) return;
    this.waiting = true;
    this.page.quiet.add(() => {
      if (this.stale && !this.frozen && this.pics) this.paint();
      else if (this.due.length) this.due.shift()();
      this.waiting = this.due.length > 0;
      return this.waiting;
    });
  }
  fresh(now = false) {
    if (this.stale && (!this.frozen || now) && this.pics) this.paint();
    while (this.due.length) this.due.shift()();
  }
  paint() {
    this.stale = false;
    const { reader, stage, director } = this.page,
      { shelf } = director.places;
    const counts = reader.last ?? reader.count(),
      changed = newest(shelf);
    paint(this.cv, { counts, night: 0, scroll: 1, pics: this.pics, when: shelf.text, changed });
    this.said = { counts, when: shelf.text, changed: changed?.text ?? null, photo: changed?.photo ?? null }; // (what stands on it: for hold, and for the tests)
    this.due = [
      () => {
        this.map.needsUpdate = true;
        stage.gl.initTexture(this.map);
      },
      // the light it gives: the mean colour of its picture
      () => {
        const s = Object.assign(document.createElement("canvas"), { width: 8, height: 16 }),
          c = s.getContext("2d", { willReadFrequently: true });
        c.imageSmoothingQuality = "high";
        c.drawImage(this.cv, 0, 0, 8, 16);
        const px = c.getImageData(0, 0, 8, 16).data;
        this.light = [0, 1, 2].map((e) => {
          let sum = 0;
          for (let i = e; i < px.length; i += 4) sum += toLinear(px[i] / 255);
          return sum / (px.length / 4);
        });
      },
    ];
  }
  // somebody looks at it from now on (or no more): meanwhile its page stays as it is
  hold(on) {
    if (on) {
      const { shelf } = this.page.director.places;
      if (this.said && (newest(shelf)?.photo ?? null) !== this.said.photo) this.stale = true; // a photo can come out long after its reading
      this.fresh();
    }
    this.frozen = on;
    if (!on && this.stale) this.later();
  }
  // for "light.screen" of a look: strong 0..1
  lamp(strong = 1) {
    return strong > 0 && this.group ? { at: this.at, light: this.light.map((v) => v * strong) } : null;
  }
  renew() {
    this.map.needsUpdate = true;
  }
}
// The newest entry of "What changed", in the shape paint() wants: { text, photo, marks } (shelf.log.newest, changes.js; its code may not have come yet). Nothing there yet: nothing stands on the telephone
const newest = (shelf) => {
  if (shelf.log !== undefined) return shelf.log?.newest ?? null;
  const i = shelf.changes?.items?.[0]; // the draft's log, as long as changes.js has not come
  return i ? { text: i.li.querySelector("p")?.textContent ?? "", photo: i.cv } : null;
};
