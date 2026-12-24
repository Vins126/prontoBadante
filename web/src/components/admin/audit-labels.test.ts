import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, it } from "vitest";

import { AUDIT_ACTIONS, actorLabel, entityHref } from "./audit-labels";

const API = join(process.cwd(), "..", "api", "app");
/** Same shape as an action, but the name of a column or of a file. */
const NOT_ACTIONS =
  /\.(id|version|istat_code|ini|csv|md|json)$|^(municipalities|scoring_weights)\./;

it("has an Italian label for every action the API writes, and for nothing else", () => {
  const source = readdirSync(API, { recursive: true, encoding: "utf8" })
    .filter((name) => name.endsWith(".py"))
    .map((name) => readFileSync(join(API, name), "utf8"))
    .join("\n");
  const written = [...source.matchAll(/"([a-z_]+\.[a-z_]+)"/g)]
    .map(([, name]) => name)
    .filter((name) => !NOT_ACTIONS.test(name));
  // `families/closing.py` builds these two from the new status.
  expect(source).toContain('f"request.{target.value}"');
  written.push("request.closed", "request.cancelled");
  expect([...new Set(written)].sort()).toEqual(Object.keys(AUDIT_ACTIONS).sort());
});

it("names who did it and links to the page", () => {
  expect(actorLabel({ actor_name: "Ada", actor_kind: "user" })).toBe("Ada");
  expect(actorLabel({ actor_name: null, actor_kind: "family" })).toBe("Una famiglia");
  expect(actorLabel({ actor_name: null, actor_kind: "user" })).toBe("Account cancellato");
  const entry = { action: "caregiver.viewed", entity_type: "caregiver", entity_id: "1" };
  expect(entityHref(entry)).toBe("/operatore/badanti/1");
  expect(entityHref({ ...entry, action: "privacy.caregiver_erased" })).toBeNull();
  expect(entityHref({ ...entry, entity_type: "match" })).toBeNull();
});
