// The one real shadow picture: how far the sun (at night the street lamp) gets, seen along its light. Drawn again only when something moves or the sun does.
import * as THREE from "three";

const VERT = /* glsl */ `
in vec4 position; uniform float uSize; uniform mat4 uAt, modelMatrix;
#ifdef MANY
in vec4 aP, aQ;
#endif
out float vZ;
void main() {
  vec3 p = position.xyz * uSize;
#ifdef MANY
  p = aP.w < 0.5 ? vec3(0.0, -90.0, 0.0) : aP.xyz + p + 2.0 * cross(aQ.xyz, cross(aQ.xyz, p) + aQ.w * p);
#endif
  vec4 q = uAt * (modelMatrix * vec4(p, 1.0)); gl_Position = vec4(q.xyz * 2.0 - 1.0, 1.0); vZ = q.z;
}`;
const FRAG = "precision highp float; in float vZ; out vec4 color; void main() { color = vec4(vZ, 0.0, 0.0, 1.0); }";

export class Shade {
  constructor(gl, U, size = 2048) {
    this.gl = gl;
    this.U = U;
    const depth = new THREE.DepthTexture(size, size / 2, THREE.FloatType);
    depth.compareFunction = THREE.LessEqualCompare;
    depth.minFilter = depth.magFilter = THREE.LinearFilter;
    this.map = new THREE.WebGLRenderTarget(size, size / 2, {
      type: THREE.HalfFloatType,
      format: THREE.RedFormat,
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      generateMipmaps: false,
      depthTexture: depth,
    });
    this.depth = depth;
    this.at = { value: new THREE.Matrix4() };
    this.scene = new THREE.Scene();
    this.camera = new THREE.Camera();
    this.due = true;
    this.clear = new THREE.Color(1, 1, 1);
    this.list = [];
  }
  // from now on the surfaces read this one
  bind() {
    const { U } = this;
    this.gl.initRenderTarget(this.map);
    U.uShadow.value = this.depth;
    U.uDepth.value = this.map.texture;
    U.uShadowAt.value = this.at.value;
    this.due = true;
  }
  material(size, many, side = THREE.BackSide) {
    return new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3,
      defines: many ? { MANY: 1 } : {},
      uniforms: { uSize: { value: size }, uAt: this.at },
      vertexShader: VERT,
      fragmentShader: FRAG,
      side,
    });
  }
  add(geometry, { many = false, follow = null, side } = {}) {
    const m = new THREE.Mesh(geometry, this.material(geometry.userData.size, many, side));
    m.frustumCulled = false;
    m.matrixAutoUpdate = false;
    if (follow) this.list.push([m, follow]);
    this.scene.add(m);
    return m;
  }
  empty() {
    this.scene.clear();
    this.list = [];
  }
  // way: how the light travels; corners: [lo, hi] boxes of everything that can throw a shadow
  aim(way, boxes, shift = null) {
    const z = new THREE.Vector3(...way).normalize(),
      x = new THREE.Vector3(0, 1, 0).cross(z).normalize(),
      y = z.clone().cross(x),
      lo = [9e9, 9e9, 9e9],
      hi = [-9e9, -9e9, -9e9],
      v = new THREE.Vector3();
    for (const [a, b] of boxes)
      for (let k = 0; k < 8; k++) {
        v.set(k & 1 ? b[0] : a[0], k & 2 ? b[1] : a[1], k & 4 ? b[2] : a[2]);
        [x, y, z].forEach((e, i) => {
          const d = v.dot(e);
          lo[i] = Math.min(lo[i], d);
          hi[i] = Math.max(hi[i], d);
        });
      }
    for (let i = 0; i < 3; i++) {
      lo[i] -= 0.08;
      hi[i] += 0.08;
    }
    if (shift) {
      const px = [(hi[0] - lo[0]) / this.map.width, (hi[1] - lo[1]) / this.map.height];
      for (const e of [0, 1]) {
        lo[e] += shift[e] * px[e];
        hi[e] += shift[e] * px[e];
      }
    }
    const s = lo.map((a, i) => 1 / (hi[i] - a));
    this.at.value.set(
      x.x * s[0],
      x.y * s[0],
      x.z * s[0],
      -lo[0] * s[0],
      y.x * s[1],
      y.y * s[1],
      y.z * s[1],
      -lo[1] * s[1],
      z.x * s[2],
      z.y * s[2],
      z.z * s[2],
      -lo[2] * s[2],
      0,
      0,
      0,
      1,
    );
    this.U.uShadowPx.value.set(s[0], s[1], hi[2] - lo[2], 0);
    this.due = true;
  }
  draw() {
    if (!this.due) return false;
    this.due = false;
    for (const [m, o] of this.list) {
      // first where the whole thing is by now: the flaps of the box hang in a group that has moved since the last picture, and with its old place they lay in their own shade (the telephone of the closing hangs in nothing)
      o.parent?.updateWorldMatrix(true, false);
      o.updateMatrixWorld(true);
      m.matrix.copy(o.matrixWorld);
      m.matrixWorld.copy(o.matrixWorld);
      m.visible = o.visible;
    }
    const { gl } = this,
      was = gl.getClearColor(new THREE.Color()),
      a = gl.getClearAlpha();
    gl.setRenderTarget(this.map);
    gl.setClearColor(this.clear, 1);
    gl.clear(true, true, false);
    const auto = gl.autoClear;
    gl.autoClear = false;
    gl.render(this.scene, this.camera);
    gl.autoClear = auto;
    gl.setRenderTarget(null);
    gl.setClearColor(was, a);
    return true;
  }
  dispose() {
    this.map.dispose();
  }
}

// Simple stand-ins of the packages for the shadow: nobody sees the difference in a shadow
export function standIn(kind) {
  const P = [],
    I = [];
  if (kind === "can") {
    const n = 44,
      run = [
        [0, 0.004],
        [0.37, 0.004],
        [0.365, 0.05],
        [0.365, 2.205],
        [0.385, 2.24],
        [0.385, 2.285],
        [0, 2.285],
      ];
    for (const [r, y] of run)
      for (let k = 0; k <= n; k++) {
        const a = (k / n) * 2 * Math.PI;
        P.push(r * Math.sin(a), y, r * Math.cos(a));
      }
    for (let j = 0; j + 1 < run.length; j++)
      for (let k = 0; k < n; k++) {
        const a = j * (n + 1) + k,
          b = a + n + 1;
        I.push(a, a + 1, b + 1, a, b + 1, b);
      }
  } else if (kind === "tin") {
    // round corners, the seam a little wider than the foot
    const n = 28,
      run = [
        [0, 0.004],
        [0.945, 0.004],
        [0.965, 0.2],
        [0.985, 0.7],
        [1, 0.74],
        [1, 0.784],
        [0, 0.784],
      ],
      w = 0.4885,
      d = 0.2725,
      r = 0.177,
      ring = [];
    for (let k = 0; k <= n; k++) {
      const a = (k / n) * 2 * Math.PI,
        s = Math.sin(a),
        c = Math.cos(a);
      ring.push([Math.sign(Math.abs(s) < 1e-6 ? 0 : s) * (w - r) + r * s, Math.sign(Math.abs(c) < 1e-6 ? 0 : c) * (d - r) + r * c]);
    }
    for (const [q, y] of run) for (const [x, z] of ring) P.push(q * x, y, q * z);
    for (let j = 0; j + 1 < run.length; j++)
      for (let k = 0; k < n; k++) {
        const a = j * (n + 1) + k,
          b = a + n + 1;
        I.push(a, a + 1, b + 1, a, b + 1, b);
      }
  } else {
    for (const y of [0.004, 1.235])
      for (const [x, z] of [
        [-1, -1],
        [1, -1],
        [1, 1],
        [-1, 1],
      ])
        P.push(x * 0.247, y, z * 0.189);
    I.push(0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 3, 2, 6, 3, 6, 7, 1, 0, 4, 1, 4, 5, 2, 1, 5, 2, 5, 6, 0, 3, 7, 0, 7, 4);
  }
  const g = new THREE.InstancedBufferGeometry(),
    q = new Float32Array((P.length / 3) * 4);
  for (let i = 0; i < P.length / 3; i++) q.set([P[3 * i], P[3 * i + 1], P[3 * i + 2], 1], 4 * i);
  g.setAttribute("position", new THREE.BufferAttribute(q, 4));
  g.setIndex(I);
  g.userData.size = 1;
  return g;
}
