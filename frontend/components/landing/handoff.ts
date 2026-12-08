/**
 * Landing → app handoff.
 *  mueen.pending : the question to send as soon as the app opens
 *  mueen.flip    : where the ask box was on screen, so the app's Ask Bar can fly in from there
 * Read by components/MueenApp.tsx (pending) and components/Stage.tsx (flip).
 */
export const PENDING = "mueen.pending";
export const FLIP = "mueen.flip";

export function handOff(question: string, from?: Element | null) {
  try {
    const q = question.trim();
    if (q) sessionStorage.setItem(PENDING, q);
    if (from) {
      const r = from.getBoundingClientRect();
      sessionStorage.setItem(FLIP, JSON.stringify({ top: r.top, left: r.left, width: r.width, height: r.height }));
    }
  } catch {
    /* storage blocked: the app just opens normally */
  }
}
