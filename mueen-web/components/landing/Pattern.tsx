/** Lattice of eight-point stars (khatam) that draws itself in. Used where WebGL is unavailable. */
function star(cx: number, cy: number, r: number) {
  const ri = r * 0.7654;
  const pts: string[] = [];
  for (let k = 0; k < 16; k++) {
    const a = (Math.PI / 8) * k - Math.PI / 2;
    const rr = k % 2 ? ri : r;
    pts.push(`${(cx + rr * Math.cos(a)).toFixed(1)},${(cy + rr * Math.sin(a)).toFixed(1)}`);
  }
  return `M${pts.join("L")}Z`;
}

export default function Pattern({ cols = 12, rows = 7, cell = 96, className = "" }: { cols?: number; rows?: number; cell?: number; className?: string }) {
  const W = cols * cell,
    H = rows * cell,
    maxD = Math.hypot(W, H);
  const items: { d: string; delay: number }[] = [];
  for (let y = 0; y <= rows; y++)
    for (let x = 0; x <= cols; x++) {
      const delay = (Math.hypot(x * cell - W / 2, y * cell) / maxD) * 2.4;
      items.push({ d: star(x * cell, y * cell, cell * 0.36), delay }, { d: star(x * cell + cell / 2, y * cell + cell / 2, cell * 0.14), delay: delay + 0.2 });
    }
  return (
    <svg className={`kp ${className}`} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {items.map((it, i) => (
        <path key={i} d={it.d} pathLength={1} style={{ animationDelay: `${it.delay.toFixed(2)}s` }} />
      ))}
    </svg>
  );
}
