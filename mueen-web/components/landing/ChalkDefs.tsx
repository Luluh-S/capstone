/**
 * Shared SVG filter that turns ordinary text into chalk on a board: slight wobble, board grain,
 * drag streaks, edges that break up, and a faint dust halo. Applied in CSS with `filter: url(#chalk-text)`.
 * Gentler than the chalk strokes in Ink.tsx so thin Ruqʿah letters stay readable.
 */
export default function ChalkDefs() {
  return (
    <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true">
      <filter id="chalk-text" x="-6%" y="-25%" width="112%" height="150%" colorInterpolationFilters="sRGB">
        <feTurbulence type="fractalNoise" baseFrequency={0.04} numOctaves={2} seed={2} result="warp" />
        <feDisplacementMap in="SourceGraphic" in2="warp" scale={1.6} xChannelSelector="R" yChannelSelector="G" result="shape" />
        <feGaussianBlur in="shape" stdDeviation={0.45} result="soft" />
        <feTurbulence type="fractalNoise" baseFrequency={1.3} numOctaves={3} seed={4} result="grain" />
        <feTurbulence type="fractalNoise" baseFrequency="0.03 0.6" numOctaves={2} seed={6} result="streak" />
        <feComposite in="grain" in2="streak" operator="arithmetic" k1={0} k2={0.6} k3={0.5} k4={0} result="tex" />
        <feComposite in="soft" in2="tex" operator="arithmetic" k1={2.7} k2={0} k3={0} k4={-0.58} result="cut" />
        <feComposite in="soft" in2="cut" operator="in" result="chalk" />
        <feGaussianBlur in="shape" stdDeviation={1.8} result="dustSoft" />
        <feComposite in="dustSoft" in2="grain" operator="arithmetic" k1={0.42} k2={0} k3={0} k4={0} result="dust" />
        <feMerge>
          <feMergeNode in="dust" />
          <feMergeNode in="chalk" />
        </feMerge>
      </filter>
    </svg>
  );
}
