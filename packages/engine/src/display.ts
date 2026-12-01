import { z } from "zod";

/** Kind of value being shown to the user. Determines display precision (domain rule 6). */
export const DisplayKindSchema = z.enum(["kcal", "grams", "macro"]);
export type DisplayKind = z.infer<typeof DisplayKindSchema>;

const DECIMALS: Record<DisplayKind, number> = {
  kcal: 0,
  grams: 0,
  macro: 1,
};

/**
 * Rounds a value for display only. Never use the result in further calculations:
 * intermediate values must stay unrounded (domain rule 6).
 */
export function roundForDisplay(value: number, kind: DisplayKind): number {
  const factor = 10 ** DECIMALS[kind];
  // Round half away from zero; the EPSILON nudge avoids 1.005-style float surprises.
  const rounded = Math.round((Math.abs(value) + Number.EPSILON) * factor) / factor;
  return value < 0 ? -rounded : rounded;
}
