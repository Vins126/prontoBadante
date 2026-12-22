import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, it } from "vitest";

/** Staff pages, read as source: these rules are about every page, the next ones included. */
const SRC = join(process.cwd(), "src");
const FOLDERS = [
  "app/admin",
  "app/operatore",
  "components/admin",
  "components/caregiver-review",
  "components/match",
  "components/requests",
];
const files = FOLDERS.flatMap((folder) =>
  readdirSync(join(SRC, folder), { recursive: true, encoding: "utf8" })
    .filter((name) => name.endsWith(".tsx") && !name.endsWith(".test.tsx"))
    .map((name) => ({
      name: `${folder}/${name}`,
      source: readFileSync(join(SRC, folder, name), "utf8"),
    })),
);

it("finds the staff pages", () => {
  expect(files.length).toBeGreaterThan(10);
});

it.each(files)("$name goes back with BackLink and says AI, not LLM", ({ source }) => {
  expect(source).not.toMatch(/\bArrowLeft\b/);
  // `LLM_MODE` is the name of a setting: whoever runs the system must type it as it is.
  expect(source).not.toMatch(/\bLLM\b/);
});

it.each(files.filter(({ source }) => source.includes("<main")))(
  "$name has the width of every other staff page",
  ({ source }) => {
    for (const [main] of source.matchAll(/<main[^>]*>/g)) {
      expect(main).toMatch(/max-w-6xl/);
      expect(main).toMatch(/px-4 py-8 .*sm:px-6/);
    }
  },
);
