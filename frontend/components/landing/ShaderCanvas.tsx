"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";

/**
 * A tiny raw-WebGL full-quad renderer. The fragment shader gets:
 *   uRes (px), uTime (s), uMouse (px, y up), uHover (0..1, eased), uDpr
 * Runs only while on screen; a single still frame when reduced motion is on;
 * renders `fallback` if WebGL is unavailable.
 */
const VERT = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";

export default function ShaderCanvas({ frag, className = "", fallback = null, dprMax = 1.75 }: { frag: string; className?: string; fallback?: ReactNode; dprMax?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const host = ref.current;
    if (!host) return;
    // a fresh canvas per run: React may mount twice in development, and a lost context can't be reused
    const c = document.createElement("canvas");
    c.setAttribute("aria-hidden", "true");
    host.appendChild(c);
    const gl = c.getContext("webgl", { antialias: false, alpha: true, premultipliedAlpha: true, powerPreference: "low-power" });
    if (!gl) return c.remove(), setFailed(true);

    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(s));
      return s;
    };
    const prog = gl.createProgram()!;
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, frag));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return c.remove(), setFailed(true);
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const u = (n: string) => gl.getUniformLocation(prog, n);
    const uRes = u("uRes"),
      uTime = u("uTime"),
      uMouse = u("uMouse"),
      uHover = u("uHover"),
      uDpr = u("uDpr");

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const canHover = matchMedia("(hover: hover)").matches;
    let dpr = 1,
      w = 1,
      h = 1;
    const resize = () => {
      dpr = Math.min(devicePixelRatio || 1, dprMax);
      w = Math.max(1, Math.round(c.clientWidth * dpr));
      h = Math.max(1, Math.round(c.clientHeight * dpr));
      c.width = w;
      c.height = h;
      gl.viewport(0, 0, w, h);
      if (!running) draw(performance.now());
    };

    const target = { x: -1e4, y: -1e4, in: 0 };
    const cur = { x: -1e4, y: -1e4, hover: 0 };
    const onMove = (e: PointerEvent) => {
      // off screen, or no pointer to follow: skip the layout read
      if (!running || !canHover) return;
      const r = c.getBoundingClientRect();
      target.x = (e.clientX - r.left) * dpr;
      target.y = (r.bottom - e.clientY) * dpr;
      target.in = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom ? 1 : 0;
      if (cur.x < -1e3) (cur.x = target.x), (cur.y = target.y);
    };

    const t0 = performance.now();
    let raf = 0,
      running = false;
    const draw = (now: number) => {
      const t = reduced ? 6 : (now - t0) / 1000;
      if (!canHover) {
        // no pointer: a slow drifting light instead
        target.x = w * (0.5 + 0.32 * Math.cos(t * 0.35));
        target.y = h * (0.55 + 0.25 * Math.sin(t * 0.47));
        target.in = 0.8;
      }
      cur.x += (target.x - cur.x) * 0.08;
      cur.y += (target.y - cur.y) * 0.08;
      cur.hover += (target.in - cur.hover) * 0.05;
      gl.uniform2f(uRes, w, h);
      gl.uniform1f(uTime, t);
      gl.uniform2f(uMouse, cur.x, cur.y);
      gl.uniform1f(uHover, cur.hover);
      gl.uniform1f(uDpr, dpr);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    };
    const loop = (now: number) => {
      draw(now);
      raf = requestAnimationFrame(loop);
    };
    const start = () => {
      if (running || reduced) return;
      running = true;
      raf = requestAnimationFrame(loop);
    };
    const stop = () => {
      running = false;
      cancelAnimationFrame(raf);
    };

    const ro = new ResizeObserver(resize);
    ro.observe(c);
    const io = new IntersectionObserver(([e]) => (e.isIntersecting ? start() : stop()));
    io.observe(c);
    addEventListener("pointermove", onMove, { passive: true });
    resize();
    return () => {
      stop();
      ro.disconnect();
      io.disconnect();
      removeEventListener("pointermove", onMove);
      gl.getExtension("WEBGL_lose_context")?.loseContext();
      c.remove();
    };
  }, [frag, dprMax]);

  return failed ? <>{fallback}</> : <div ref={ref} className={`glhost ${className}`} aria-hidden="true" />;
}
