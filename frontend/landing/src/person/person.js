// Somebody comes along behind the counter, slows down, looks at the shelf and stands there. The head is only ever drawn as a coarse mosaic.
// Needs three.js (handed in as an object with the names it uses, so that the page keeps a single copy and only what it needs of it) and two files: nguoi.bin, nguoi-vai (picture).
//
//   import { loadPerson, passage, tileOf } from "./person.js";
//   const who = await loadPerson({ Vector3, Mesh, ... }, { bin, cloth, curve, night, turn, sun, fine });
//       bin: address or ArrayBuffer; cloth: address or a texture (then TextureLoader is not needed)
//       lights: { lamp, level, dim }: { value } each, for a page in which the lamp can be out by night: how strongly it burns, the light of the dark room (r, g, b), the foot of the curve in there. Left out: it burns by night
//       curve: GLSL with neutralIn() and toScreen(), for a page whose materials write finished screen colours themselves (its renderer has no tone curve). Without it three's own curve is expected (test page)
//       sun: { glsl, uniforms }: GLSL with float sunThrough(vec3 p), 0..1: how much of the sun comes through the page's window to this place. His own numbers know only what he shades himself
//       behind: Vector2(x where the near wall ends, how much darker it is behind it 0..1)
//       fine: false: the coarse mesh as it is in the file (weak machines); otherwise every triangle becomes four, so that no outline has corners
//       night: { value: 0..1 }, the page's own number;  turn: async, called between two pieces of work (5 ms each), so that nothing stands still while he is put together
//   scene.add(who.group);                               // page units (100 mm), y up, stands behind the counter by itself
//   who.at(seconds);                                    // 0 .. who.duration; outside of that nobody is there. who.LOOK: the moment for a still picture
//   who.shade                                           // the soft shade on the back wall, a tiny picture: multiply the wall by it (GLSL: SHADE)
//   renderer.render(scene, camera);                     // the picture: a body without a head
//   who.mosaic(renderer, scene, camera, tile);          // right after it: the head as tiles of `tile` device pixels, on the grid of the picture (from: [x, y]: on one that begins there)
//
// Why there can never be a face: the mesh of the head hangs in a group of its own, outside the scene. It is drawn into one small picture only (4 x 4 samples per tile), and
// only the averages of that picture reach the screen. Whatever goes wrong in between, the head is taken out again (finally). If anything fails, a head is missing; a face cannot appear.

const mix = (a, b, k) => a + (b - a) * k,
  soft = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); },
  SAMPLES = 4,
  ROOM = [16, 18], // the most tiles a head ever meets (13 x 15 at 12 tiles a head): the small picture is made once, in this size
  NECK = -0.012, // the middle of the neck, seen from above (y, metres)
  SHADE_GOES = [102, 126]; // between these frames the shade on the wall fades out, while the person goes out

// For the material of the back wall: colour *= personShade(uShade, uShadeAt, place.xy, uNight);  uShade = who.shade.texture, uShadeAt = who.shade.at
export const SHADE =
  "float personShade(sampler2D t, vec4 at, vec2 p, float night) { vec2 u = clamp((p - at.xy) / at.zw, 0.0, 1.0); vec2 n = vec2(textureSize(t, 0)); vec4 s = texture2D(t, (u * (n - 1.0) + 0.5) / n) * 1.02; return mix(s.r, s.g, night); }";

function unpack(buffer) {
  const n = new DataView(buffer).getUint32(0, true),
    head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, n))),
    all = new Uint8Array(buffer, 4 + n);
  // whole numbers, column after column, as differences to the one before, low bytes and high bytes apart
  const read = ([at, rows, cols, bits, signed, delta], k = 1) => {
    const count = rows * cols,
      out = new Float32Array(count),
      full = 1 << bits,
      half = full >> 1;
    for (let c = 0; c < cols; c++)
      for (let r = 0, v = 0; r < rows; r++) {
        const i = at + c * rows + r,
          x = all[i] | (bits === 16 ? all[i + count] << 8 : 0);
        v = (delta ? v + x : x) & (full - 1);
        out[r * cols + c] = (signed && v >= half ? v - full : v) * k;
      }
    return out;
  };
  return { head, read };
}

// One step of Loop's rule: every triangle becomes four and the corners of the outline round off. Worked out once, in the calm shape; from then on every finer point is a fixed mixture of coarse ones.
// Points that lie on each other (the two sides of a seam) are one place: `place` says which. sharp: edges that stay edges (the hem of the apron)
// (rest: called again and again, so that the page can draw in between; all of it takes 25 ms)
async function finer(points, tri, uv, mean, sharp, rest) {
  const same = new Map(),
    place = new Uint16Array(points),
    first = [];
  for (let v = 0; v < points; v++) {
    if (v % 512 === 0) await rest();
    const k = `${mean[v * 3]} ${mean[v * 3 + 1]} ${mean[v * 3 + 2]}`;
    if (!same.has(k)) {
      same.set(k, first.length);
      first.push(v);
    }
    place[v] = same.get(k);
  }
  const m = first.length,
    edges = new Map(),
    name = (a, b) => Math.min(a, b) * 65536 + Math.max(a, b),
    turn = (a, b, c) => {
      const [A, B, C] = [a, b, c].map((q) => [0, 1, 2].map((e) => mean[first[q] * 3 + e])),
        u = B.map((q, e) => q - A[e]),
        w = C.map((q, e) => q - A[e]),
        n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]],
        l = Math.hypot(...n) || 1;
      return n.map((q) => q / l);
    };
  for (let t = 0; t < tri.length; t += 3) {
    if (t % 768 === 0) await rest();
    const q = [place[tri[t]], place[tri[t + 1]], place[tri[t + 2]]],
      n = sharp && turn(...q);
    for (let e = 0; e < 3; e++) {
      const a = q[e],
        b = q[(e + 1) % 3];
      if (a === b) continue;
      const k = name(a, b);
      if (!edges.has(k)) edges.set(k, { a, b, over: [], n: [], at: m + edges.size });
      const o = edges.get(k);
      o.over.push(q[(e + 2) % 3]);
      o.n.push(n);
    }
  }
  const round = Array.from({ length: m }, () => []),
    along = Array.from({ length: m }, () => []);
  await rest();
  for (const o of edges.values()) {
    o.hard = o.over.length !== 2 || (sharp && o.n[0][0] * o.n[1][0] + o.n[0][1] * o.n[1][1] + o.n[0][2] * o.n[1][2] < 0.4);
    round[o.a].push(o.b);
    round[o.b].push(o.a);
    if (o.hard) {
      along[o.a].push(o.b);
      along[o.b].push(o.a);
    }
  }
  // which coarse points make a finer one, and how much of each
  const start = [0],
    from = [],
    much = [],
    mixture = (list) => {
      for (const [q, w] of list) {
        from.push(first[q]);
        much.push(w);
      }
      start.push(from.length);
    };
  for (let q = 0; q < m; q++) {
    if (q % 512 === 0) await rest();
    const near = round[q],
      hard = along[q],
      k = near.length === 3 ? 3 / 16 : 3 / (8 * near.length);
    if (hard.length === 2) mixture([[q, 0.75], [hard[0], 0.125], [hard[1], 0.125]]);
    else if (hard.length || !near.length) mixture([[q, 1]]);
    else mixture([[q, 1 - near.length * k], ...near.map((r) => [r, k])]);
  }
  await rest();
  for (const o of edges.values())
    mixture(o.hard ? [[o.a, 0.5], [o.b, 0.5]] : [[o.a, 0.375], [o.b, 0.375], [o.over[0], 0.125], [o.over[1], 0.125]]);
  // the points of the picture on the cloth: the old ones and one on every edge of every piece of the pattern
  const where = [...place],
    spot = Array.from(uv),
    half = new Map(),
    middle = (a, b) => {
      const k = name(a, b);
      if (!half.has(k)) {
        half.set(k, where.length);
        where.push(place[a] === place[b] ? place[a] : edges.get(name(place[a], place[b])).at);
        spot.push((uv[a * 2] + uv[b * 2]) / 2, (uv[a * 2 + 1] + uv[b * 2 + 1]) / 2);
      }
      return half.get(k);
    },
    out = new Uint16Array(tri.length * 4);
  for (let t = 0, to = 0; t < tri.length; t += 3) {
    if (t % 768 === 0) await rest();
    const a = tri[t],
      b = tri[t + 1],
      c = tri[t + 2],
      ab = middle(a, b),
      bc = middle(b, c),
      ca = middle(c, a);
    for (const v of [a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca]) out[to++] = v;
  }
  const places = start.length - 1;
  await rest();
  return {
    points: where.length,
    tri: out,
    uv: Float32Array.from(spot),
    where: Uint16Array.from(where),
    start: Uint32Array.from(start),
    from: Uint16Array.from(from),
    much: Float32Array.from(much),
    ends: Uint16Array.from([...first.flatMap((v) => [v, v]), ...[...edges.values()].flatMap((o) => [first[o.a], first[o.b]])]), // between which two coarse points a finer one lies (an old one: twice itself)
    places,
    corner: Uint16Array.from(out, (v) => where[v]),
    P: new Float32Array(places * 3),
    N: new Float32Array(places * 3),
    L: new Float32Array(places * 3),
    pos: new Float32Array(points * 3), // the coarse points of this moment
    lit: new Float32Array(points * 3),
  };
}

// What he wears. A shopkeeper: a grey sweater, a T-shirt under it, a dark blue apron of canvas over it. Colours linear.
// hair: his own is near black, and as squares it was a woollen cap pulled down over the forehead; a little grey in it, and it is hair again
export const WEAR = { shirt: [0.34, 0.337, 0.325], apron: [0.041, 0.058, 0.084], tee: [0.45, 0.455, 0.44], hair: [0.105, 0.098, 0.092], skin: [0.6, 0.36, 0.26] };

// He has no legs: behind the shelf the apron goes on downwards, far below the counter, so that no view over the counter's edge finds its end.
// The apron is a sheet of its own, 5 mm over the sweater. Both are coarse, so for the question who is in front it comes 6 mm closer to the eye; its place in the picture stays
const VERTEX = `
attribute vec3 aLight, aColour; attribute float aKind; varying vec2 vUv; varying vec3 vLight, vColour, vN, vP; varying float vKind; // aLight: sky by day, lamp by night, sun without its window
void main() {
  vUv = uv; vLight = aLight; vColour = aColour; vKind = aKind; vec4 w = modelMatrix * vec4(position, 1.0); if (abs(aKind - 1.0) < 0.5) w.y -= 2.2 * max(0.0, 0.2 - w.y); vP = w.xyz; vN = mat3(modelMatrix) * normal; gl_Position = projectionMatrix * viewMatrix * w;
  if (abs(aKind - 1.0) < 0.5) { vec4 q = projectionMatrix * viewMatrix * vec4(w.xyz + normalize(cameraPosition - w.xyz) * 0.06, 1.0); gl_Position.z = q.z / q.w * gl_Position.w; }
}`;
// uCloth: measured on the fine cloth in Blender while he looks at the shelf, with folds, seams, ribs, hems. Red, green: how much more or less light of the sky, of the lamp it has than the coarse mesh knows (0.5 = the
// same). Blue: the sun as it lies on him, by the window's leave (1 = 1.6)
const FRAGMENT = `
uniform sampler2D uCloth; uniform float uNight, uLamp, uDim, uSide; uniform vec3 uLevel; uniform vec3 uTone[8], uRay; uniform vec2 uBehind; uniform float uStands; uniform vec4 uMelt;
varying vec2 vUv; varying vec3 vLight, vColour, vN, vP; varying float vKind;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y); }
// threads of several greys, -0.5..0.5; q: mm on the cloth, w: mm to a pixel. Never finer than about a pixel: there the next coarser ones take over, so nothing sparkles while he walks,
// and the coarser they are the weaker: from far away wool is one colour. (With their full strength they were the spots of a stone)
float threads(vec2 q, vec2 shape, float w) { float l = max(0.0, log2(w * 0.95)), k = fract(l), s = exp2(-floor(l)); q *= shape * s; return (mix(noise(q), noise(q * 0.5 + 7.3), k) - 0.5) * exp2(-l); }
WINDOW
void main() {
  vec3 n = normalize(vN), v = normalize(cameraPosition - vP), c = vColour, light = max(vLight, vec3(0.0)); int kind = int(vKind + 0.5); float shine = kind == 0 ? 0.050 : kind == 1 ? 0.014 : kind == 2 ? 0.035 : 0.075;
  if (kind < 2) {
    // (the folds stay on him as he walks, a little weaker. Where the sun meets which fold is known only for the moment he stands: on the way the sun takes the folds from what the sky does in them)
    const vec2 SOFT = vec2(0.035, 0.020); vec3 t = gl_FrontFacing ? texture2D(uCloth, vUv).rgb : vec3(0.30, 0.30, 0.0); // (inside a collar that stands off: even shade)
    // Wool drinks the sun: with the folds as sharp and as bright as they were measured the sleeve was satin. So most of every streak is what lies some 3 cm round it, the sun is weaker on it, and its folds are shallower. The canvas
    // of the apron keeps all of it as it was measured
    bool wool = kind == 0; float about = textureLod(uCloth, vUv, log2(float(textureSize(uCloth, 0).x)) - 4.5).b;
    vec2 f = mix(pow(t.rg * 2.0, vec2(0.85)), pow(t.rg * 2.0, vec2(wool ? 0.7 : 1.0, 1.0)), uStands);
    float sun = wool ? mix(light.z * 0.85 * pow(t.r * 2.0, 0.45), (0.3 * t.b + 0.7 * about) * 0.88, uStands) : mix(light.z * pow(t.r * 2.0, 0.7), t.b * 1.6, uStands);
    light = vec3(max((light.xy + SOFT) * f - SOFT, vec2(0.0)), sun);
    light.xy = max(light.xy, vec2(0.11, 0.045)); // no slit is ever black: wool gives itself light back
    vec2 q = vUv * uSide * 1000.0; float w = 0.7 * length(fwidth(q));
    c *= kind == 0 ? 1.0 + mix(0.26, 0.36, uStands) * threads(q, vec2(0.95, 0.60), w * mix(1.6, 1.0, uStands)) + 0.05 * (noise(q * vec2(0.17, 0.12)) - 0.5) : 1.0 + 0.45 * threads(q, vec2(1.3, 0.5), w) + 0.10 * (noise(q * 0.035) - 0.5);
  } else {
    // the ribs of the T-shirt's collar: vUv is where a point lies round the neck (m)
    if (kind == 2 && c.b > 0.35) { float a = atan(vUv.x, vUv.y + 0.01) * 76.0; c *= 1.0 - 0.14 * (1.0 + sin(a) * smoothstep(2.9, 1.3, fwidth(a))); }
    // skin gives itself and its folds light back; and no hole is ever blacker than an eighth of what lies open
    float own = 0.45 * min(1.0, 2.2 * c.g); light.xy = max(light.xy / (1.0 - own * (1.0 - min(light.xy, vec2(1.0)))), vec2(0.12, 0.05));
  }
  light.z *= uNight < 1.0 ? sunThrough(vP) : 0.0;
  // by night the strip lamp hangs in front of him over the shelf. With its full strength he was as bright as by day before a dark wall, cut out and stuck on; so it reaches him weaker, most of all his head and his back
  light.y *= 0.67 - 0.015 * (vP.y - 3.0) - 0.08 * n.x;
  light *= 1.0 - uBehind.y * (1.0 - smoothstep(uBehind.x - 0.5, uBehind.x + 3.2, vP.x)); // behind the near wall window and lamp are out of sight
  vec3 l = (light.x * uTone[kind] + light.z * uRay) * (1.0 - uNight) + light.y * uTone[4 + kind] * uLamp + light.x * uLevel * uNight * (1.0 - uLamp); float rim = pow(1.0 - abs(dot(n, v)), 4.0);
  vec3 o = c * l + l * rim * shine; // brushed cotton shines a little, most at the edge
  DONE
}`;
// The tiles: averages of screen colours, as software makes them. uMarks says which tiles belong to the head. uRoom: how many tiles the small picture has room for
const TILES = `
uniform sampler2D uSmall, uMarks; uniform vec2 uCells, uRoom; uniform vec3 uGround; varying vec2 vUv;
SCREEN
void main() {
  vec2 cell = floor(vUv * uCells); if (texture2D(uMarks, (cell + 0.5) / uRoom).r < 0.5) discard;
  vec3 s = vec3(0.0); for (int i = 0; i < ${SAMPLES}; i++) for (int j = 0; j < ${SAMPLES}; j++) s += screen(texture2D(uSmall, (cell + (vec2(float(i), float(j)) + 0.5) / ${SAMPLES}.0) / uRoom));
  gl_FragColor = vec4(s / ${SAMPLES * SAMPLES}.0, 1.0);
}`;
// a page with finished colours: only the average; where its picture lets the page shine through, the page colour (uGround)
const PLAIN_SCREEN = "vec3 screen(vec4 c) { return c.rgb + uGround * (1.0 - c.a); }";
// three.js: what lies in a target is still linear, so the same curve as the renderer's
const THREE_SCREEN = `vec3 screen(vec4 q) { vec3 c = q.rgb; float x = min(c.r, min(c.g, c.b)), o = x < 0.08 ? x - 6.25 * x * x : 0.04; c -= o; float p = max(c.r, max(c.g, c.b));
  if (p >= 0.76) { float d = 0.24, k = 1.0 - d * d / (p + d - 0.76); c *= k / p; c = mix(c, vec3(k), 1.0 - 1.0 / (0.15 * (p - k) + 1.0)); }
  c = clamp(c, 0.0, 1.0); return mix(c * 12.92, 1.055 * pow(max(c, 1e-6), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }`;
// the words three.js puts before a shader, for a material without its help (RawShaderMaterial: one program for the screen and for every target)
const RAW = {
  vertex: "precision highp float; precision highp int;\n#define attribute in\n#define varying out\nuniform mat4 projectionMatrix, viewMatrix, modelMatrix; uniform vec3 cameraPosition; in vec3 position, normal; in vec2 uv;\n",
  fragment: "precision highp float; precision highp int;\n#define varying in\n#define texture2D texture\n#define gl_FragColor colour_\nout vec4 colour_; uniform vec3 cameraPosition;\n",
};

export async function loadPerson(THREE, { bin, cloth, curve = "", night = { value: 0 }, lights = {}, turn = null, wear = WEAR, sun = null, behind = null, fine = true }) {
  let since = performance.now();
  const rest = async () => {
    if (!turn || performance.now() - since < 4) return;
    await turn();
    since = performance.now();
  };
  const [data, picture] = await Promise.all([
    typeof bin === "string" ? fetch(bin).then((r) => r.arrayBuffer()) : bin,
    typeof cloth === "string" ? new THREE.TextureLoader().loadAsync(cloth) : cloth,
  ]);
  since = performance.now();
  const { head, read } = unpack(data);
  picture.flipY = false;
  picture.anisotropy = 4;
  picture.generateMipmaps = true;
  picture.minFilter = THREE.LinearMipmapLinearFilter;
  picture.colorSpace = THREE.NoColorSpace;
  const F = head.frames,
    bones = head.bones.length,
    turns = read(head.turns, 1 / 32767),
    moves = read(head.moves, head.moves_k),
    way = read(head.way, head.way_k),
    LINEAR = (v) => (v / 255) * (v / 255),
    KINDS = { shirt: 0, apron: 1, skin: 2, head: 3 },
    colours = { ...head.cloth, ...wear };
  const uniforms = {
    uCloth: { value: picture },
    uNight: night,
    uLamp: lights.lamp ?? night,
    uLevel: lights.level ?? { value: new THREE.Vector3() },
    uDim: lights.dim ?? { value: 1 },
    uSide: { value: head.side },
    uTone: { value: Array.from({ length: 8 }, () => new THREE.Vector3(1, 1, 1)) },
    uRay: { value: new THREE.Vector3(...head.sun) }, // the colour of the sun
    uStands: { value: 1 }, // 1 while he stands and looks at the shelf
    uBehind: { value: behind ?? new THREE.Vector2(-99, 0) },
    uMelt: { value: new THREE.Vector4(0, 0, 0, 0) },
    ...sun?.uniforms,
  };
  // side by side in memory: one pass instead of ten
  const weave = (list) => {
      const K = list.length,
        n = K ? list[0].length : 0,
        out = new Float32Array(n * K);
      for (let q = 0; q < K; q++) for (let s = 0; s < n; s++) out[s * K + q] = list[q][s];
      return out;
    },
    all = async (list) => {
      const out = [];
      for (const h of list || []) {
        out.push(read(h));
        await rest();
      }
      const w = weave(out);
      await rest();
      return w;
    },
    part = new Float32Array(16);
  // His hair is a shell of its own on the head, the one colour near 0.055 in the file (the pupils are darker, everything else is lighter). Along its rim skin shines through, as with hair cut short at the sides:
  // with a hard straight rim it was a cap
  const hair = (c, tri) => {
    if (!wear?.hair) return c;
    const is = (v) => c[v * 3] > 0.03 && c[v * 3] < 0.09 && c[v * 3 + 2] > 0.03,
      sides = new Map(),
      all = [];
    for (let v = 0; v < c.length / 3; v++) if (is(v)) all.push(v);
    for (let t = 0; t < tri.length; t += 3)
      for (let e = 0; e < 3; e++) {
        const a = tri[t + e],
          b = tri[t + ((e + 1) % 3)],
          k = Math.min(a, b) * 65536 + Math.max(a, b);
        if (is(a) && is(b)) sides.set(k, (sides.get(k) || 0) + 1);
      }
    const rim = new Set([...sides].filter(([, n]) => n === 1).flatMap(([k]) => [Math.floor(k / 65536), k % 65536]));
    for (const v of all) c.set(rim.has(v) ? wear.hair.map((x, e) => mix(x, wear.skin[e], 0.5)) : wear.hair, v * 3);
    return c;
  };
  const pieces = [];
  for (const p of head.pieces) {
    const t = read(p.tri),
      tri = new Uint16Array(p.triangles * 3);
    for (let i = 0, first = 0; i < p.triangles; i++) {
      first += t[i * 3];
      tri[i * 3] = first;
      tri[i * 3 + 1] = first + t[i * 3 + 1];
      tri[i * 3 + 2] = first + t[i * 3 + 2];
    }
    const k = KINDS[p.name];
    uniforms.uTone.value[k].set(...p.tone[0]);
    uniforms.uTone.value[4 + k].set(...p.tone[1]);
    await rest();
    const q = { ...p, kind: k, tri, mean: read(p.mean, p.mean_k), bone: read(p.bone), share: read(p.share, 1 / 255), uv: p.uv && read(p.uv, 1 / 65535), tint: p.colour ? hair(read(p.colour).map(LINEAR), tri) : null };
    await rest();
    q.habits = await all(p.habits);
    q.kinds = (p.habits || []).length;
    q.amount = p.amount && read(p.amount, p.amount_k);
    q.light = read(p.light, p.light_k);
    q.changes = await all(p.changes);
    q.shifts = p.changes.length;
    q.changing = read(p.changing, p.changing_k);
    q.sun = p.sun && read(p.sun, p.sun_k);
    q.suns = await all(p.suns);
    q.rays = (p.suns || []).length;
    q.sunning = p.sunning && read(p.sunning, p.sunning_k);
    // Under the collar no skin may show: in front the neck is a little thinner there, at the nape, where the collars stand off as he bends, it has the colour of the T-shirt. uv: its places round the neck, for the ribs (z is up; the T-shirt is cut by
    // planes that lean forward: `high` is how far above the middle one a point lies)
    if (p.name === "skin") {
      q.uv = new Float32Array(p.points * 2);
      for (let v = 0; v < p.points; v++) {
        const [x, y, z] = [0, 1, 2].map((e) => q.mean[v * 3 + e]),
          high = (-0.34 * (y + 0.0309) + (z - 1.4672)) / 1.0562,
          shirt = q.tint[v * 3 + 2] > 0.42;
        q.uv.set([x, y], v * 2);
        if (!wear?.tee) continue;
        const nape = y > NECK + 0.02;
        if (!shirt && !nape && z > 1.2 && high < -0.002) q.mean.set([x * 0.84, NECK + (y - NECK) * 0.84], v * 3);
        if (shirt || (z > 1.2 && high < (nape ? -0.006 : -0.022))) q.tint.set(wear.tee, v * 3);
      }
    }
    await rest();
    if (fine && p.uv) q.finer = await finer(p.points, tri, q.uv, q.mean, p.name === "apron", rest);
    pieces.push(q);
    await rest();
  }

  // two meshes: everything one may see, and the head
  const material = (vertexShader, fragmentShader, more) =>
    curve
      ? new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: RAW.vertex + vertexShader, fragmentShader: RAW.fragment + curve + fragmentShader, ...more })
      : new THREE.ShaderMaterial({ vertexShader, fragmentShader: "precision highp float;\n" + fragmentShader, ...more });
  const skin = material(
    VERTEX,
    FRAGMENT.replace("WINDOW", () => sun?.glsl ?? "float sunThrough(vec3 p) { return 0.35; }").replace("DONE", curve ? "gl_FragColor = vec4(mix(toScreen(neutralIn(o, uDim)), uMelt.rgb, uMelt.a) + grain(gl_FragCoord.xy) / 255.0, 1.0);" : "gl_FragColor = vec4(o, 1.0);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n"),
    { uniforms, side: THREE.DoubleSide },
  );
  function build(list) {
    const size = (p) => (p.finer ?? p).points,
      n = list.reduce((s, p) => s + size(p), 0),
      g = new THREE.BufferGeometry(),
      a = {
        position: new Float32Array(n * 3),
        normal: new Float32Array(n * 3),
        uv: new Float32Array(n * 2),
        aLight: new Float32Array(n * 3),
        aColour: new Float32Array(n * 3),
        aKind: new Float32Array(n),
      },
      idx = new Uint16Array(list.reduce((s, p) => s + (p.finer ?? p).tri.length, 0));
    let at = 0,
      to = 0;
    for (const p of list) {
      const points = size(p),
        { uv, tri } = p.finer ?? p;
      p.pos = a.position.subarray(at * 3, (at + points) * 3);
      p.nor = a.normal.subarray(at * 3, (at + points) * 3);
      p.lit = a.aLight.subarray(at * 3, (at + points) * 3);
      if (uv) a.uv.set(uv, at * 2);
      a.aKind.fill(p.kind, at, at + points);
      if (p.tint) a.aColour.set(p.tint, at * 3);
      else for (let i = 0; i < points; i++) a.aColour.set(colours[p.name], (at + i) * 3);
      for (const i of tri) idx[to++] = at + i;
      at += points;
    }
    for (const [k, v] of Object.entries(a)) g.setAttribute(k, new THREE.BufferAttribute(v, v.length / n));
    for (const k of ["position", "normal", "aLight"]) g.attributes[k].setUsage(THREE.DynamicDrawUsage);
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 9, 0), 14);
    const mesh = new THREE.Mesh(g, skin);
    mesh.userData.list = list;
    return mesh;
  }
  const body = build(pieces.filter((p) => p.name !== "head"));
  await rest();
  const face = build(pieces.filter((p) => p.name === "head")),
    group = new THREE.Group(),
    apart = new THREE.Group(); // `apart` is never part of the page's scene
  group.add(body);
  apart.add(face);
  group.visible = false;

  const M = new Float32Array(bones * 12),
    shape = new Float32Array(Math.max(...pieces.map((p) => p.points)) * 3);
  // turn and place of every bone, between two frames
  function bonesAt(i, k) {
    const j = Math.min(F - 1, i + 1);
    for (let b = 0; b < bones; b++) {
      const a = (i * bones + b) * 4,
        c = (j * bones + b) * 4;
      let x = mix(turns[a], turns[c], k),
        y = mix(turns[a + 1], turns[c + 1], k),
        z = mix(turns[a + 2], turns[c + 2], k),
        w = mix(turns[a + 3], turns[c + 3], k);
      const l = 1 / Math.hypot(x, y, z, w);
      x *= l;
      y *= l;
      z *= l;
      w *= l;
      const d = (i * bones + b) * 3,
        e = (j * bones + b) * 3,
        o = b * 12;
      M[o] = 1 - 2 * (y * y + z * z);
      M[o + 1] = 2 * (x * y - w * z);
      M[o + 2] = 2 * (x * z + w * y);
      M[o + 3] = mix(moves[d], moves[e], k);
      M[o + 4] = 2 * (x * y + w * z);
      M[o + 5] = 1 - 2 * (x * x + z * z);
      M[o + 6] = 2 * (y * z - w * x);
      M[o + 7] = mix(moves[d + 1], moves[e + 1], k);
      M[o + 8] = 2 * (x * z - w * y);
      M[o + 9] = 2 * (y * z + w * x);
      M[o + 10] = 1 - 2 * (x * x + y * y);
      M[o + 11] = mix(moves[d + 2], moves[e + 2], k);
    }
  }
  function pose(p, i, k) {
    const n = p.points,
      j = Math.min(F - 1, i + 1),
      { mean, bone, share, nor, light } = p,
      pos = p.finer ? p.finer.pos : p.pos,
      lit = p.finer ? p.finer.lit : p.lit;
    let from = mean;
    if (p.kinds) {
      const K = p.kinds,
        h = p.habits;
      for (let q = 0; q < K; q++) part[q] = mix(p.amount[i * K + q], p.amount[j * K + q], k);
      for (let s = 0, o = 0, l = n * 3; s < l; s++) {
        let a = mean[s];
        for (let q = 0; q < K; q++) a += part[q] * h[o++];
        shape[s] = a;
      }
      from = shape;
    }
    // bones; metres with z up -> page units with y up
    for (let v = 0; v < n; v++) {
      const x = from[v * 3],
        y = from[v * 3 + 1],
        z = from[v * 3 + 2];
      let X = 0,
        Y = 0,
        Z = 0;
      for (let q = v * 4, e = q + 4; q < e; q++) {
        const w = share[q];
        if (!w) continue;
        const m = bone[q] * 12;
        X += w * (M[m] * x + M[m + 1] * y + M[m + 2] * z + M[m + 3]);
        Y += w * (M[m + 4] * x + M[m + 5] * y + M[m + 6] * z + M[m + 7]);
        Z += w * (M[m + 8] * x + M[m + 9] * y + M[m + 10] * z + M[m + 11]);
      }
      pos[v * 3] = X * 10;
      pos[v * 3 + 1] = Z * 10;
      pos[v * 3 + 2] = -Y * 10;
    }
    const K = p.shifts,
      h = p.changes;
    for (let q = 0; q < K; q++) part[q] = mix(p.changing[i * K + q], p.changing[j * K + q], k);
    for (let s = 0, o = 0, l = n * 2; s < l; s++) {
      let a = light[s];
      for (let q = 0; q < K; q++) a += part[q] * h[o++];
      lit[(s >> 1) * 3 + (s & 1)] = a > 0 ? a : 0; // (point by point: the picture of the fine cloth was held against that)
    }
    if (p.sun) {
      const K = p.rays,
        h = p.suns,
        { sun, sunning } = p;
      for (let q = 0; q < K; q++) part[q] = mix(sunning[i * K + q], sunning[j * K + q], k);
      for (let v = 0, o = 0; v < n; v++) {
        let a = sun[v];
        for (let q = 0; q < K; q++) a += part[q] * h[o++];
        lit[v * 3 + 2] = a > 0 ? a : 0;
      }
    }
    if (p.finer) return smooth(p);
    normalsOf(p.pos, p.tri, nor);
  }
  // the finer cloth of this moment: places, light, directions; then handed out to both sides of every seam
  function smooth({ finer: f, pos, nor, lit }) {
    const { P, N, L, start, from, much, ends, places, where, corner } = f,
      a = f.pos,
      b = f.lit;
    for (let q = 0, i = 0; q < places; q++) {
      let x = 0,
        y = 0,
        z = 0;
      for (const e = start[q + 1]; i < e; i++) {
        const w = much[i],
          o = from[i] * 3;
        x += w * a[o];
        y += w * a[o + 1];
        z += w * a[o + 2];
      }
      const o = q * 3,
        c = ends[q * 2] * 3,
        d = ends[q * 2 + 1] * 3;
      P[o] = x;
      P[o + 1] = y;
      P[o + 2] = z;
      // the light runs straight from one coarse point to the next: the picture of the fine cloth was held against exactly that
      L[o] = (b[c] + b[d]) / 2;
      L[o + 1] = (b[c + 1] + b[d + 1]) / 2;
      L[o + 2] = (b[c + 2] + b[d + 2]) / 2;
    }
    normalsOf(P, corner, N);
    for (let v = 0, o = 0; v < where.length; v++) {
      const q = where[v] * 3;
      for (let e = 0; e < 3; e++, o++) {
        pos[o] = P[q + e];
        nor[o] = N[q + e];
        lit[o] = L[q + e];
      }
    }
  }
  function normalsOf(pos, tri, nor) {
    nor.fill(0);
    for (let t = 0; t < tri.length; t += 3) {
      const a = tri[t] * 3,
        b = tri[t + 1] * 3,
        c = tri[t + 2] * 3,
        ux = pos[b] - pos[a],
        uy = pos[b + 1] - pos[a + 1],
        uz = pos[b + 2] - pos[a + 2],
        vx = pos[c] - pos[a],
        vy = pos[c + 1] - pos[a + 1],
        vz = pos[c + 2] - pos[a + 2],
        x = uy * vz - uz * vy,
        y = uz * vx - ux * vz,
        z = ux * vy - uy * vx;
      nor[a] += x;
      nor[a + 1] += y;
      nor[a + 2] += z;
      nor[b] += x;
      nor[b + 1] += y;
      nor[b + 2] += z;
      nor[c] += x;
      nor[c + 1] += y;
      nor[c + 2] += z;
    }
  }

  // the shade on the back wall: 27 x 24 numbers, soft enough for that
  const w = head.wall,
    cols = w ? w.x[2] : 1,
    rows = w ? w.y[2] : 1,
    middle = w && read(w.mean, w.mean_k),
    wall = w && w.habits.map((h) => read(h)),
    dark = w && read(w.amount, w.amount_k),
    dots = new Uint8Array(cols * rows * 4).fill(250),
    shade = {
      texture: new THREE.DataTexture(dots, cols, rows),
      at: w ? new THREE.Vector4(w.x[0], w.y[0], w.x[1] - w.x[0], w.y[1] - w.y[0]) : new THREE.Vector4(0, 0, 1, 1),
    };
  shade.texture.magFilter = shade.texture.minFilter = THREE.LinearFilter;
  shade.texture.needsUpdate = true;
  function shadeAt(i, k, less) {
    if (!w) return;
    const j = Math.min(F - 1, i + 1),
      K = wall.length;
    for (let n = 0; n < cols * rows; n++)
      for (let c = 0; c < 2; c++) {
        let v = middle[n * 2 + c];
        for (let q = 0; q < K; q++) v += mix(dark[i * K + q], dark[j * K + q], k) * wall[q][n * 2 + c];
        dots[n * 4 + c] = Math.round(Math.min(1.02, mix(v, 1, less)) * 250);
      }
    shade.texture.needsUpdate = true;
  }

  // Nobody stands like a post: while he looks he breathes, and his weight goes a little from one foot to the other. life: seconds by the clock of the room, how: 0..1
  const LIFTS = { spine: 0.3, chest: 0.8, hips: 0 };
  function stir(life, how) {
    const s = Math.sin(life * 1.75) * 0.5 + 0.5,
      lean = [0.0036 * Math.sin(life * 0.93) + 0.0016 * Math.sin(life * 2.1 + 1), 0.003 * Math.sin(life * 0.71 + 2)].map((v) => v * how);
    for (let b = 0; b < bones; b++) {
      const o = b * 12,
        name = head.bones[b],
        up = /^(thigh|shin)/.test(name) ? 0 : (LIFTS[name] ?? 1);
      for (let e = 0; e < 4; e++) {
        M[o + e] += lean[0] * M[o + 8 + e];
        M[o + 4 + e] += lean[1] * M[o + 8 + e];
      }
      M[o + 11] += 0.0034 * s * up * how;
      M[o + 7] -= 0.0024 * s * (name === "chest" ? 1 : 0.5 * up) * how;
    }
  }

  function at(seconds, life = 0, how = 0) {
    const f = seconds * head.fps,
      on = f >= 0 && f <= F - 1;
    group.visible = who.here = on;
    if (!on) {
      shadeAt(0, 0, 1);
      return false;
    }
    const i = Math.min(F - 2, Math.floor(f)),
      k = f - i,
      s = Math.min(1, Math.max(0, (f - SHADE_GOES[0]) / (SHADE_GOES[1] - SHADE_GOES[0])));
    shadeAt(i, k, Math.max(1 - Math.min(1, f / 6), s * s * (3 - 2 * s)));
    const round = (x) => Math.min(1, Math.max(0, x)) ** 2 * (3 - 2 * Math.min(1, Math.max(0, x)));
    uniforms.uStands.value = round((f + head.first - 92) / 8) * round((126 - f - head.first) / 8);
    bonesAt(i, k);
    if (how > 0) stir(life, how);
    for (const p of pieces) pose(p, i, k);
    for (const m of [body, face]) for (const a of ["position", "normal", "aLight"]) m.geometry.attributes[a].needsUpdate = true;
    group.position.set(mix(way[i * 3], way[i * 3 + 3], k), head.floor, mix(way[i * 3 + 1], way[i * 3 + 4], k));
    group.rotation.y = -Math.PI / 2 - mix(way[i * 3 + 2], way[i * 3 + 5], k) / 10;
    group.updateMatrixWorld(true);
    return true;
  }

  // ---- the mosaic ----
  // one small picture, large enough for every head there will be, and one for the marks; made once
  const NEAR = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter },
    room = [...ROOM],
    target = () => new THREE.WebGLRenderTarget(room[0] * SAMPLES, room[1] * SAMPLES, { ...(curve ? {} : { type: THREE.HalfFloatType }), ...NEAR });
  let small = target(),
    marks = new THREE.DataTexture(new Uint8Array(room[0] * room[1] * 4), ...room);
  const V = new THREE.Vector4(),
    size = new THREE.Vector2(),
    P = new THREE.Matrix4(),
    keep = new THREE.Matrix4(),
    keepBack = new THREE.Matrix4(),
    crop = new THREE.Matrix4();
  const u = {
      uSmall: { value: small.texture },
      uMarks: { value: marks },
      uCells: { value: new THREE.Vector2() },
      uRoom: { value: new THREE.Vector2(...room) },
      uGround: { value: new THREE.Vector3(1, 1, 1) },
      uAt: { value: new THREE.Vector4() },
    },
    sheet = new THREE.Mesh(
      new THREE.PlaneGeometry(2, 2),
      material(
        "uniform vec4 uAt; varying vec2 vUv; void main() { vUv = position.xy * 0.5 + 0.5; gl_Position = vec4(mix(uAt.xy, uAt.zw, vUv), 0.0, 1.0); }",
        TILES.replace("SCREEN", curve ? PLAIN_SCREEN : THREE_SCREEN),
        { depthTest: false, depthWrite: false, toneMapped: false, uniforms: u },
      ),
    ),
    over = new THREE.Scene(),
    flat = new THREE.Camera(),
    cells = { x: 0, y: 0, w: 0, h: 0, on: null }; // the tiles of the last picture; tile, from: its grid
  sheet.frustumCulled = false;
  over.add(sheet);
  // Which tiles does the head touch? Worked out here, from the points themselves: every tile that the box round a triangle meets. No pixel decides, so none can be missed.
  // from: where the grid begins (pixels from the upper left)
  const xy = new Float32Array(face.userData.list[0].points * 2);
  function region(camera, W, H, tile, from = [0, 0]) {
    P.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(group.matrixWorld);
    const p = face.userData.list[0],
      n = p.points,
      { tri, pos } = p,
      { min, max, floor } = Math;
    let x0 = 1e9,
      y0 = 1e9,
      x1 = -1e9,
      y1 = -1e9;
    for (let i = 0; i < n; i++) {
      V.set(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2], 1).applyMatrix4(P);
      const x = ((V.x / V.w) * 0.5 + 0.5) * W - from[0],
        y = (0.5 - (V.y / V.w) * 0.5) * H - from[1];
      xy[i * 2] = x;
      xy[i * 2 + 1] = y;
      x0 = min(x0, x);
      x1 = max(x1, x);
      y0 = min(y0, y);
      y1 = max(y1, y);
    }
    cells.x = floor((x0 - 1) / tile);
    cells.y = floor((y0 - 1) / tile);
    cells.w = floor((x1 + 1) / tile) - cells.x + 1;
    cells.h = floor((y1 + 1) / tile) - cells.y + 1;
    const on = (cells.on = new Uint8Array(cells.w * cells.h));
    for (let t = 0; t < tri.length; t += 3) {
      const a = tri[t] * 2,
        b = tri[t + 1] * 2,
        c = tri[t + 2] * 2,
        u0 = floor((min(xy[a], xy[b], xy[c]) - 0.75) / tile) - cells.x,
        u1 = floor((max(xy[a], xy[b], xy[c]) + 0.75) / tile) - cells.x,
        v0 = floor((min(xy[a + 1], xy[b + 1], xy[c + 1]) - 0.75) / tile) - cells.y,
        v1 = floor((max(xy[a + 1], xy[b + 1], xy[c + 1]) + 0.75) / tile) - cells.y;
      for (let v = v0; v <= v1; v++) for (let k = u0; k <= u1; k++) on[v * cells.w + k] = 1;
    }
    cells.tile = tile;
    cells.from = from;
    return x1 >= -from[0] && x0 <= W - from[0] && y1 >= -from[1] && y0 <= H - from[1];
  }
  let foreign = false;
  // a head larger than ever seen (a tile rounded down in a tiny window): more room, once
  function widen(w, h) {
    room[0] = Math.max(room[0], w);
    room[1] = Math.max(room[1], h);
    if (!foreign) {
      small.dispose();
      marks.dispose();
    }
    foreign = false; // (after lost graphics the old ones belong to nobody any more: giving them back is a message in the console)
    small = target();
    marks = new THREE.DataTexture(new Uint8Array(room[0] * room[1] * 4), ...room);
    u.uSmall.value = small.texture;
    u.uMarks.value = marks;
    u.uRoom.value.set(...room);
  }
  // Call it right after the picture was drawn to the screen. Draws the scene once more, very small, with the head in it, then the tiles over the picture.
  // ground: the page colour [r, g, b] 0..1, where the picture lets the page shine through. unseen: a rehearsal, everything is drawn, but not one tile is shown
  // part(x, y, w, h): called before the small drawing with the piece of the window it shows (0..1, from the lower left) for one pixel of it (w, h), for materials that look something up by the place in the window
  function mosaic(renderer, scene, camera, tile, { ground = null, unseen = false, part = null, from = [0, 0] } = {}) {
    if (!who.here && !unseen) return false;
    renderer.getDrawingBufferSize(size);
    const { x: W, y: H } = size;
    if (!region(camera, W, H, tile, from) && !unseen) return false;
    const { x, y, w, h, on } = cells;
    if (w > room[0] || h > room[1]) {
      if (unseen) return false;
      widen(w, h);
    }
    const dots = marks.image.data;
    dots.fill(0);
    let any = unseen;
    // rows from below, as the picture counts them
    if (!unseen) for (let v = 0; v < h; v++) for (let k = 0; k < w; k++) if (on[v * w + k]) any = dots[((h - 1 - v) * room[0] + k) * 4] = 255;
    if (!any) return false;
    marks.needsUpdate = true;
    const auto = renderer.autoClear,
      [ox, oy] = from,
      a = u.uAt.value.set(((x * tile + ox) / W) * 2 - 1, 1 - (((y + h) * tile + oy) / H) * 2, (((x + w) * tile + ox) / W) * 2 - 1, 1 - ((y * tile + oy) / H) * 2),
      seen = group.visible;
    if (ground) u.uGround.value.set(...ground);
    keep.copy(camera.projectionMatrix);
    keepBack.copy(camera.projectionMatrixInverse);
    // the same camera, only this piece of the picture; works with any camera
    crop.set(2 / (a.z - a.x), 0, 0, -(a.z + a.x) / (a.z - a.x), 0, 2 / (a.w - a.y), 0, -(a.w + a.y) / (a.w - a.y), 0, 0, 1, 0, 0, 0, 0, 1);
    try {
      camera.projectionMatrix.premultiply(crop);
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
      group.visible = true;
      group.add(face);
      small.viewport.set(0, 0, w * SAMPLES, h * SAMPLES);
      part?.(a.x * 0.5 + 0.5, a.y * 0.5 + 0.5, (a.z - a.x) / 2 / (w * SAMPLES), (a.w - a.y) / 2 / (h * SAMPLES));
      renderer.setRenderTarget(small);
      renderer.autoClear = true;
      renderer.render(scene, camera);
    } finally {
      // whatever has happened: out of the scene again
      apart.add(face);
      group.visible = seen;
      renderer.setRenderTarget(null);
      camera.projectionMatrix.copy(keep);
      camera.projectionMatrixInverse.copy(keepBack);
      renderer.autoClear = auto;
    }
    u.uCells.value.set(w, h);
    renderer.autoClear = false;
    renderer.render(over, flat);
    renderer.autoClear = auto;
    return true;
  }
  const who = {
    group,
    at,
    mosaic,
    night,
    shade,
    here: false,
    duration: (F - 1) / head.fps,
    LOOK: head.look,
    region,
    cells,
    room,
    parts: { body, face },
    melt: uniforms.uMelt.value, // r, g, b, how far (0..1): his colour goes over into this one. Only for a rest of him that is seen through holes
    // the programs, translated beside the page
    compile: (renderer, camera) => Promise.all([renderer.compileAsync(group, camera), renderer.compileAsync(over, flat)]),
    // the graphics were lost and are back: three.js brings its things to the card again, what the old card held is only forgotten
    renew() {
      foreign = true;
    },
    dispose() {
      for (const m of [body, face, sheet]) {
        m.geometry.dispose();
        m.material.dispose();
      }
      picture.dispose();
      shade.texture.dispose();
      marks.dispose();
      small.dispose();
    },
  };
  return who;
}

// When somebody comes, and that he stays. Call it in every frame of the page.
//   const walk = passage(who);
//   walk(now, { here, there, rest, still })   here: this place of the page is on, its cross-fade over (or he is in the picture anyway);  there: whoever comes here finds him standing there: he does not walk in;
//                                      rest: the page stands still (only asked for the start);  still: less movement wanted, or a weak machine: then the one still picture
//   -> true: another picture, draw it;  "wait": nothing to draw yet, but call me again (a page that sleeps when nothing moves must not fall asleep now, or he never comes);  false: nothing
// He comes in, slows down, looks at the shelf and breathes, slower and slower (STANDS); then the picture stands still with him in it for as long as somebody reads: nothing is drawn any more.
// He never leaves: the visitor's view leaves him. Not here: nobody is in the picture, and the next time he comes in again, or stands there. A hidden tab stops the clock.
const STANDS = 3.2; // s from the moment he has slowed down until nothing of him moves any more
export function passage(who, { wait = 0.8 } = {}) {
  const { LOOK } = who;
  let t = -wait,
    last = 0,
    pace = 1,
    life = 0,
    stood = 0, // s: how long he has been looking at the shelf
    state = "before";
  const walk = (now, { here, there = false, rest = true, still = false }) => {
    const step = last ? Math.min(0.1, (now - last) / 1000) : 0;
    last = now;
    if (!here || (state === "still" && !still)) {
      // (still no longer: movement is wanted again, from the beginning)
      const was = who.here;
      [state, t, pace, stood] = ["before", -wait, 1, 0];
      if (was) who.at(-1);
      return was;
    }
    if (still || (there && state === "before")) {
      if (state === "still") return false;
      state = still ? "still" : "stands";
      who.at((t = LOOK));
      return true;
    }
    if (state === "stands") return false;
    if (state === "before" && !rest) return "wait";
    state = "comes";
    const looks = Math.exp(-(((t - LOOK) / 0.42) ** 4)), // 1 while he stands there
      calm = 1 - soft(stood / STANDS), // 1 .. 0: breath and glance become slower and slower
      goal = t > 0 ? Math.min(1 - 0.9 * looks, Math.max(0, LOOK - t) / 0.6) * calm : 1;
    pace += (goal - pace) * (1 - Math.exp(-step / 0.09));
    t += step * pace;
    if (looks > 0.5) stood += step;
    life += step * calm;
    if (t < 0) return "wait";
    if (stood >= STANDS && Math.abs(pace) < 0.02) state = "stands";
    who.at(t, life, looks);
    return true;
  };
  // before | comes | stands | still;  at: how many seconds of his way are over
  Object.defineProperties(walk, { state: { get: () => state }, at: { get: () => t } });
  return walk;
}

// How many device pixels a tile has: about 12 tiles for a head, 13 or 14 rows on the grid. pixels: how many device pixels are 100 mm at the person's distance. Ask it for every picture: a page may draw
// coarser while something moves and finer at rest
export const tileOf = (pixels) => Math.max(3, Math.round((2.52 * pixels) / 12));
