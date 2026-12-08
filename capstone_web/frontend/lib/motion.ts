"use client";
/** Real spring physics turned into a CSS linear() easing, so every motion settles like a spring. */
export function spring(stiffness = 190, damping = 24, mass = 1) {
  let x = 0,
    v = 0,
    t = 0;
  const dt = 1 / 120,
    pts: number[] = [];
  while (t < 3) {
    const a = (-stiffness * (x - 1) - damping * v) / mass;
    v += a * dt;
    x += v * dt;
    t += dt;
    pts.push(x);
    if (t > 0.3 && Math.abs(x - 1) < 5e-4 && Math.abs(v) < 5e-4) break;
  }
  const step = Math.max(1, Math.floor(pts.length / 60));
  const s = [0];
  for (let i = step; i < pts.length; i += step) s.push(+pts[i].toFixed(4));
  s.push(1);
  return { easing: `linear(${s.join(",")})`, duration: Math.round(t * 1000) };
}

const FALLBACK = { easing: "cubic-bezier(.22,1,.36,1)", duration: 600 };
let cache: { calm: ReturnType<typeof spring>; bounce: ReturnType<typeof spring> } | null = null;

export function springs() {
  if (cache) return cache;
  const ok = typeof CSS !== "undefined" && CSS.supports("transition-timing-function", "linear(0, 1)");
  cache = ok ? { calm: spring(190, 24), bounce: spring(260, 17) } : { calm: FALLBACK, bounce: FALLBACK };
  return cache;
}

export const reduced = () => typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** FLIP: animate an element from where it was to where it is now. */
export function flip(el: HTMLElement, before: DOMRect, scale = 1.1) {
  if (reduced()) return;
  const after = el.getBoundingClientRect();
  const dy = before.top - after.top;
  if (Math.abs(dy) < 1) return;
  const { calm } = springs();
  el.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: calm.duration * scale, easing: calm.easing });
}
