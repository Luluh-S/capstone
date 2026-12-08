"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { LAW_MAP, LAW_MAP_SOURCE, CORPUS_STATS } from "@/lib/corpus-data";
import type { LT } from "@/lib/landing-i18n";

/**
 * WebGL constellation map of the laws Mu'een reads (data from scripts/build_corpus_data.py).
 * Stars = laws (size by count), constellations = branches of law, lines join each star to its nearest neighbour.
 */
const CATS = ["courts", "commerce", "realestate", "criminal", "family", "bodies", "other"];
const COLORS: Record<string, [number, number, number]> = {
  courts: [0.62, 0.86, 1.0],
  commerce: [0.98, 0.86, 0.62],
  realestate: [0.7, 0.95, 0.82],
  criminal: [1.0, 0.72, 0.72],
  family: [0.95, 0.78, 1.0],
  bodies: [0.82, 0.86, 1.0],
  other: [0.9, 0.92, 0.95],
};

// shared by both vertex shaders; `where` below mirrors it in JS for hover picking
const DRIFT = `
vec2 drift(vec2 p, float ph){
  vec2 o = vec2(sin(uTime * .25 + ph * 6.28), cos(uTime * .21 + ph * 9.1)) * 3.5;
  o += (uMouse - uRes * .5) * (.012 + fract(ph * 7.) * .02);
  vec2 c = uRes * .5;
  return c + (p - c) * (.55 + .45 * uIntro) + o;
}`;

const VS = `
attribute vec2 aPos; attribute float aSize; attribute float aPhase; attribute float aCat; attribute float aId;
uniform vec2 uRes; uniform float uTime; uniform vec2 uMouse; uniform float uHiCat; uniform float uHover; uniform float uDpr; uniform float uIntro;
uniform vec3 uColors[7];
varying float vDim; varying vec3 vCol; varying float vTw;${DRIFT}
void main(){
  vec2 p = drift(aPos, aPhase);
  gl_Position = vec4(p / uRes * 2. - 1., 0., 1.); gl_Position.y *= -1.;
  float hi = max(step(abs(aCat - uHiCat), .1), step(abs(aId - uHover), .1));
  vDim = uHiCat < 0. ? 1. : mix(.35, 1., hi); vCol = uColors[int(aCat + .5)];
  vTw = .75 + .25 * sin(uTime * 2.2 + aPhase * 40.);
  gl_PointSize = aSize * uDpr * (1. + hi * .45) * (.85 + .15 * vTw);
}`;
const FS_POINT = `
precision mediump float;
varying float vDim; varying vec3 vCol; varying float vTw;
void main(){
  float d = length(gl_PointCoord - .5) * 2.;
  float core = smoothstep(.45, 0., d);
  float halo = smoothstep(1., 0., d) * .35;
  vec3 c = vCol;
  float a = (core + halo) * vTw * vDim;
  gl_FragColor = vec4(mix(c, vec3(1.), core * .6) * a, a);
}`;
const VS_LINE = `
attribute vec2 aPos; attribute float aPhase; attribute float aCat;
uniform vec2 uRes; uniform float uTime; uniform vec2 uMouse; uniform float uHiCat; uniform float uIntro;
varying float vA;${DRIFT}
void main(){
  vec2 p = drift(aPos, aPhase);
  gl_Position = vec4(p / uRes * 2. - 1., 0., 1.); gl_Position.y *= -1.;
  vA = (uHiCat < 0. ? .16 : (abs(aCat - uHiCat) < .1 ? .55 : .05)) * uIntro;
}`;
const FS_LINE = `precision mediump float; varying float vA; void main(){ gl_FragColor = vec4(vec3(.75, .88, 1.) * vA, vA); }`;

function rng(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Star = { x: number; y: number; size: number; phase: number; cat: number; law: string; n: number };
type Center = { cat: string; x: number; y: number };

function layout(w: number, h: number): { stars: Star[]; lines: number[]; centers: Center[] } {
  const r = rng(7);
  const corpus = LAW_MAP_SOURCE === "corpus";
  const byCat = CATS.map((c) => LAW_MAP.filter((l) => l.cat === c));
  const stars: Star[] = [];
  const lines: number[] = [];
  const centers: Center[] = [];
  const cx = w / 2,
    cy = h / 2,
    rx = w * (w < 640 ? 0.3 : 0.34),
    ry = h * 0.3;
  byCat.forEach((laws, ci) => {
    if (!laws.length) return;
    const a = (ci / CATS.length) * Math.PI * 2 - Math.PI / 2 + 0.35;
    const ccx = cx + Math.cos(a) * rx,
      ccy = cy + Math.sin(a) * ry;
    centers.push({ cat: CATS[ci], x: ccx, y: ccy });
    const spread = Math.min(w, h) * (w < 640 ? 0.07 : 0.06) + Math.sqrt(laws.length) * (w < 640 ? 6 : 9);
    const first = stars.length;
    laws.forEach((l, i) => {
      // gaussian-ish scatter around the cluster centre
      const ang = r() * Math.PI * 2,
        rad = Math.sqrt(-2 * Math.log(Math.max(1e-4, r()))) * spread * 0.55;
      const size = corpus ? 5 + Math.log2(l.n + 1) * 1.8 : 7 + Math.sqrt(l.n) * 5;
      stars.push({ x: ccx + Math.cos(ang) * rad, y: ccy + Math.sin(ang) * rad * 0.8, size: size * (w < 640 ? 0.8 : 1), phase: r(), cat: ci, law: l.law, n: l.n });
      // join to the nearest star already placed in this cluster
      if (i > 0) {
        let best = first,
          bd = Infinity;
        for (let j = first; j < stars.length - 1; j++) {
          const d = (stars[j].x - stars[stars.length - 1].x) ** 2 + (stars[j].y - stars[stars.length - 1].y) ** 2;
          if (d < bd) (bd = d), (best = j);
        }
        lines.push(best, stars.length - 1);
      }
    });
  });
  return { stars, lines, centers };
}

export default function LawMap({ t }: { t: LT }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [hiCat, setHiCat] = useState(-1);
  const [tip, setTip] = useState<{ x: number; y: number; s: Star } | null>(null);
  const [centers, setCenters] = useState<Center[]>([]);
  const [failed, setFailed] = useState(false);
  const state = useRef({ hiCat: -1, hover: -1 });
  state.current.hiCat = hiCat;

  const counts = useMemo(() => CATS.map((c) => LAW_MAP.filter((l) => l.cat === c).length), []);

  useEffect(() => {
    const box = wrap.current;
    if (!box) return;
    // a fresh canvas per run: React may mount twice in development, and a lost context can't be reused
    const c = document.createElement("canvas");
    c.setAttribute("aria-hidden", "true");
    box.prepend(c);
    const gl = c.getContext("webgl", { antialias: true, alpha: true, premultipliedAlpha: true });
    if (!gl) return c.remove(), setFailed(true);
    const compile = (vs: string, fs: string) => {
      const p = gl.createProgram()!;
      for (const [type, src] of [
        [gl.VERTEX_SHADER, vs],
        [gl.FRAGMENT_SHADER, fs],
      ] as const) {
        const s = gl.createShader(type)!;
        gl.shaderSource(s, src);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.linkProgram(p);
      return p;
    };
    const pts = compile(VS, FS_POINT),
      lns = compile(VS_LINE, FS_LINE);
    if (!gl.getProgramParameter(pts, gl.LINK_STATUS) || !gl.getProgramParameter(lns, gl.LINK_STATUS)) return c.remove(), setFailed(true);

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W = 1,
      H = 1,
      dpr = 1,
      stars: Star[] = [],
      nLine = 0;
    const ptBuf = gl.createBuffer(),
      lnBuf = gl.createBuffer();
    const build = () => {
      dpr = Math.min(devicePixelRatio || 1, 2);
      W = box.clientWidth;
      H = box.clientHeight;
      c.width = Math.round(W * dpr);
      c.height = Math.round(H * dpr);
      gl.viewport(0, 0, c.width, c.height);
      const L = layout(W, H);
      stars = L.stars;
      setCenters(L.centers);
      // points: x y size phase cat id
      const pd = new Float32Array(stars.length * 6);
      stars.forEach((s, i) => pd.set([s.x, s.y, s.size, s.phase, s.cat, i], i * 6));
      gl.bindBuffer(gl.ARRAY_BUFFER, ptBuf);
      gl.bufferData(gl.ARRAY_BUFFER, pd, gl.STATIC_DRAW);
      // lines: x y phase cat
      const ld = new Float32Array(L.lines.length * 4);
      L.lines.forEach((si, k) => ld.set([stars[si].x, stars[si].y, stars[si].phase, stars[si].cat], k * 4));
      gl.bindBuffer(gl.ARRAY_BUFFER, lnBuf);
      gl.bufferData(gl.ARRAY_BUFFER, ld, gl.STATIC_DRAW);
      nLine = L.lines.length;
    };
    const attr = (p: WebGLProgram, name: string, size: number, stride: number, off: number) => {
      const loc = gl.getAttribLocation(p, name);
      if (loc < 0) return;
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, stride * 4, off * 4);
    };
    const flat = CATS.flatMap((k) => COLORS[k]);
    const uniforms = (p: WebGLProgram) => ({
      uRes: gl.getUniformLocation(p, "uRes"),
      uTime: gl.getUniformLocation(p, "uTime"),
      uMouse: gl.getUniformLocation(p, "uMouse"),
      uHiCat: gl.getUniformLocation(p, "uHiCat"),
      uIntro: gl.getUniformLocation(p, "uIntro"),
    });
    const lnU = uniforms(lns),
      ptU = uniforms(pts),
      uHover = gl.getUniformLocation(pts, "uHover"),
      uDpr = gl.getUniformLocation(pts, "uDpr");
    // the palette never changes, and uniforms keep their values per program
    gl.useProgram(pts);
    gl.uniform3fv(gl.getUniformLocation(pts, "uColors"), flat);

    const mouse = { x: 0, y: 0, tx: 0, ty: 0 };
    let t0 = performance.now(),
      raf = 0,
      running = false,
      introStart = -1;
    const timeNow = (now: number) => (reduced ? 4 : (now - t0) / 1000);
    const intro = (now: number) => (reduced ? 1 : introStart < 0 ? 0 : Math.min(1, (now - introStart) / 1400) ** 0.5);

    // the same drift as the shaders, for hover picking
    const where = (s: Star, tm: number, k: number) => {
      const ox = Math.sin(tm * 0.25 + s.phase * 6.28) * 3.5 + (mouse.x - W / 2) * (0.012 + ((s.phase * 7) % 1) * 0.02);
      const oy = Math.cos(tm * 0.21 + s.phase * 9.1) * 3.5 + (mouse.y - H / 2) * (0.012 + ((s.phase * 7) % 1) * 0.02);
      return { x: W / 2 + (s.x - W / 2) * (0.55 + 0.45 * k) + ox, y: H / 2 + (s.y - H / 2) * (0.55 + 0.45 * k) + oy };
    };

    const draw = (now: number) => {
      mouse.x += (mouse.tx - mouse.x) * 0.06;
      mouse.y += (mouse.ty - mouse.y) * 0.06;
      const tm = timeNow(now),
        k = intro(now);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      const uni = (p: WebGLProgram, u: typeof lnU) => {
        gl.useProgram(p);
        gl.uniform2f(u.uRes, W, H);
        gl.uniform1f(u.uTime, tm);
        gl.uniform2f(u.uMouse, mouse.x, mouse.y);
        gl.uniform1f(u.uHiCat, state.current.hiCat);
        gl.uniform1f(u.uIntro, k);
      };
      uni(lns, lnU);
      gl.bindBuffer(gl.ARRAY_BUFFER, lnBuf);
      attr(lns, "aPos", 2, 4, 0);
      attr(lns, "aPhase", 1, 4, 2);
      attr(lns, "aCat", 1, 4, 3);
      gl.drawArrays(gl.LINES, 0, nLine);
      uni(pts, ptU);
      gl.uniform1f(uHover, state.current.hover);
      gl.uniform1f(uDpr, dpr);
      gl.bindBuffer(gl.ARRAY_BUFFER, ptBuf);
      attr(pts, "aPos", 2, 6, 0);
      attr(pts, "aSize", 1, 6, 2);
      attr(pts, "aPhase", 1, 6, 3);
      attr(pts, "aCat", 1, 6, 4);
      attr(pts, "aId", 1, 6, 5);
      gl.drawArrays(gl.POINTS, 0, stars.length);
      return { tm, k };
    };
    let last = { tm: 0, k: 0 };
    const loop = (now: number) => {
      last = draw(now);
      raf = requestAnimationFrame(loop);
    };
    const start = () => {
      if (running) return;
      if (introStart < 0) introStart = performance.now();
      if (reduced) return void draw(performance.now());
      running = true;
      raf = requestAnimationFrame(loop);
    };
    const stop = () => {
      running = false;
      cancelAnimationFrame(raf);
    };
    const onMove = (e: PointerEvent) => {
      const r = c.getBoundingClientRect();
      mouse.tx = e.clientX - r.left;
      mouse.ty = e.clientY - r.top;
      let best = -1,
        bd = 1e9;
      stars.forEach((s, i) => {
        const p = where(s, last.tm, last.k);
        const d = Math.hypot(p.x - mouse.tx, p.y - mouse.ty);
        if (d < Math.max(10, s.size) && d < bd) (bd = d), (best = i);
      });
      state.current.hover = best;
      if (best >= 0) {
        const p = where(stars[best], last.tm, last.k);
        setTip({ x: p.x, y: p.y, s: stars[best] });
      } else setTip(null);
      if (!running) draw(performance.now());
    };
    const onLeave = () => {
      state.current.hover = -1;
      mouse.tx = W / 2;
      mouse.ty = H / 2;
      setTip(null);
    };

    build();
    mouse.x = mouse.tx = W / 2;
    mouse.y = mouse.ty = H / 2;
    const ro = new ResizeObserver(() => (build(), !running && draw(performance.now())));
    ro.observe(box);
    const io = new IntersectionObserver(([e]) => (e.isIntersecting ? start() : stop()), { threshold: 0.15 });
    io.observe(box);
    c.addEventListener("pointermove", onMove);
    c.addEventListener("pointerleave", onLeave);
    draw(performance.now());
    return () => {
      stop();
      ro.disconnect();
      io.disconnect();
      c.removeEventListener("pointermove", onMove);
      c.removeEventListener("pointerleave", onLeave);
      gl.getExtension("WEBGL_lose_context")?.loseContext();
      c.remove();
    };
  }, []);

  const total = LAW_MAP.length;
  const note = LAW_MAP_SOURCE === "corpus" ? t.mapNoteCorpus(total) : t.mapNoteTest(total, CORPUS_STATS.evalQuestions);

  return (
    <section className="lmap" id="map">
      <div className="lp-wrap">
        <div className="lp-head" data-reveal>
          <h2>{t.mapTitle}</h2>
          <p className="lmap-sub">{t.mapSub}</p>
        </div>
      </div>
      <div className="lmap-sky" ref={wrap}>
        {centers.map((c) => (
          <span key={c.cat} className={`lmap-label hand ${hiCat >= 0 && CATS[hiCat] !== c.cat ? "dim" : ""}`} style={{ left: c.x, top: c.y - 54 }}>
            {t.cats[c.cat]}
          </span>
        ))}
        {tip && (
          <div className="lmap-tip" style={{ left: tip.x, top: tip.y }}>
            <b>{tip.s.law}</b>
            <small>
              {t.cats[CATS[tip.s.cat]]} · {LAW_MAP_SOURCE === "corpus" ? t.mapCountCorpus(tip.s.n) : t.mapCount(tip.s.n)}
            </small>
          </div>
        )}
      </div>
      <div className="lp-wrap">
        <div className="lmap-legend" onPointerLeave={() => setHiCat(-1)}>
          {CATS.map((c, i) =>
            counts[i] ? (
              <button key={c} className={hiCat === i ? "on" : ""} onPointerEnter={() => setHiCat(i)} onFocus={() => setHiCat(i)} onBlur={() => setHiCat(-1)}>
                <i style={{ background: `rgb(${COLORS[c].map((v) => Math.round(v * 255)).join(",")})` }} />
                {t.cats[c]}
                <em dir="ltr">{counts[i]}</em>
              </button>
            ) : null,
          )}
        </div>
        <p className="lmap-note">{note}</p>
      </div>
    </section>
  );
}
