import { describe, expect, it } from "vitest";

import { requestStatusLabel } from "./labels";

describe("requestStatusLabel", () => {
  it("has a non-empty Italian label for every status", () => {
    for (const label of Object.values(requestStatusLabel)) {
      expect(label.length).toBeGreaterThan(0);
    }
  });
});
