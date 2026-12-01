import { describe, expect, it } from "vitest";
import { roundForDisplay } from "./display";

describe("roundForDisplay", () => {
  it("rounds kcal to whole numbers", () => {
    expect(roundForDisplay(452.6, "kcal")).toBe(453);
    expect(roundForDisplay(452.4, "kcal")).toBe(452);
  });

  it("rounds grams to whole numbers", () => {
    expect(roundForDisplay(183.5, "grams")).toBe(184);
  });

  it("rounds macros to one decimal", () => {
    expect(roundForDisplay(31.25, "macro")).toBe(31.3);
    expect(roundForDisplay(0.04, "macro")).toBe(0);
  });

  it("handles negative values symmetrically", () => {
    expect(roundForDisplay(-2.25, "macro")).toBe(-2.3);
  });
});
