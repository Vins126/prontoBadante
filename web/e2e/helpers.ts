import { createHmac } from "node:crypto";

import { expect, type Browser, type Page } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
export const MAILPIT_URL = process.env.E2E_MAILPIT_URL ?? "http://localhost:8025";
/** DEMO_PASSWORD of `.env.example`: synthetic staff accounts only. */
export const DEMO_PASSWORD = process.env.DEMO_PASSWORD ?? "demo-password-123";

/** Seed-42 requests (stable uuid5 ids, see api/app/synthetic/load.py), both with 3 candidates. */
export const REQUEST_FOR_WEIGHTS = "fe672150-ccb1-5e61-94ef-40f7cbb83836";
export const REQUEST_FOR_PLACEMENT = "a1ff5348-54b5-5450-8d5c-ed3d2ab762c3";
/** Seed-42 request that no caregiver can take: the closest ones differ only in the hours. */
export const REQUEST_WITHOUT_MATCH = "2319d5ef-c1af-57fd-b528-e19a30b0e53b";

// ---- TOTP (RFC 6238, SHA-1, 6 digits, 30 s), as the staff authenticator app would do.

function base32(secret: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const char of secret.replace(/=+$/, "").toUpperCase()) {
    bits += alphabet.indexOf(char).toString(2).padStart(5, "0");
  }
  const bytes: number[] = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) bytes.push(parseInt(bits.slice(i, i + 8), 2));
  return Buffer.from(bytes);
}

function totp(secret: string, at = Date.now()): string {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30_000)));
  const hmac = createHmac("sha1", base32(secret)).update(counter).digest();
  const offset = hmac[19] & 15;
  return String((hmac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

const secrets = new Map<string, string>();
const lastCode = new Map<string, string>();

/** A code not used yet by this account: the API refuses a code twice (A2). */
async function freshCode(email: string): Promise<string> {
  const secret = secrets.get(email)!;
  let code = totp(secret);
  while (code === lastCode.get(email)) {
    await new Promise((resolve) => setTimeout(resolve, 1_000));
    code = totp(secret);
  }
  lastCode.set(email, code);
  return code;
}

/** Signs a demo staff account in, enrolling TOTP the first time. Returns a page in its area. */
export async function staffLogin(browser: Browser, email: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Accedi" }).click();

  const main = page.locator("main:visible");
  if (!secrets.has(email)) {
    await expect(main.getByRole("heading", { name: "Configura autenticazione 2FA" })).toBeVisible();
    await main.getByText("Non riesci a scansionare il codice QR?").click();
    const secret = (await main.innerText()).match(/[A-Z2-7]{16,}/)?.[0];
    expect(secret, "manual TOTP key shown").toBeTruthy();
    secrets.set(email, secret!);
  }
  await main.getByLabel(/Codice di verifica/).fill(await freshCode(email));
  await main.locator("button[type=submit]").click();
  await page.waitForURL(/\/(operatore|admin)/);
  return page;
}

// ---- Forms: the family and caregiver forms hide the native inputs behind styled labels.

/** Ticks a checkbox or radio by its label, through the DOM like a click on its label. */
export async function tick(page: Page, label: string | RegExp): Promise<void> {
  const box = page.locator("main:visible").getByLabel(label).first();
  if (!(await box.isChecked())) await box.evaluate((el: HTMLElement) => el.click());
  await expect(box).toBeChecked();
}

// ---- Mailpit (every email sent by the stack lands there).

interface MailSummary {
  ID: string;
  Subject: string;
  To: { Address: string }[];
}

export async function waitForEmail(page: Page, to: string, subject: RegExp): Promise<string> {
  let found: MailSummary | undefined;
  await expect
    .poll(
      async () => {
        const res = await page.request.get(`${MAILPIT_URL}/api/v1/messages?limit=200`);
        const body = (await res.json()) as { messages: MailSummary[] };
        found = body.messages.find(
          (m) => m.To.some((t) => t.Address === to) && subject.test(m.Subject),
        );
        return Boolean(found);
      },
      { timeout: 30_000, message: `email to ${to} matching ${subject}` },
    )
    .toBe(true);
  const res = await page.request.get(`${MAILPIT_URL}/api/v1/message/${found!.ID}`);
  return ((await res.json()) as { Text: string }).Text;
}

// ---- Accessibility: axe-core in the real browser (contrast included).

const AXE_PATH = require.resolve("axe-core/axe.min.js");

export async function expectNoSeriousA11yViolations(page: Page, where: string): Promise<void> {
  await page.addScriptTag({ path: AXE_PATH });
  const violations = await page.evaluate(async () => {
    // A button that has just been enabled is still fading in: axe would measure its half colours.
    await Promise.allSettled(
      document
        .getAnimations()
        .filter((animation) => animation instanceof CSSTransition)
        .map((animation) => animation.finished),
    );
    // @ts-expect-error axe is injected above
    const result = await window.axe.run(document, { resultTypes: ["violations"] });
    return (result.violations as { id: string; impact: string; nodes: { html: string }[] }[])
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id}: ${v.nodes[0]?.html}`);
  });
  expect(violations, `axe on ${where}`).toEqual([]);
}
