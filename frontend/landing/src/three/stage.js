// The picture: renderer, the view (where we look from), the loop that only runs while something moves, the quality that follows the machine, and the finished picture at rest.
// For the places: over (drawings on top after every picture), show (another scene instead of the shop), picture (a finished picture from anywhere into a target of its own), layer (an element over the picture).
import * as THREE from "three";
import { U } from "./light.js";

const RAD = Math.PI / 180;
// A view: target t, angle to the side (yaw) and from above (pitch), lens (fov), size s in pixels per 100 mm at the target, and where the target sits in the window (cx, cy, pixels).
// Between two views the size and the distance change evenly, each on its own; the lens follows from both, so nothing swells or shrinks on the way.
export const blendViews = (a, b, k) => {
  if (k <= 0) return a;
  if (k >= 1) return b;
  const m = (x, y) => x + (y - x) * k,
    even = (x, y) => Math.exp(m(Math.log(x), Math.log(y))),
    far = (v) => 1 / (v.s * Math.tan(v.fov * RAD * 0.5)),
    s = even(a.s, b.s);
  return {
    t: a.t.map((v, i) => m(v, b.t[i])),
    yaw: m(a.yaw, b.yaw),
    pitch: m(a.pitch, b.pitch),
    fov: (2 * Math.atan(1 / (even(far(a), far(b)) * s))) / RAD,
    s,
    cx: m(a.cx, b.cx),
    cy: m(a.cy, b.cy),
  };
};
// One rectangle over the whole picture with a shader of its own: { s: scene, m: material }. Draw it with stage.eye.
const FULL = "in vec3 position; out vec2 vUv; void main() { vUv = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }";
export const flat = (fragmentShader, uniforms, more = {}) => {
  const m = new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    uniforms,
    depthTest: false,
    depthWrite: false,
    transparent: true,
    vertexShader: FULL,
    fragmentShader,
    ...more,
  });
  const s = new THREE.Scene(),
    q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m);
  q.frustumCulled = false;
  s.add(q);
  return { s, m };
};
const spot = (i, b) => {
  let f = 1,
    r = 0;
  while (i > 0) {
    f /= b;
    r += f * (i % b);
    i = Math.floor(i / b);
  }
  return r;
};
const COPY = "precision highp float; uniform sampler2D uTex; in vec2 vUv; out vec4 color; void main() { color = textureLod(uTex, vUv, 0.0); }";
const OUT = `precision highp float; uniform sampler2D uTex; in vec2 vUv; out vec4 color; float g(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))) - 0.5; }
void main() { vec4 c = textureLod(uTex, vUv, 0.0); c.rgb += g(gl_FragCoord.xy) * smoothstep(0.0, 0.02, c.a) / 255.0; color = c; }`;
// the same, moved up by a share of the height: a picture that leaves with the page. Or one that is pushed into: uAt.xy the point round which it grows (pixels from the upper left), z how much larger, w how far
// it is turned; uClear: left of its first number nothing of the old picture is seen, right of the second all of it (the words stand there, on the plain page)
const PAST = `precision highp float; uniform sampler2D uTex; uniform float uShift; uniform vec2 uSize, uClear; uniform vec4 uAt; in vec2 vUv; out vec4 color;
void main() {
  vec2 p = vec2(vUv.x, 1.0 - vUv.y) * uSize, d = (p - uAt.xy) / uAt.z; float c = cos(uAt.w), s = sin(uAt.w);
  vec2 q = (uAt.xy + vec2(d.x * c + d.y * s, d.y * c - d.x * s)) / uSize; q.y = 1.0 - q.y - uShift;
  if (uAt.z > 1.0) q = clamp(q, vec2(0.0), vec2(1.0)); // a corner of the turned picture would show the plain page: its edge goes on instead
  color = any(lessThan(q, vec2(0.0))) || any(greaterThan(q, vec2(1.0))) ? vec4(0.0) : textureLod(uTex, q, 0.0) * (uClear.y > uClear.x ? smoothstep(uClear.x, uClear.y, p.x) : 1.0);
}`;
// blendAlpha of the new one, the rest of the old one
const SHARE = { blending: THREE.CustomBlending, blendSrc: THREE.ConstantAlphaFactor, blendDst: THREE.OneMinusConstantAlphaFactor, blendEquation: THREE.AddEquation };
const NEAR = { generateMipmaps: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };
// What a finished picture is averaged in: one of the shifted pictures (with soft edges), and the sum
const averager = (w, h) => {
  const one = new THREE.WebGLRenderTarget(w, h, { samples: 4, ...NEAR }),
    sum = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, depthBuffer: false, ...NEAR });
  return {
    w,
    h,
    one,
    sum,
    dispose() {
      one.dispose();
      sum.dispose();
    },
  };
};

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.holder = canvas.parentElement;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(20, 1, 1, 600);
    this.eye = new THREE.Camera();
    this.gl = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, stencil: false, powerPreference: "high-performance" });
    this.gl.toneMapping = THREE.NoToneMapping;
    this.gl.debug.checkShaderErrors = !!window.__check;
    this.gl.info.autoReset = false;
    const ctx = this.gl.getContext(),
      info = ctx.getExtension("WEBGL_debug_renderer_info");
    this.card = info ? String(ctx.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "";
    this.weak = /swiftshader|llvmpipe|software|basic render/i.test(this.card);
    this.w = this.h = 1;
    this.asleep = true;
    this.last = 0;
    this.draw = true;
    this.frame = null;
    this.slow = 0;
    this.fast = 0;
    this.lost = false;
    this.fade = null;
    this.done = 0;
    this.passes = []; // before a picture of the shop: the light (shop.js, Lights)
    this.over = []; // after every picture, also after each of the shifted ones at rest: f(gl, stage) draws on top of it, on the same canvas (lens, mosaic)
    this.other = null; // another scene in place of the shop (show)
    this.most = this.sharp = Math.max(window.devicePixelRatio || 1, 1);
    this.rests = 16;
    this.ratio = this.most;
    this.tick = this.tick.bind(this);
    // A browser may take the graphics away for a while (another program, a driver, a sleeping laptop). The page shows its still picture until it is back.
    canvas.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      this.lost = true;
      this.asleep = true;
      this.broke?.("lost");
      this.onLost?.();
    });
    canvas.addEventListener("webglcontextrestored", () => {
      this.lost = false;
      this.pair = this.old = this.fade = null;
      /* never dispose of what belonged to the old context: the browser complains */ this.back?.();
      if (this.ready) {
        this.draw = true;
        this.onBack?.();
        this.wake();
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) this.wake();
    });
    this.copy = flat(COPY, { uTex: { value: null } }, SHARE);
    this.out = flat(OUT, { uTex: { value: null } }, { blending: THREE.NoBlending });
    this.past = flat(
      PAST,
      { uTex: { value: null }, uShift: { value: 0 }, uSize: { value: new THREE.Vector2(1, 1) }, uClear: { value: new THREE.Vector2() }, uAt: { value: new THREE.Vector4(0, 0, 1, 0) } },
      SHARE,
    );
  }
  get anisotropy() {
    return Math.min(this.weak ? 1 : 8, this.gl.capabilities.getMaxAnisotropy());
  }
  resize(w, h) {
    if (w === this.w && h === this.h && this.set === this.ratio) return;
    this.fade = null;
    this.w = w;
    this.h = h;
    this.set = this.ratio;
    this.gl.setPixelRatio(this.ratio);
    this.gl.setSize(w, h, false);
    const b = this.gl.getDrawingBufferSize(new THREE.Vector2());
    U.uView.value.set(b.x, b.y, this.ratio, U.uView.value.w);
    this.done = 0;
  }
  look(v, jx = 0, jy = 0) {
    this.view = v;
    const c = this.camera,
      y = v.yaw * RAD,
      p = v.pitch * RAD,
      dist = this.h / 2 / (v.s * Math.tan(v.fov * RAD * 0.5));
    c.fov = v.fov;
    c.aspect = this.w / this.h;
    c.near = Math.max(0.5, dist - 60);
    c.far = dist + 90;
    c.position.set(v.t[0] + dist * Math.sin(y) * Math.cos(p), v.t[1] + dist * Math.sin(p), v.t[2] + dist * Math.cos(y) * Math.cos(p));
    c.up.set(0, 1, 0);
    c.lookAt(...v.t);
    c.updateProjectionMatrix();
    c.projectionMatrix.elements[8] = -((v.cx / this.w) * 2 - 1) + (jx * 2) / (this.w * this.ratio);
    c.projectionMatrix.elements[9] = (v.cy / this.h) * 2 - 1 + (jy * 2) / (this.h * this.ratio);
    c.projectionMatrixInverse.copy(c.projectionMatrix).invert();
    c.updateMatrixWorld();
  }
  // Another scene instead of the shop (the kitchen of How it works); null: the shop. It is seen with the same view, gets no light from the shop, and is averaged at rest like every other picture. Returns whether that is new
  show(scene) {
    if ((scene ?? null) === this.other) return false;
    this.other = scene ?? null;
    return true;
  }
  // An element of a place over the picture (under the words). A canvas in here gets a mask on phones (css/phone.css): give it the class "plain" if it wants none
  layer(tag, cls = "") {
    const e = tag === "svg" ? document.createElementNS("http://www.w3.org/2000/svg", "svg") : document.createElement(tag);
    if (cls) e.setAttribute("class", cls);
    e.setAttribute("aria-hidden", "true");
    this.holder.append(e);
    return e;
  }
  // World point to window pixels, and back to a ray.
  project(v, out = {}) {
    P.copy(v).project(this.camera);
    out.x = (P.x * 0.5 + 0.5) * this.w;
    out.y = (0.5 - P.y * 0.5) * this.h;
    return out;
  }
  ray(x, y) {
    P.set((x / this.w) * 2 - 1, 1 - (y / this.h) * 2, 0.5).unproject(this.camera);
    return { o: this.camera.position.clone(), d: P.clone().sub(this.camera.position).normalize() };
  }
  // Lets the graphics card translate all shaders side by side, without holding the page. Only what the first picture needs;
  // the rest of the story ("late") is translated in a quiet moment. If the graphics are taken away meanwhile, it waits and starts again.
  async prepare(more = []) {
    const after = (ms, v) => new Promise((ok) => setTimeout(ok, ms, v));
    for (let turn = 0; turn < 4; turn++) {
      if (this.lost) {
        if (
          (await Promise.race([
            new Promise((ok) => {
              this.back = ok;
            }),
            after(20000, "gone"),
          ])) === "gone"
        )
          throw new Error("the graphics did not come back");
      }
      const all = [[this.scene, this.camera], ...more, [this.copy.s, this.eye], [this.out.s, this.eye]].map(([s, c]) => this.gl.compileAsync(s, c)),
        how = await Promise.race([
          Promise.all(all).then(() => "ready"),
          new Promise((ok) => {
            this.broke = ok;
          }),
          after(20000, "slow"),
        ]);
      if (how !== "lost" && !this.lost) return how;
    }
    throw new Error("the graphics were lost again and again");
  }
  // Light first (the room, the shadow, the cache), then the picture, then what a place draws over it.
  render() {
    if (this.lost) return;
    const { gl } = this;
    gl.info.reset();
    if (!this.other) for (const f of this.passes) f(gl);
    gl.setRenderTarget(null);
    gl.render(this.other || this.scene, this.camera);
    for (const f of this.over) f(gl, this);
    if (this.fade) this.fading();
  }

  // A cross-fade: the picture as it is at this moment (with a fade that may still run) goes while the new one comes, both on the plain page. ride: the old picture leaves with the page as it is scrolled (moved: by how many pixels).
  // push: { at: [x, y], zoom, turn (radians), ms, from, to, clear: [x0, x1] }: first one goes into the old picture, round this point (page pixels), for ms; it fades only between these two shares of the time
  melt(time = 180, ride = false, push = null) {
    if (!this.ready || this.lost || this.weak) return;
    const { gl } = this,
      b = gl.getDrawingBufferSize(new THREE.Vector2());
    this.render();
    let t = this.old;
    if (!t || t.image.width !== b.x || t.image.height !== b.y) {
      t?.dispose();
      t = this.old = new THREE.FramebufferTexture(b.x, b.y);
      t.minFilter = t.magFilter = THREE.LinearFilter; // it may be pushed into
    }
    gl.copyFramebufferToTexture(t);
    this.fade = { time, t: 0, ride, moved: 0, push };
    this.draw = true;
    this.wake();
  }
  // the old picture over the new one, exactly its share of it
  fading() {
    const { fade: f, gl } = this,
      u = this.past.m.uniforms,
      ease = (k) => ((k = Math.min(1, Math.max(0, k))), k * k * (3 - 2 * k)),
      { at, zoom, turn, ms, from = 0, to = 1, clear = [0, 0] } = f.push ?? { at: [0, 0], zoom: 1, turn: 0, ms: 1 },
      in_ = ease(f.t / ms);
    u.uTex.value = this.old;
    u.uShift.value = f.ride ? f.moved / this.h : 0;
    u.uSize.value.set(this.w, this.h);
    u.uAt.value.set(...at, Math.exp(Math.log(zoom) * in_), turn * in_);
    u.uClear.value.set(...clear);
    this.past.m.blendAlpha = 1 - ease((f.t / f.time - from) / (to - from));
    const auto = gl.autoClear;
    gl.autoClear = false;
    gl.render(this.past.s, this.eye);
    gl.autoClear = auto;
  }

  wake() {
    clearTimeout(this.later);
    if (this.asleep && !this.lost && this.ready) {
      this.asleep = false;
      this.last = 0;
      cancelAnimationFrame(this.frame);
      this.frame = requestAnimationFrame(this.tick);
    }
  }
  // The loop runs while something changes; the picture is only drawn again when it is really another picture ("draw").
  tick(now) {
    if (this.lost || document.hidden) {
      this.asleep = true;
      return;
    }
    const gap = this.last ? now - this.last : 16;
    this.last = now;
    const more = this.onFrame(Math.max(0, Math.min(gap, 50)) / 1000, now),
      light = this.onLight?.() || false;
    const f = this.fade;
    if (f && (f.t += gap) >= f.time) this.fade = null;
    if (f) this.draw = true;
    if (this.draw || light) {
      this.draw = false;
      this.done = 0;
      this.resize(this.w, this.h);
      this.look(this.view);
      this.onBegin?.();
      this.render();
      this.onEnd?.();
      this.onPace?.(gap);
    } else if (!more && this.done < this.rests) {
      this.finish();
    } // at rest: one more picture with shifted pixels, until the picture is as clean as it gets
    if (more || light || this.fade || this.done < this.rests) {
      this.frame = requestAnimationFrame(this.tick);
      return;
    }
    this.asleep = true;
    this.onRest?.();
  }
  // The finished picture: some pictures, each shifted by a part of a pixel, averaged. Edges, wires and soft shadows become as smooth as in a slow renderer; then nothing is drawn any more.
  finish() {
    if (this.lost || !this.rests) {
      this.done = this.rests;
      return;
    }
    const pace = this.ratio;
    if (this.done === 0 && pace !== this.most) {
      this.ratio = this.most;
      this.resize(this.w, this.h);
      this.ratio = pace;
      this.done = 0;
    } // at rest always the full sharpness, whatever the pace had been
    const { gl } = this,
      b = gl.getDrawingBufferSize(new THREE.Vector2()),
      i = this.done;
    if (!this.pair || this.pair.w !== b.x || this.pair.h !== b.y) {
      this.pair?.dispose();
      this.pair = averager(b.x, b.y);
    }
    this.add(i, this.pair);
    const auto = gl.autoClear;
    gl.autoClear = false;
    this.lay(this.pair.sum, null);
    gl.autoClear = auto;
    for (const f of this.over) f(gl, this);
    this.done = i + 1;
  }
  // one of the shifted pictures (number i), averaged into the ones before it
  add(i, { one, sum }) {
    const { gl } = this;
    U.uTurn.value = i * 0.381966;
    U.uMoves.value = i ? 0 : 1; // the first one looks like the last one of the movement: nothing changes suddenly when it comes to rest
    this.look(this.view, spot(i + 1, 2) - 0.5, spot(i + 1, 3) - 0.5);
    this.resting = i ? [spot(i, 5) - 0.5, spot(i, 7) - 0.5] : null;
    if (!this.other) for (const f of this.passes) f(gl);
    this.resting = null;
    gl.setRenderTarget(one);
    gl.setClearColor(0, 0);
    gl.clear();
    gl.render(this.other || this.scene, this.camera);
    const auto = gl.autoClear;
    gl.autoClear = false;
    gl.setRenderTarget(sum);
    this.copy.m.uniforms.uTex.value = one.texture;
    this.copy.m.blendAlpha = 1 / (i + 1);
    gl.render(this.copy.s, this.eye);
    gl.autoClear = auto;
    U.uTurn.value = 0;
    U.uMoves.value = 1;
    this.look(this.view);
  }
  // a finished sum goes to the screen (null) or into a target, with the last fraction of a step as grain
  lay(sum, to) {
    const { gl } = this;
    gl.setRenderTarget(to);
    this.out.m.uniforms.uTex.value = sum.texture;
    gl.clear();
    gl.render(this.out.s, this.eye);
    gl.setRenderTarget(null);
  }
  // For checks and for photos: the finished picture at once.
  whole() {
    this.done = 0;
    do this.finish();
    while (this.done < this.rests);
    if (!this.rests) this.render();
  }

  // A finished picture of any view in a target of its own: { view, w, h (page pixels), ratio, rests, target, scene, mips }. The one on the screen stays as it is. Its colours are screen colours, transparent where
  // the plain page is. Light and things are the caller's business: take director.photo(...), it does both.
  picture({ view, w, h, ratio = this.most, rests = Math.max(1, this.rests), target = null, scene = null, mips = false }) {
    const { gl } = this,
      keep = [this.w, this.h, this.ratio, this.view, this.other],
      size = U.uView.value.clone(),
      W = Math.round(w * ratio),
      H = Math.round(h * ratio);
    if (this.lost) return target;
    if (!target)
      target = new THREE.WebGLRenderTarget(W, H, {
        depthBuffer: false,
        generateMipmaps: mips,
        minFilter: mips ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter,
        magFilter: THREE.LinearFilter,
      });
    else if (target.width !== W || target.height !== H) target.setSize(W, H);
    const pair = averager(W, H);
    this.w = w;
    this.h = h;
    this.ratio = ratio;
    this.view = view;
    this.other = scene;
    U.uView.value.set(W, H, ratio, size.w);
    const c = gl.getClearColor(new THREE.Color()),
      a = gl.getClearAlpha();
    for (let i = 0; i < rests; i++) this.add(i, pair);
    this.lay(pair.sum, target);
    pair.dispose();
    gl.setClearColor(c, a);
    [this.w, this.h, this.ratio, this.view, this.other] = keep;
    U.uView.value.copy(size);
    if (this.view) this.look(this.view);
    return target;
  }
  // A target as a plain canvas (for elements of the page): width in its pixels, lying on a colour (css) if one is given. Reads it back from the card: some milliseconds, never while something moves
  sheet(target, width = target.width, ground = null) {
    const { gl } = this,
      w = Math.round(width),
      h = Math.round((target.height * w) / target.width),
      small = new THREE.WebGLRenderTarget(w, h, { depthBuffer: false }),
      px = new Uint8Array(w * h * 4);
    const f = target.texture.minFilter;
    this.copy.m.uniforms.uTex.value = target.texture;
    this.copy.m.blendAlpha = 1;
    gl.setRenderTarget(small);
    gl.clear();
    gl.render(this.copy.s, this.eye);
    gl.readRenderTargetPixels(small, 0, 0, w, h, px);
    gl.setRenderTarget(null);
    small.dispose();
    void f;
    const cv = Object.assign(document.createElement("canvas"), { width: w, height: h }),
      g = cv.getContext("2d"),
      im = g.createImageData(w, h);
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const i = ((h - 1 - y) * w + x) * 4,
          o = (y * w + x) * 4,
          a = px[i + 3];
        for (let e = 0; e < 3; e++) im.data[o + e] = a ? Math.min(255, (px[i + e] * 255) / a) : 0;
        im.data[o + 3] = a;
      }
    g.putImageData(im, 0, 0);
    if (ground) {
      g.globalCompositeOperation = "destination-over";
      g.fillStyle = ground;
      g.fillRect(0, 0, w, h);
    }
    return cv;
  }
}
const P = new THREE.Vector3();
