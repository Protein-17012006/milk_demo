// Movement of things with weight. Two kinds only: a spring (sliding up, settling, being touched) and a carried arc (from shelf to tray and back).
import { Vector3, Quaternion } from "three";

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (x) => {
  x = clamp(x);
  return x * x * (3 - 2 * x);
};
export const mix = (a, b, t) => a + (b - a) * t;
// Quick to start, gentle to arrive: how a hand carries something.
const carry = (u) => smooth(Math.pow(clamp(u), 0.84));

// One number on a spring.
export class Spring {
  constructor(x = 0, k = 320, c = 26) {
    this.x = x;
    this.to = x;
    this.v = 0;
    this.k = k;
    this.c = c;
  }
  step(dt) {
    const n = Math.ceil(dt / 0.008);
    for (let i = 0; i < n; i++) {
      const h = dt / n;
      this.v += (this.k * (this.to - this.x) - this.c * this.v) * h;
      this.x += this.v * h;
    }
    return this.moving;
  }
  get moving() {
    return Math.abs(this.to - this.x) > 0.0006 || Math.abs(this.v) > 0.004;
  }
  jump(x) {
    this.x = this.to = x;
    this.v = 0;
  }
}

const A = new Vector3(),
  B = new Vector3(),
  G = 98.1; // gravity in units (100 mm) per second squared

// The body of one unit: its centre c and its turn q, moving towards a home.
export class Body {
  constructor(c, q) {
    this.c = c.clone();
    this.q = q.clone();
    this.v = new Vector3();
    this.home = { c: c.clone(), q: q.clone() };
    this.mode = "rest";
    this.lift = new Spring(0, 460, 27);
    this.tiltX = new Spring(0, 620, 17);
    this.tiltZ = new Spring(0, 620, 17);
    this.onLand = null;
  }
  set(c, q) {
    this.home.c.copy(c);
    this.home.q.copy(q);
    this.c.copy(c);
    this.q.copy(q);
    this.v.set(0, 0, 0);
    this.mode = "rest";
  }
  // Slides to a new place on a spring (the next can moves up, the heap settles).
  slide(c, q, wait = 0) {
    this.home.c.copy(c);
    this.home.q.copy(q);
    if (this.mode !== "carry" && this.mode !== "fall") {
      this.mode = "slide";
      this.wait = wait;
    } else if (this.mode === "carry") this.b1.copy(c);
  }
  // Is carried to a new place: straight up out of the row, over, and down into place. Starts from wherever it is now, also in mid-air.
  carry(c, q, { up, down, time }) {
    this.home.c.copy(c);
    this.home.q.copy(q);
    this.a0 = this.c.clone();
    this.q0 = this.q.clone();
    this.b1 = c.clone();
    this.a1 = this.c
      .clone()
      .add(A.set(0, up, 0))
      .addScaledVector(this.v, time * 0.18);
    this.down = down;
    this.time = time;
    this.t = 0;
    this.mode = "carry";
    this.wait = 0;
  }
  fall(height, wait) {
    this.c.copy(this.home.c);
    this.c.y += height;
    this.q.copy(this.home.q);
    this.mode = "fall";
    this.t = -wait;
    this.h = height;
    this.hop = 0;
  }

  step(dt) {
    this.lift.step(dt);
    this.tiltX.step(dt);
    this.tiltZ.step(dt);
    if (this.mode === "slide") {
      if (this.wait > 0) {
        this.wait -= dt;
        return true;
      }
      const n = Math.ceil(dt / 0.008);
      let far = 0;
      for (let i = 0; i < n; i++) {
        const h = dt / n;
        A.copy(this.home.c).sub(this.c);
        far = A.length();
        this.v.addScaledVector(A, 190 * h).multiplyScalar(Math.exp(-25 * h));
        this.c.addScaledVector(this.v, h);
      }
      this.q.slerp(this.home.q, 1 - Math.exp(-14 * dt));
      if (far < 0.0008 && this.v.length() < 0.01) {
        this.c.copy(this.home.c);
        this.q.copy(this.home.q);
        this.v.set(0, 0, 0);
        this.mode = "rest";
      }
    } else if (this.mode === "carry") {
      this.t += dt;
      const u = clamp(this.t / this.time),
        w = carry(u),
        i = 1 - w;
      B.copy(this.b1);
      B.y += this.down;
      const px = this.c.x,
        py = this.c.y,
        pz = this.c.z;
      for (const k of ["x", "y", "z"]) this.c[k] = i * i * i * this.a0[k] + 3 * i * i * w * this.a1[k] + 3 * i * w * w * B[k] + w * w * w * this.b1[k];
      this.v.set(this.c.x - px, this.c.y - py, this.c.z - pz).multiplyScalar(1 / Math.max(dt, 0.001));
      this.q.copy(this.q0).slerp(this.home.q, smooth((w - 0.12) / 0.8));
      if (u >= 1) {
        this.c.copy(this.home.c);
        this.q.copy(this.home.q);
        this.v.set(0, 0, 0);
        this.mode = "rest";
        this.knock(0.7);
        this.onLand?.(this);
      }
    } else if (this.mode === "fall") {
      this.t += dt;
      if (this.t < 0) return true;
      const h = this.hop ? this.v.y * this.t - 0.5 * G * this.t * this.t : this.h - 0.5 * G * this.t * this.t;
      this.c.y = this.home.c.y + Math.max(0, h);
      if (h <= 0) {
        if (this.hop) {
          this.mode = "rest";
          this.v.set(0, 0, 0);
          this.c.copy(this.home.c);
        } else {
          this.hop = 1;
          this.v.y = 0.13 * Math.sqrt(2 * G * this.h);
          this.t = 0;
          this.knock(1);
          this.onLand?.(this);
        }
      }
    }
    return this.moving;
  }
  // A small wobble after touching down.
  knock(force, dir = Math.random() * 6.28) {
    this.tiltX.v += Math.cos(dir) * 0.62 * force;
    this.tiltZ.v += Math.sin(dir) * 0.62 * force;
  }
  get moving() {
    return this.mode !== "rest" || this.lift.moving || this.tiltX.moving || this.tiltZ.moving;
  }
  get inAir() {
    return this.mode === "carry" || (this.mode === "fall" && !this.hop);
  }
}
export { Quaternion, Vector3 };
