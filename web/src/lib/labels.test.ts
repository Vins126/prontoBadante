import { describe, expect, it } from "vitest";

import { requestStatusLabel, roleLabel } from "./labels";

describe("requestStatusLabel", () => {
  it("has a non-empty Italian label for every status", () => {
    for (const label of Object.values(requestStatusLabel)) {
      expect(label.length).toBeGreaterThan(0);
    }
  });
});

describe("roleLabel", () => {
  it("has a non-empty Italian label for every role", () => {
    expect(roleLabel.admin).toBe("Amministratore");
    expect(roleLabel.operator).toBe("Operatore");
    expect(roleLabel.caregiver).toBe("Badante");
  });
});
