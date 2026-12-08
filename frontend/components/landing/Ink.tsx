"use client";
import { useEffect, useId, useRef, useState, type CSSProperties } from "react";
import { getStroke } from "perfect-freehand";

/**
 * Hand-drawn strokes that draw themselves in. Three tools:
 *  "pen"    ballpoint: thin line, light start and lifting end, small lighter patches where the ball skips,
 *           and a tiny ink blob where the pen first touched the paper
 *  "marker" felt marker: translucent ink that darkens where passes overlap (multiply), flat chisel ends,
 *           fibre streaks along the stroke, ink pooling darker at both ends where the tip rested
 *  "chalk"  chalk on a board: wandering pressure with skips, dry streaks, gaps, powdery edges and dust
 * Each shape has a main pass and, for some, a lighter second pass, like a hand going over it twice.
 * The outline comes from perfect-freehand; a mask along the centre line reveals it as if being drawn.
 */
const SHAPES = {
  underline: { vb: [300, 30], d: ["M6 20 C 60 12, 120 9, 180 11 S 262 16, 294 9", "M34 25 C 100 19, 190 18, 280 16"] },
  circle: { vb: [300, 100], d: ["M168 10 C 250 8, 296 30, 290 54 C 284 80, 210 94, 146 92 C 70 90, 8 74, 10 50 C 12 24, 80 8, 196 15"] },
  arrow: { vb: [140, 100], d: ["M10 12 C 44 12, 92 30, 112 80", "M96 66 L 113 84 L 126 62"] },
  tick: { vb: [60, 50], d: ["M6 28 L 22 42 L 54 8"] },
} as const;
export type InkShape = keyof typeof SHAPES;
type Kind = "pen" | "marker" | "chalk";

/** sample a path into [x, y, pressure] points, with a pressure profile per tool */
function sample(d: string, kind: Kind, seed: number) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", "path");
  el.setAttribute("d", d);
  const len = el.getTotalLength();
  const n = Math.max(12, Math.round(len / 2.5));
  let s = seed * 9301 + 49297;
  const rnd = () => ((s = (s * 9301 + 49297) % 233280) / 233280);
  const pts: number[][] = [];
  let walk = 0,
    skip = 0;
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const p = el.getPointAtLength(t * len);
    let pressure: number;
    if (kind === "chalk") {
      // a wandering pressure with short skips where it barely touches the board
      walk += (rnd() - 0.5) * 0.22;
      walk *= 0.85;
      if (skip <= 0 && rnd() < 0.035) skip = 2 + Math.floor(rnd() * 3);
      pressure = 0.68 + 0.18 * Math.sin(Math.PI * t) + walk - (skip-- > 0 ? 0.38 : 0);
    } else if (kind === "marker") {
      // a felt tip is nearly even, a little heavier where the hand slows at the start
      pressure = 0.82 + 0.12 * Math.exp(-t * 6) + (rnd() - 0.5) * 0.04;
    } else {
      // ballpoint: quick landing, firm middle, lifting off at the end
      walk += (rnd() - 0.5) * 0.08;
      walk *= 0.9;
      pressure = 0.35 + 0.6 * Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.05)), 0.45) + walk;
    }
    pts.push([p.x, p.y, Math.max(0.05, Math.min(1, pressure))]);
  }
  return pts;
}

/** outline polygon → smooth SVG path */
function outline(points: number[][]) {
  if (points.length < 4) return "";
  const avg = (a: number, b: number) => ((a + b) / 2).toFixed(2);
  let a = points[0],
    b = points[1];
  const c = points[2];
  let d = `M${a[0].toFixed(2)},${a[1].toFixed(2)} Q${b[0].toFixed(2)},${b[1].toFixed(2)} ${avg(b[0], c[0])},${avg(b[1], c[1])} T`;
  for (let i = 2; i < points.length - 1; i++) {
    a = points[i];
    b = points[i + 1];
    d += `${avg(a[0], b[0])},${avg(a[1], b[1])} `;
  }
  return d + "Z";
}

type Pass = { fill: string; start: number[]; end: number[]; size: number };

export default function Ink({
  shape,
  kind = "pen",
  color = "var(--sky)",
  width = 5,
  delay = 0,
  active,
  className = "",
  seed = 3,
}: {
  shape: InkShape;
  kind?: Kind;
  color?: string;
  width?: number;
  delay?: number;
  /** control drawing from outside; when omitted, it draws when scrolled into view */
  active?: boolean;
  className?: string;
  seed?: number;
}) {
  const id = "ink" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const ref = useRef<SVGSVGElement>(null);
  const [seen, setSeen] = useState(false);
  const [passes, setPasses] = useState<Pass[]>([]);
  const { vb, d } = SHAPES[shape];
  const [w, h] = vb;

  // build the pressure outlines once, in the browser
  useEffect(() => {
    setPasses(
      d.map((p, i) => {
        const base = i && shape !== "arrow" ? width * 0.6 : width;
        const size = base * (kind === "chalk" ? 1.35 : kind === "marker" ? 1.6 : 1.25);
        const pts = sample(p, kind, seed + i);
        const opts =
          kind === "marker"
            ? { thinning: 0.08, start: { taper: 0, cap: false }, end: { taper: 0, cap: false } }
            : kind === "chalk"
              ? { thinning: 0.35, start: { taper: size, cap: true }, end: { taper: size, cap: true } }
              : { thinning: 0.55, start: { taper: size * 1.2, cap: true }, end: { taper: size * 3.5, cap: true } };
        const fill = outline(getStroke(pts, { size, smoothing: 0.55, streamline: 0.35, simulatePressure: false, ...opts }));
        return { fill, start: pts[0], end: pts[pts.length - 1], size };
      }),
    );
  }, [shape, width, kind, seed]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (active !== undefined || !ref.current) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && (setSeen(true), io.disconnect()), { threshold: 0.6 });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [active]);
  const on = active ?? seen;
  const box = { x: -20, y: -20, width: w + 40, height: h + 40 };

  return (
    <svg ref={ref} viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className={`ink ink-${kind} ink-${shape} ${on ? "on" : ""} ${className}`}
      style={{ "--ink": color, "--d": `${delay}s` } as CSSProperties} aria-hidden="true">
      <defs>
        {kind === "chalk" && (
          <filter id={id} filterUnits="userSpaceOnUse" {...box} colorInterpolationFilters="sRGB">
            {/* a slightly wobbly, softened stroke: the soft edge is what breaks up first */}
            <feTurbulence type="fractalNoise" baseFrequency={0.06} numOctaves={2} seed={seed} result="warp" />
            <feDisplacementMap in="SourceGraphic" in2="warp" scale={3.5} xChannelSelector="R" yChannelSelector="G" result="shape" />
            <feGaussianBlur in="shape" stdDeviation={0.9} result="soft" />
            {/* board grain (fine speckle) and drag streaks along the stroke */}
            <feTurbulence type="fractalNoise" baseFrequency={1.5} numOctaves={3} seed={seed + 3} result="grain" />
            <feTurbulence type="fractalNoise" baseFrequency="0.018 0.85" numOctaves={2} seed={seed + 9} result="streak" />
            <feComposite in="grain" in2="streak" operator="arithmetic" k1={0} k2={0.5} k3={0.62} k4={0} result="tex" />
            {/* alpha = strength x texture minus a threshold: gaps everywhere, many more at the soft edges */}
            <feComposite in="soft" in2="tex" operator="arithmetic" k1={3.7} k2={0} k3={0} k4={-1.22} result="cut" />
            <feComposite in="soft" in2="cut" operator="in" result="chalk" />
            {/* faint chalk dust around the stroke */}
            <feGaussianBlur in="shape" stdDeviation={2.6} result="dustSoft" />
            <feComposite in="dustSoft" in2="grain" operator="arithmetic" k1={0.55} k2={0} k3={0} k4={0} result="dust" />
            <feMerge>
              <feMergeNode in="dust" />
              <feMergeNode in="chalk" />
            </feMerge>
          </filter>
        )}
        {kind === "marker" && (
          <filter id={id} filterUnits="userSpaceOnUse" {...box} colorInterpolationFilters="sRGB">
            {/* felt tip: a little wobble and a soft edge where the ink wicks into the paper */}
            <feTurbulence type="fractalNoise" baseFrequency={0.05} numOctaves={2} seed={seed} result="warp" />
            <feDisplacementMap in="SourceGraphic" in2="warp" scale={1.3} xChannelSelector="R" yChannelSelector="G" result="shape" />
            <feGaussianBlur in="shape" stdDeviation={0.35} result="soft" />
            {/* fibre streaks along the stroke: ink density varies in thin lines */}
            <feTurbulence type="fractalNoise" baseFrequency="0.012 0.75" numOctaves={2} seed={seed + 4} result="fibre" />
            <feColorMatrix in="fibre" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.75 0.55" result="fibreA" />
            <feComposite in="soft" in2="fibreA" operator="in" />
          </filter>
        )}
        {kind === "pen" && (
          <filter id={id} filterUnits="userSpaceOnUse" {...box} colorInterpolationFilters="sRGB">
            <feTurbulence type="fractalNoise" baseFrequency={0.06} numOctaves={2} seed={seed} result="warp" />
            <feDisplacementMap in="SourceGraphic" in2="warp" scale={1.1} xChannelSelector="R" yChannelSelector="G" result="shape" />
            {/* where the ball skips: patches of lighter ink along the line */}
            <feTurbulence type="fractalNoise" baseFrequency={0.22} numOctaves={2} seed={seed + 7} result="skip" />
            <feColorMatrix in="skip" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 2.4 -0.25" result="skipA" />
            {/* a fine paper tooth */}
            <feTurbulence type="fractalNoise" baseFrequency={1.6} numOctaves={1} seed={seed + 11} result="tooth" />
            <feColorMatrix in="tooth" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.9 0.55" result="toothA" />
            <feComposite in="skipA" in2="toothA" operator="arithmetic" k1={1} k2={0} k3={0} k4={0} result="mask" />
            <feComposite in="shape" in2="mask" operator="in" />
          </filter>
        )}
        {d.map((p, i) => (
          <mask key={i} id={`${id}m${i}`} maskUnits="userSpaceOnUse" {...box}>
            <path d={p} pathLength={1} style={{ strokeWidth: width * 4, transitionDelay: `calc(var(--d) + ${i * 0.45}s)` }} />
          </mask>
        ))}
      </defs>
      <g filter={`url(#${id})`}>
        {passes.map((ps, i) => (
          <g key={i} className="ink-pass" mask={`url(#${id}m${i})`}>
            <path className="ink-fill" d={ps.fill} />
            {/* ink pooling: a marker rests at both ends; a ballpoint leaves a small blob where it lands */}
            {kind === "marker" && (
              <>
                <ellipse className="ink-pool" cx={ps.start[0]} cy={ps.start[1]} rx={ps.size * 0.42} ry={ps.size * 0.5} />
                <ellipse className="ink-pool" cx={ps.end[0]} cy={ps.end[1]} rx={ps.size * 0.38} ry={ps.size * 0.48} />
              </>
            )}
            {kind === "pen" && i === 0 && <circle className="ink-blob" cx={ps.start[0]} cy={ps.start[1]} r={ps.size * 0.42} />}
          </g>
        ))}
      </g>
    </svg>
  );
}
