/** Fragment shaders for the landing page. Brand: navy #08346f, sky #44a9cf, paper #f6f8fb. */

const COMMON = `
precision highp float;
uniform vec2 uRes; uniform float uTime; uniform vec2 uMouse; uniform float uHover; uniform float uDpr;
const vec3 NAVY = vec3(0.031, 0.204, 0.435);
const vec3 SKY  = vec3(0.267, 0.663, 0.812);
const vec3 PAPER = vec3(0.965, 0.973, 0.984);
float box(vec2 p, float b){ vec2 d = abs(p) - b; return length(max(d, 0.)) + min(max(d.x, d.y), 0.); }
// eight-point star (khatam): two squares, one turned 45 degrees
float khatam(vec2 p, float r){ vec2 q = mat2(.70710678, -.70710678, .70710678, .70710678) * p; return min(box(p, r), box(q, r)); }
mat2 rot(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
float fbm(vec2 p){ float v = 0., a = .5; for (int i = 0; i < 5; i++){ v += a * noise(p); p = p * 2.03 + vec2(1.7, 9.2); a *= .5; } return v; }
// distance (px) to the khatam lattice lines: big stars on the grid, small stars between them
float lattice(vec2 fc, float cell){
  vec2 g = fc / cell;
  vec2 id = floor(g + .5); vec2 p = (g - id) * cell;
  vec2 id2 = floor(g) + .5; vec2 p2 = (g - id2) * cell;
  return min(abs(khatam(p, cell * .255)), abs(khatam(p2, cell * .1)));
}
`;

/** Hero: a living khatam lattice on paper. Lines draw in, a light travels along them, and the cursor lights them up. */
export const HERO_FRAG = COMMON + `
void main(){
  vec2 fc = gl_FragCoord.xy;
  vec2 uv = fc / uRes;
  float cell = 92. * uDpr;
  float d = lattice(fc, cell);
  float line = 1. - smoothstep(0., 1.15 * uDpr, d);
  vec2 id = floor(fc / cell + .5);

  // draw-in ripple from the top corner
  float intro = smoothstep(0., 1., uTime * .55 - length(uv - vec2(.5, 1.1)) * 1.4 + .1);
  // a slow light running diagonally through the lattice
  float wave = pow(.5 + .5 * sin(dot(id, vec2(.42, .27)) * 1.2 - uTime * .8), 8.);
  // cursor light
  float md = length(fc - uMouse);
  float glow = exp(-md / (210. * uDpr)) * uHover;

  float a = line * (.065 + .14 * wave + .6 * glow) * intro;
  vec3 lc = mix(NAVY, SKY, clamp(glow * 1.5 + wave * .5, 0., 1.));
  vec3 col = mix(PAPER, lc, a);
  col = mix(col, SKY, .09 * exp(-md / (380. * uDpr)) * uHover);
  // soft cool wash near the top
  col = mix(col, vec3(.90, .945, .975), .45 * smoothstep(.55, 1.15, uv.y));
  // melt into white at the bottom
  col = mix(vec3(1.), col, smoothstep(0., .42, uv.y));
  gl_FragColor = vec4(col, 1.);
}
`;

/** Closing: deep navy silk (domain-warped noise) with a faint lattice that glints under the cursor. */
export const END_FRAG = COMMON + `
void main(){
  vec2 fc = gl_FragCoord.xy;
  vec2 uv = fc / uRes;
  vec2 q = fc / uRes.y;
  float t = uTime * .05;
  vec2 m = uMouse / uRes.y;
  vec2 w = vec2(fbm(q * 1.5 + t), fbm(q * 1.5 - t + 3.1));
  w += .25 * (m - q) * exp(-length(m - q) * 3.) * uHover;
  float f = fbm(q * 2.1 + w * 1.9 + vec2(t * 2., 0.));
  vec3 deep = vec3(.012, .075, .19);
  vec3 col = mix(deep, NAVY, smoothstep(.18, .78, f));
  col += SKY * pow(smoothstep(.5, .98, f), 2.) * .6;
  // light from above
  col += SKY * .28 * exp(-length((uv - vec2(.5, 1.08)) * vec2(1., 2.4)) * 2.6);
  // cursor
  float md = length(fc - uMouse);
  float glow = exp(-md / (240. * uDpr)) * uHover;
  col += SKY * .16 * glow;
  // lattice
  float d = lattice(fc, 92. * uDpr);
  float line = 1. - smoothstep(0., 1.1 * uDpr, d);
  col = mix(col, vec3(1.), line * (.045 + .4 * glow));
  // vignette
  col *= 1. - .4 * pow(length(uv - .5) * 1.1, 2.2);
  gl_FragColor = vec4(col, 1.);
}
`;

/** Emblem: a turning khatam with a moving sheen, drawn on a transparent canvas. */
export const EMBLEM_FRAG = COMMON + `
void main(){
  vec2 fc = gl_FragCoord.xy;
  vec2 p = (fc - .5 * uRes) / min(uRes.x, uRes.y);
  float t = uTime;
  float tilt = .35 * uHover;
  vec2 pr = rot(t * .25 + tilt) * p;
  float outer = khatam(pr, .2);
  float inner = khatam(rot(-t * .4) * p, .095);
  float px = 1.5 / min(uRes.x, uRes.y);
  float fill = 1. - smoothstep(-px, px, outer);
  float edge = 1. - smoothstep(0., px * 1.6, abs(outer));
  float iedge = 1. - smoothstep(0., px * 1.4, abs(inner));
  float ring = 1. - smoothstep(0., px * 1.3, abs(length(p) - .4));
  float ring2 = (1. - smoothstep(0., px * 1.2, abs(length(p) - .44))) * .5;
  // diagonal sheen sweeping across the star
  float s = smoothstep(.09, 0., abs(p.x + p.y - (fract(t * .18) * 3. - 1.5)));
  vec3 body = mix(NAVY, vec3(.05, .27, .55), .5 + .5 * p.y / .2);
  vec3 col = body * fill;
  col = mix(col, SKY, iedge * fill);
  col += vec3(.9, .97, 1.) * s * fill * .55;
  float a = max(fill, 0.);
  col = mix(col, SKY, edge * .6); a = max(a, edge);
  col = mix(col, NAVY, ring * (1. - a)); a = max(a, ring * .35 + ring2 * .25);
  gl_FragColor = vec4(col * a, a);
}
`;
