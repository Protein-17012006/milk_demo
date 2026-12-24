// The line of light of a reading. One formula for every material of the shelf and for the small forms.
// Places are page places: x right, y up, z to the visitor, one unit is 100 mm. It runs at an even speed from left to right; only uRead.x changes per frame.
//   uRead = (x of the front, strength 0..1, width of one page pixel in units (1 / view.s), night 0..1)      uReadMark = the orange of the marks, linear
// Use it for the goods, the shelf and the cardboard box. Not for the counter, not for the basket and what lies in it: they are not read.

export const READING_GLSL = /* glsl */ `
uniform vec4 uRead;
uniform vec3 uReadMark;
uniform float uReadDpr;                                                       // pixels of the canvas per pixel of the page
uniform float uReadFront;                                                     // z up to which things stand on the shelf: front edge of the board + 0.3. What lies in the basket shares its material, but is not read
// light: what the surface sends to the eye already, before the tone curve. p place, n normal, v towards the eye (all in page space), paint: base colour, shine: 1 - roughness
vec3 readingLight(vec3 light, vec3 p, vec3 n, vec3 v, vec3 paint, float shine) {
  float d = uRead.x - p.x;                                                    // > 0: the front has passed here already
  float w = clamp(fwidth(p.x) * uReadDpr, 0.3 * uRead.z, 1.6 * uRead.z);      // one pixel, measured in x on this very surface: the front is as thin on the side of a can as on its face
  if (uRead.y <= 0.0 || d < -0.3 || d > 2.8 || p.z > uReadFront) return light;
  float side = pow(1.0 - clamp(dot(n, v), 0.0, 1.0), 2.2), up = clamp(n.y, 0.0, 1.0);
  float hot = d > 0.0 ? exp(-d / 0.055) : exp(d / 0.030);                     // close to the front, both sides
  float trail = d > 0.0 ? exp(-d / 0.42) : 0.0;                                     // the soft trail: half a can long
  float much = (1.8 * hot + 1.3 * trail * (0.85 + 0.15 * up + 1.6 * side)) * mix(1.0, 0.55, uRead.w);
  vec3 beam = mix(vec3(1.0, 0.93, 0.84), vec3(1.0, 0.88, 0.74), uRead.w);
  vec3 lit = light + uRead.y * beam * ((paint + 0.02) * much + shine * side * (hot + trail) * mix(0.80, 0.55, uRead.w));      // paint gives it back in its own colour, polished edges give it back white
  float front = smoothstep(-1.5 * w, -0.5 * w, d) * (1.0 - smoothstep(0.9 * w, 1.9 * w, d));
  return mix(lit, uReadMark, uRead.y * front);                                // the front itself is the orange of the marks, two pixels, flat
}
`;

// ---- for three.js: hangs the line into a standard material (r182). uniforms: { uRead: { value: new Vector4() }, uReadMark: { value: new Color("#f0630f") }, uReadDpr: { value: 1 }, uReadFront: { value: 1.7 } }, one object for all materials.
export function wearReading(material, uniforms) {
  const before = material.onBeforeCompile; material.onBeforeCompile = (s, gl) => {
    before?.call(material, s, gl); Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vReadPlace;").replace("#include <project_vertex>", "#include <project_vertex>\n{ vec4 q = vec4(transformed, 1.0);\n#ifdef USE_INSTANCING\nq = instanceMatrix * q;\n#endif\nvReadPlace = (modelMatrix * q).xyz; }");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vReadPlace;" + READING_GLSL)
      .replace("#include <opaque_fragment>", "outgoingLight = readingLight(outgoingLight, vReadPlace, inverseTransformDirection(normal, viewMatrix), normalize(cameraPosition - vReadPlace), diffuseColor.rgb, 1.0 - roughnessFactor);\n#include <opaque_fragment>");
  };
  const key = material.customProgramCacheKey; material.customProgramCacheKey = () => key.call(material) + "+reading"; material.needsUpdate = true; return material;
}
export const READING = { margin: 0.1, sweep: 1150, rise: 90, fall: 140 };      // the front runs from -(layout.total / 2 + margin) to layout.total / 2 + margin (units); milliseconds
