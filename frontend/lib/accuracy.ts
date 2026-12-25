// When the labelled frames are enough to judge a number: the sample rule of backend/audit_scoring.py (design 1.3).

/** The sample rule of backend/audit_scoring.py (design 1.3). */
export const ENOUGH = { frames: 10, days: 2, units: 20 };

export function enoughSamples(s: { frames?: number; days?: number; true_units?: number }): boolean {
  return (s.frames ?? 0) >= ENOUGH.frames && (s.days ?? 0) >= ENOUGH.days && (s.true_units ?? 0) >= ENOUGH.units;
}
