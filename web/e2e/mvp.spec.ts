/**
 * The MVP end to end (spec I1), against the running stack with seed-42 data and replayed LLM
 * answers. Scenarios share the database, so they run in order: the matching ones use requests
 * whose replayed prompts assume the seeded caregivers, so the new caregiver is approved last.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  API_URL,
  REQUEST_FOR_PLACEMENT,
  REQUEST_FOR_WEIGHTS,
  REQUEST_WITHOUT_MATCH,
  expectNoSeriousA11yViolations,
  staffLogin,
  tick,
  waitForEmail,
} from "./helpers";

test.describe.configure({ mode: "serial" });

const FAMILY_EMAIL = "e2e.famiglia@example.org";
const CAREGIVER_EMAIL = "e2e.badante@example.org";

async function next(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Avanti" }).click();
}

test("1. a family fills in the form, opens the status page from the email and cancels", async ({
  page,
}) => {
  await page.goto("/richiesta");
  const main = page.locator("main:visible");
  await expect(main.getByText("Domanda 1 di 15")).toBeVisible();
  await expectNoSeriousA11yViolations(page, "family form, first question");

  await tick(page, "Per un genitore");
  await next(page);
  await main.getByLabel(/^Nome/).fill("Teresa");
  await main.getByLabel(/Anno di nascita/).fill("1940");
  await next(page);
  await main.getByRole("button", { name: /scelgo solo il comune/ }).click(); // no map server in CI
  await main.getByRole("combobox").fill("Bolo");
  await main.getByRole("option", { name: /^Bologna \(BO\)/ }).click();
  await next(page);
  await tick(page, "Cucinare");
  await tick(page, /Compagnia e ascolto/);
  await next(page);
  await tick(page, /Di giorno/);
  await next(page);
  for (const day of ["Lunedì", "Mercoledì", "Venerdì"]) await tick(page, day);
  await main.getByLabel(/Orario di inizio/).selectOption("09:00");
  await main.getByLabel(/Orario di fine/).selectOption("13:00");
  await next(page);
  await main.getByLabel(/Data di inizio/).fill("2027-02-01");
  await next(page);
  await tick(page, "Italiano");
  await next(page);
  await tick(page, "Povera di sale");
  await next(page);
  for (const question of [/animali in casa/, /che fuma/, /guidare/]) {
    await expect(main.getByRole("group", { name: question }).getByLabel("No")).toBeChecked();
  }
  await next(page);
  await next(page); // intimate care preference: optional
  await next(page); // free text: optional
  await main.getByLabel(/Il tuo nome/).fill("Giulia");
  await main.getByLabel(/Il tuo cognome/).fill("Prova");
  await main.getByLabel(/La tua email/).fill(FAMILY_EMAIL);
  await next(page);
  await tick(page, /Acconsento al trattamento/);
  await next(page);

  await expect(main.getByRole("heading", { name: /Controlla le tue risposte/ })).toBeVisible();
  await expectNoSeriousA11yViolations(page, "family form, summary");
  await main.getByRole("button", { name: "Invia richiesta" }).click();
  await expect(main.getByRole("heading", { name: "Richiesta inviata" })).toBeVisible();
  await expectNoSeriousA11yViolations(page, "family form, sent");

  const text = await waitForEmail(page, FAMILY_EMAIL, /link personale/);
  const link = text.match(/https?:\/\/\S+\/richiesta\/stato\?token=\S+/)?.[0];
  expect(link, "personal link in the email").toBeTruthy();
  await page.goto(link!);
  await expect(page.locator("main:visible")).toContainText("Ricevuta");
  await expectNoSeriousA11yViolations(page, "family status page");

  // The family changes its mind: two steps, then nothing is left to cancel.
  await main.getByRole("button", { name: "Annulla la richiesta" }).click();
  await expectNoSeriousA11yViolations(page, "family cancellation");
  await main.getByRole("button", { name: "Sì, annulla la richiesta" }).click();
  await expect(main.getByRole("heading", { name: "Annullata" })).toBeVisible();
  await expect(main.getByRole("button", { name: "Annulla la richiesta" })).toHaveCount(0);
});

for (const viewport of [
  { width: 390, height: 844 },
  { width: 1280, height: 800 },
]) {
  test(`the home page shows both paths without scrolling at ${viewport.width}x${viewport.height}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/");
    for (const name of ["Cerco una badante", "Sono una badante", "Controlla la tua richiesta"]) {
      await expect(page.getByRole("link", { name })).toBeInViewport({ ratio: 1 });
    }
    const wider = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(wider).toBe(0);
    await expectNoSeriousA11yViolations(page, "home page");
    await page.getByRole("link", { name: "Privacy" }).click();
    await expect(page.getByRole("heading", { name: /I tuoi dati/ })).toBeVisible();
    await expectNoSeriousA11yViolations(page, "privacy page");
  });
}

test("a person leaves only name and phone, the operator calls and the data is deleted", async ({
  page,
  browser,
}) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("/richiesta");
  const main = page.locator("main:visible");
  await main.getByRole("button", { name: "Chiamatemi" }).click();
  await main.getByLabel(/Il tuo nome/).fill("Rosina");
  await main.getByLabel(/numero di telefono/).fill("000 5550001");
  await expectNoSeriousA11yViolations(page, "callback form");
  await main.getByRole("button", { name: "Chiamatemi" }).click();
  await expect(main.getByRole("heading", { name: "Ti chiamiamo noi" })).toBeVisible();
  await expectNoSeriousA11yViolations(page, "callback sent");

  const operator = await staffLogin(browser, "operatore@example.org");
  const queue = operator.locator("main:visible");
  await expect(queue.getByRole("heading", { name: "Da richiamare (1)" })).toBeVisible();
  await expect(queue.getByRole("link", { name: "+390005550001" })).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "people to call back");
  await queue.getByRole("button", { name: "Ho chiamato Rosina" }).click();
  await queue.getByRole("button", { name: "Sì, ho chiamato" }).click();
  await expect(queue.getByText("Nome e telefono di Rosina cancellati.")).toBeVisible();
  expect(await (await operator.request.get(`${API_URL}/callbacks`)).json()).toEqual([]);
});

test("a family saves the form, closes the tab and continues from the same question", async ({
  context,
}) => {
  const first = await context.newPage();
  await first.goto("/richiesta");
  await tick(first, "Per un genitore");
  await next(first);
  await first.getByLabel(/^Nome/).fill("Teresa");
  await first.getByRole("button", { name: "Continua più tardi" }).click();
  await expectNoSeriousA11yViolations(first, "continue later");
  await first.getByRole("button", { name: "Salva su questo dispositivo" }).click();
  await expect(first.getByRole("heading", { name: "Le risposte sono salvate" })).toBeVisible();
  await first.close();

  const second = await context.newPage();
  await second.goto("/richiesta");
  await expect(
    second.getByRole("heading", { name: "Vuoi continuare la richiesta?" }),
  ).toBeVisible();
  await expectNoSeriousA11yViolations(second, "saved answers found");
  await second.getByRole("button", { name: "Continua da dove eri" }).click();
  await expect(second.getByLabel(/^Nome/)).toHaveValue("Teresa");
  await second.getByRole("button", { name: "Risposte salvate" }).click();
  await second.getByRole("button", { name: "Cancella le risposte salvate" }).click();
  await second.close();

  const third = await context.newPage();
  await third.goto("/richiesta");
  await expect(third.getByText(/Domanda 1 di/)).toBeVisible();
});

test("the family form fits a phone and shows typed text as large as its labels", async ({
  page,
}) => {
  await page.goto("/richiesta");
  const main = page.locator("main:visible");
  await tick(page, "Per un genitore");
  await next(page);
  const fontSize = (el: HTMLElement) => getComputedStyle(el).fontSize;
  const name = main.getByLabel(/^Nome/);
  expect(await name.evaluate(fontSize)).toBe(
    await main.locator("label[for=recipient-first-name]").evaluate(fontSize),
  );
  await name.fill("Teresa");
  await main.getByLabel(/Anno di nascita/).fill("1940");
  await next(page);
  await main.getByRole("button", { name: /scelgo solo il comune/ }).click(); // no map server in CI
  await main.getByRole("combobox").fill("Bolo");
  await main.getByRole("option", { name: /^Bologna \(BO\)/ }).click();
  await next(page);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(main.getByText("Domanda 4 di 15")).toBeVisible();
  const overflow = await main.locator("form").evaluate(
    (form) =>
      // The questions only: the bar with the buttons is as wide as the page on purpose.
      Math.max(
        ...[...form.querySelectorAll("fieldset *")].map((el) => el.getBoundingClientRect().right),
      ) - form.getBoundingClientRect().right,
  );
  expect(overflow).toBeLessThanOrEqual(1);
});

for (const viewport of [
  { width: 390, height: 844 },
  { width: 1280, height: 800 },
]) {
  test(`every question shows its buttons without scrolling at ${viewport.width}x${viewport.height}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/richiesta");
    // A complete saved draft: live-in care also has the question about the room.
    const steps = 16;
    await page.evaluate(() => {
      const draft = {
        relationship: "child",
        recipientFirstName: "Teresa",
        recipientBirthYear: "1940",
        municipality: { istat_code: "037006", name: "Bologna", province: "BO", cap: "40121" },
        functionalNeeds: ["cooking"],
        careType: "live_in",
        weekdays: [1, 2],
        periodStart: "2099-02-01",
        privateRoomAvailable: true,
        requesterFirstName: "Giulia",
        requesterLastName: "Prova",
        requesterEmail: "e2e.famiglia@example.org",
        requesterPhone: "+39 000 1234567",
        prefersPhoneCall: true,
        consentHealthData: true,
      };
      sessionStorage.setItem(
        "pb:family-request-draft:v1",
        JSON.stringify({ version: 1, step: "relationship", draft }),
      );
    });
    await page.reload();
    const main = page.locator("main:visible");
    for (let question = 1; question < steps; question++) {
      await expect(main.getByText(`Domanda ${question} di ${steps}`)).toBeVisible();
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      await expect(main.getByRole("heading", { level: 2 })).toBeInViewport({ ratio: 1 });
      await expect(main.getByRole("button", { name: "Avanti" })).toBeInViewport({ ratio: 1 });
      const wider = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(wider).toBe(0);
      await expectNoSeriousA11yViolations(page, `family form, question ${question}`);
      // Leave the page scrolled down: the next question must start from its top.
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await next(page);
    }
    await expect(main.getByRole("button", { name: "Invia richiesta" })).toBeInViewport({
      ratio: 1,
    });
  });
}

for (const viewport of [
  { width: 390, height: 844 },
  { width: 1280, height: 800 },
]) {
  test(`every caregiver step shows its buttons and readable text at ${viewport.width}x${viewport.height}`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/candidatura");
    const main = page.locator("main:visible");
    for (let step = 1; step <= 8; step++) {
      const state = {
        languages: [{ language: "it", level: "native" }],
        qualifications: [{ type: "oss", issuer: "Ente demo", issued_on: "2020-06-15" }],
        availabilities: [{ type: "day", weekdays: [1, 2] }],
        skills: { household: { selected: true, years_experience: "3" } },
      };
      await page.evaluate(
        (draft) => sessionStorage.setItem("pb:caregiver-application-draft:v1", draft),
        JSON.stringify({ step, state }),
      );
      await page.reload();
      await expect(main.getByText(`Passo ${step} di 8`)).toBeVisible();
      if (step === 4) await expect(main.getByRole("checkbox").first()).toBeAttached();
      const next = step < 8 ? "Avanti" : "Invia candidatura";
      await expect(main.getByRole("button", { name: next })).toBeInViewport({ ratio: 1 });
      const { wider, small } = await page.evaluate(() => ({
        wider: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        small: [...document.querySelectorAll("main *")]
          .filter((el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.nodeValue?.trim()))
          .filter((el) => parseFloat(getComputedStyle(el).fontSize) < 16)
          .map((el) => el.textContent),
      }));
      expect(wider).toBe(0);
      expect(small).toEqual([]);
      await expectNoSeriousA11yViolations(page, `caregiver form, step ${step}`);
    }
  });
}

test("the caregiver form fits a phone in every language", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/candidatura");
  const main = page.locator("main:visible");
  const state = {
    qualifications: [{ type: "oss", issuer: "Ente demo", issued_on: "2020-06-15" }],
    availabilities: [{ type: "night", weekdays: [1, 2] }],
    skills: { household: { selected: true, years_experience: "3" } },
  };
  for (let step = 1; step <= 8; step++) {
    await page.evaluate(
      (draft) => sessionStorage.setItem("pb:caregiver-application-draft:v1", draft),
      JSON.stringify({ step, state }),
    );
    await page.reload();
    if (step === 4) await expect(main.getByRole("checkbox").first()).toBeAttached();
    for (const locale of ["en", "ro", "uk", "es"]) {
      await main.getByLabel("Language / Lingua").selectOption(locale);
      await expect(main.locator(`[lang="${locale}"]:not(option)`)).toBeVisible();
      const wider = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(wider, `step ${step} in ${locale}`).toBe(0);
    }
    await expectNoSeriousA11yViolations(page, `caregiver form in Spanish, step ${step}`);
  }
});

test("4. the admin changes the weights and the next match uses the new version", async ({
  browser,
}) => {
  const admin = await staffLogin(browser, "admin@example.org");
  await admin.goto("/admin");
  const main = admin.locator("main:visible");
  await main.getByLabel("Competenze").fill("0.3");
  await main.getByLabel("Esperienza").fill("0.1");
  await main.getByRole("button", { name: "Salva nuova versione" }).click();
  await expect
    .poll(async () => (await (await admin.request.get(`${API_URL}/admin/weights`)).json()).version)
    .toBe(2);

  const operator = await staffLogin(browser, "operatore@example.org");
  const matchId = await startMatch(operator, REQUEST_FOR_WEIGHTS);
  const match = await (await operator.request.get(`${API_URL}/matches/${matchId}`)).json();
  expect(match.weights_version).toBe(2);
  expect(match.candidates).toHaveLength(3);
});

test("3. the operator runs the match, the caregiver says yes, the operator sends the proposal and records the answer", async ({
  browser,
}) => {
  const operator = await staffLogin(browser, "operatore@example.org");
  await startMatch(operator, REQUEST_FOR_PLACEMENT);
  const main = operator.locator("main:visible");

  // The recorded answers of the real model, not the rules of the demo.
  await expect(
    main.getByText("Proposta generata con AI: verifica prima di inviare."),
  ).toBeVisible();
  const choices = main.getByRole("button", { name: /^Scegli / });
  await expect(choices).toHaveCount(3);
  await expect(main.getByText(/^Persona assistita:/)).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "comparison of the caregivers");

  // The reasons open from the keyboard.
  const why = main.getByRole("table").locator("details").first();
  await why.locator("summary").focus();
  await operator.keyboard.press("Enter");
  await expect(why).toHaveAttribute("open", "");

  // On a phone the table stacks, and screen readers still find its headers.
  const desktop = operator.viewportSize()!;
  await operator.setViewportSize({ width: 390, height: 844 });
  const wider = await operator.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(wider).toBe(0);
  await expect(main.getByRole("columnheader")).toHaveCount(3);
  await expect(main.getByRole("rowheader", { name: "Da verificare" })).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "comparison on a phone");
  await operator.setViewportSize(desktop);

  const chosen = (await choices.first().innerText()).replace(/^Scegli /, "");
  expect(chosen).toMatch(/^\S+ \S+/);
  await choices.first().click();
  await main.getByLabel(/Nota per la famiglia/).fill("Disponibile da febbraio, colloquio in sede.");
  await main.getByRole("button", { name: "Conferma la scelta" }).click();

  // The caregiver comes first: she answers from her email, without an account.
  await expect(main.getByRole("button", { name: /famiglia/ })).toHaveCount(0);
  await main.getByRole("button", { name: "Chiedi per email" }).click();
  await expect(main.getByText(/Non ha ancora risposto/)).toBeVisible();
  // axe would measure the notices half transparent while they fade.
  await expect(operator.locator("[data-sonner-toast]")).toHaveCount(0);
  await expectNoSeriousA11yViolations(operator, "waiting for the caregiver");
  const match = await (
    await operator.request.get(`${API_URL}/matches/${operator.url().split("/").at(-1)}`)
  ).json();
  const caregiverId = match.candidates.find(
    (c: { id: string }) => c.id === match.selected_candidate_id,
  ).caregiver_id;
  const caregiver = await (
    await operator.request.get(`${API_URL}/caregivers/${caregiverId}`)
  ).json();
  const question = await waitForEmail(operator, caregiver.email, /proposta di lavoro/);
  const phone = await browser.newPage({ viewport: { width: 375, height: 740 } });
  await phone.goto(question.match(/https?:\/\/\S+\/proposta#\S+/)![0]);
  await expect(phone.getByRole("heading", { name: "Sei disponibile?" })).toBeVisible();
  await expectNoSeriousA11yViolations(phone, "caregiver proposal");
  expect(
    await phone.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBe(true);
  await phone.getByRole("button", { name: "Sì, sono disponibile" }).click();
  await expect(phone.getByRole("heading", { name: /registrato il tuo sì/ })).toBeVisible();
  await phone.reload(); // one answer per link
  await expect(phone.getByRole("alert").filter({ hasText: /non è più aperta/ })).toBeVisible();
  await phone.close();

  await main.getByRole("button", { name: "Controlla se ha risposto" }).click();
  await main.getByRole("button", { name: /Invia alla famiglia per email/ }).click();
  await expect(main.getByText(/Cosa ha risposto la famiglia/)).toBeVisible();

  const request = await (
    await operator.request.get(`${API_URL}/requests/${REQUEST_FOR_PLACEMENT}`)
  ).json();
  const email = await waitForEmail(operator, request.requester.email, /Proposta di assistenza/);
  expect(email).toContain(chosen.split(" ")[0]);
  expect(email).toContain("Disponibile da febbraio");
  expect(email).not.toContain(chosen); // first name only, never the surname

  // The family answers from its page, after the code sent by email.
  const family = await browser.newPage({ viewport: { width: 375, height: 740 } });
  await family.goto(email.match(/https?:\/\/\S+\/richiesta\/stato\?token=\S+/)![0]);
  const page = family.locator("main:visible");
  await expect(page.getByRole("button", { name: "Leggi e rispondi" })).toBeVisible();
  await expect(page).not.toContainText(chosen.split(" ")[0]); // nothing before the code
  await page.getByRole("button", { name: "Leggi e rispondi" }).click();
  const codeEmail = await waitForEmail(operator, request.requester.email, /codice di verifica/);
  await expectNoSeriousA11yViolations(family, "code for the proposal");
  // The card hides what sticks out, so the width of the page would not tell.
  expect(
    await page
      .locator("form:has(#proposal-code)")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await page.getByLabel("Codice").fill(codeEmail.match(/\b\d{6}\b/)![0]);
  await page.getByRole("button", { name: "Continua" }).click();
  await expect(page.getByText("Disponibile da febbraio, colloquio in sede.")).toBeVisible();
  await expect(page).not.toContainText(chosen);
  await expect(page.getByText(/da [\d.]+ a [\d.]+ euro al mese/)).toBeVisible();
  await expectNoSeriousA11yViolations(family, "proposal for the family");
  expect(
    await family.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBe(true);
  await page.getByRole("button", { name: "Accetto", exact: true }).click();
  await page.getByRole("button", { name: "Sì, accetto" }).click();
  await expect(page.getByRole("heading", { name: /^Hai accettato/ })).toBeVisible();
  await family.close();

  // The operator confirms: only now the placement starts.
  await operator.goto("/operatore");
  await main.getByRole("button", { name: /In attesa della famiglia/ }).click();
  await expect(main.getByText("La famiglia ha accettato").first()).toBeVisible();
  await operator.goBack();
  await expect(main.getByText(/ha accettato dalla sua pagina/)).toBeVisible();
  await main.getByRole("button", { name: "La famiglia ha accettato" }).click();
  await expect(main.getByRole("button", { name: "Va tutto bene" })).toBeVisible();

  // She goes on holiday: a new request with the same needs, ready to be searched.
  await operator.goto(`/operatore/richieste/${REQUEST_FOR_PLACEMENT}`);
  const inDays = (days: number) =>
    new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
  await main.getByLabel("Dal", { exact: true }).fill(inDays(30));
  await main.getByLabel("Al", { exact: true }).fill(inDays(43));
  await expectNoSeriousA11yViolations(operator, "replacement");
  await main.getByRole("button", { name: "Trova una sostituta" }).click();
  await expect(main.getByText(/cerca una sostituta per un periodo/)).toBeVisible();
  await expect(main.getByRole("button", { name: "Trova badanti" })).toBeEnabled();
  await main.getByRole("link", { name: "Apri la prima richiesta" }).click();
  await expect(main.getByRole("list", { name: "Sostituzioni" })).toContainText("per un periodo");
});

test("the operator finds a request by the name of the family, on a computer and on a phone", async ({
  browser,
}) => {
  const operator = await staffLogin(browser, "operatore@example.org");
  await operator.goto("/operatore");
  const main = operator.locator("main:visible");
  const rows = main.getByRole("list", { name: /^Elenco delle richieste/ }).getByRole("listitem");
  const toCall = main.getByRole("button", { name: /^\d+ Da chiamare$/ });
  await expect(toCall).toHaveAttribute("aria-pressed", "true");
  await expect(rows.first()).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "operator queue");

  const { requester } = await (
    await operator.request.get(`${API_URL}/requests/${REQUEST_WITHOUT_MATCH}`)
  ).json();
  const name = `${requester.first_name} ${requester.last_name}`;
  await main.getByRole("searchbox").fill(name);
  await main.getByRole("button", { name: "Cerca", exact: true }).click();
  await expect(main.getByRole("heading", { name: `Risultati per «${name}»` })).toBeVisible();

  await operator.setViewportSize({ width: 360, height: 740 });
  const wider = await operator.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(wider).toBe(0);
  await expectNoSeriousA11yViolations(operator, "operator queue on a phone");
  await main.locator(`a[href$="${REQUEST_WITHOUT_MATCH}"]`).click();
  await operator.waitForURL(`**/operatore/richieste/${REQUEST_WITHOUT_MATCH}`);

  // The diary, still on the phone: a note, and the request becomes theirs.
  const page = operator.locator("main:visible");
  const diary = page.getByRole("list", { name: /^Diario/ });
  await page.getByLabel("Nuova nota").fill("Nota di prova: richiamare la figlia lunedì");
  await page.getByRole("button", { name: "Salva la nota" }).click();
  await expect(diary.getByText("Nota di prova: richiamare la figlia lunedì")).toBeVisible();
  const followedBy = page.getByLabel("Chi segue la richiesta");
  const me = followedBy.locator("option", { hasText: "(tu)" });
  await followedBy.selectOption(await me.getAttribute("value"));
  await page.getByRole("button", { name: "Affida" }).click();
  await expect(diary.getByText(/^Richiesta affidata a /)).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "request with its diary on a phone");
  await operator.goto("/operatore");
  await main.getByRole("checkbox", { name: "Solo le mie" }).check();
  await expect(rows).toHaveCount(1);
  await expect(main.locator(`a[href$="${REQUEST_WITHOUT_MATCH}"]`)).toBeVisible();
});

test("5. nobody fits: the operator proposes the closest caregiver and edits the request", async ({
  browser,
}) => {
  const operator = await staffLogin(browser, "operatore@example.org");
  await openSearch(operator, REQUEST_WITHOUT_MATCH);
  const main = operator.locator("main:visible");
  const choices = main.getByRole("checkbox", { name: /^Proponi / });
  await expect(choices).toHaveCount(3, { timeout: 60_000 });
  await expect(main.getByText("Giorni e orari").first()).toBeVisible();
  await choices.first().check();
  await expectNoSeriousA11yViolations(operator, "search with no result");

  // Why not another caregiver? Each requirement, asked and offered.
  await main.getByText("Perché non un'altra badante?").click();
  await main.getByLabel("Nome o cognome della badante").fill("a");
  await main.getByRole("search").getByRole("button", { name: "Cerca" }).click();
  await main.getByRole("list", { name: "Badanti trovate" }).getByRole("button").first().click();
  const checks = main.getByRole("list", { name: "Requisiti" }).getByRole("listitem");
  await expect(checks).toHaveCount(9);
  await expect(checks.filter({ hasText: "non basta" })).not.toHaveCount(0);
  const wide = operator.viewportSize()!;
  await operator.setViewportSize({ width: 390, height: 844 });
  expect(
    await operator.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ),
  ).toBe(0);
  await expectNoSeriousA11yViolations(operator, "why not her, on a phone");
  await operator.setViewportSize(wide);
  await main.getByRole("button", { name: "Invia per email" }).click();
  await expect(main.getByText(/Ultimo contatto: email/)).toBeVisible();

  const url = `${API_URL}/requests/${REQUEST_WITHOUT_MATCH}`;
  const request = await (await operator.request.get(url)).json();
  expect(request.status).toBe("in_review");
  const email = await waitForEmail(operator, request.requester.email, /Alternative/);
  expect(email).toContain("Giorni e orari: richiesto");

  // The family agrees to the hours of the closest caregiver.
  await main.getByRole("button", { name: "Modifica la richiesta" }).click();
  await main.getByLabel("Sabato").uncheck();
  await expectNoSeriousA11yViolations(operator, "edit of the request");
  const before = operator.url();
  await main.getByRole("button", { name: "Salva e cerca di nuovo" }).click();
  await operator.waitForURL((next) => next.href !== before && next.pathname.includes("/match/"));
  const found = await (await operator.request.get(`${url}/alternatives`)).json();
  expect(found.matching_now).toBeGreaterThan(0);

  // Nobody recorded answers for the edited request: the demo judges it by rules, and says so.
  await expect(main.getByText(/scritti da regole fisse/)).toBeVisible({ timeout: 60_000 });
  await expect(main.getByRole("button", { name: /^Scegli / }).first()).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "proposals written by rules");
});

test("2. a caregiver applies and the operator approves the application", async ({
  page,
  browser,
}) => {
  await page.goto("/candidatura");
  const main = page.locator("main:visible");
  await main.getByLabel(/^Nome/).fill("Elena");
  await main.getByLabel(/^Cognome/).fill("Provadati");
  await main.getByLabel(/Data di nascita/).fill("1980-05-04");
  await tick(page, "Donna");
  await main.getByLabel(/^Email/).fill(CAREGIVER_EMAIL);
  await main.getByLabel(/^Telefono/).fill("+39 000 7654321");
  await main.getByLabel(/^Password/).fill("badante-e2e-password-1");
  await next(page);
  await main.getByRole("button", { name: /scelgo solo il comune/ }).click(); // no map server in CI
  await main.getByLabel(/Comune di residenza/).fill("Imola");
  await main.getByRole("option", { name: /^Imola \(BO\)/ }).click();
  await main.getByLabel(/Raggio massimo/).fill("15");
  await next(page);
  await main.getByLabel(/^Lingua/).selectOption({ label: "Italiano" });
  await main.getByLabel(/^Livello/).selectOption({ label: "Madrelingua" });
  await next(page);
  for (const skill of ["Igiene e cura della persona", "Compagnia e relazione", "Cura della casa"]) {
    await tick(page, skill);
  }
  await next(page);
  await main.getByRole("button", { name: "Aggiungi una qualifica" }).click();
  await main
    .getByLabel(/Tipo di qualifica/)
    .selectOption({ label: "OSS (Operatore Socio-Sanitario)" });
  await main.getByLabel(/^Ente/).fill("Ente di formazione demo");
  await main.getByLabel(/Data di rilascio/).fill("2020-06-15");
  await next(page);
  await tick(page, "Di giorno");
  await main.getByRole("button", { name: "Da lunedì a venerdì" }).click();
  await expect(main.getByLabel("Orario di inizio")).toHaveValue("08:00");
  await expect(main.getByLabel("Orario di fine")).toHaveValue("14:00");
  await main.getByLabel(/Disponibile dal/).fill("2027-01-15");
  await next(page);
  await tick(page, /Ho letto e accetto l'informativa/);
  await next(page);
  await main.getByRole("button", { name: "Invia candidatura" }).click();
  await expect(main.getByRole("heading", { name: /Grazie, Elena/ })).toBeVisible();

  const operator = await staffLogin(browser, "operatore@example.org");
  await operator.goto("/operatore/badanti");
  const list = operator.locator("main:visible");
  await list.getByRole("link", { name: /Elena Provadati/ }).click();
  const detail = operator.locator("main:visible");
  await expect(detail.getByRole("heading", { name: "Elena Provadati" })).toBeVisible();
  const approve = detail.getByRole("button", { name: "Approva" });
  await expect(approve).toBeDisabled(); // no verified qualification yet
  await detail.getByRole("button", { name: /^Verifica/ }).click();
  await approve.click();
  await detail.getByLabel(/Livello CCNL/).selectOption({ label: "CS" });
  await detail.getByRole("button", { name: "Conferma decisione" }).click();
  await expect(detail.getByText("Attiva", { exact: true }).first()).toBeVisible();
  const approved = await waitForEmail(page, CAREGIVER_EMAIL, /il tuo profilo è attivo/);
  expect(approved).toMatch(/\/badante\s/);

  // Her own page, on a phone: a new distance and a new skill, which the operator then checks.
  await page.setViewportSize({ width: 375, height: 740 });
  await main.getByRole("link", { name: "Vai al tuo profilo" }).click();
  await page.getByLabel("Email").fill(CAREGIVER_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill("badante-e2e-password-1");
  await page.getByRole("button", { name: "Accedi" }).click();
  await page.waitForURL(/\/badante$/);
  await expect(main.getByText("Attivo", { exact: true })).toBeVisible();
  await expectNoSeriousA11yViolations(page, "caregiver page");
  await main.getByRole("button", { name: "Modifica zona e spostamenti" }).click();
  await main.getByLabel(/Raggio massimo/).fill("40");
  await expectNoSeriousA11yViolations(page, "caregiver page, zone form");
  await main.getByRole("button", { name: "Salva" }).click();
  await expect(main.getByText("Fino a 40 km")).toBeVisible();
  await main.getByRole("button", { name: "Modifica competenze" }).click();
  await tick(page, "Mobilizzazione e trasferimenti");
  await page.reload(); // what is being written stays
  await expect(main.getByLabel("Mobilizzazione e trasferimenti").first()).toBeChecked();
  await main.getByRole("button", { name: "Salva" }).click();
  await expect(main.getByText(/controllerà le competenze/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  await page.goto("/operatore/badanti");
  await expect(page.getByRole("heading", { name: "Accesso non autorizzato" })).toBeVisible();

  await operator.reload();
  await expect(detail.getByText(/Raggio di 40 km/)).toBeVisible();
  await expectNoSeriousA11yViolations(operator, "caregiver with changed skills");
  await detail.getByRole("button", { name: "Modifica contatti e raggio" }).click();
  await expectNoSeriousA11yViolations(operator, "contacts form");
  await detail.getByRole("button", { name: "Annulla" }).click();
  await detail.getByRole("button", { name: "Ho controllato le competenze" }).click();
  await expect(detail.getByText("Competenze segnate come controllate.")).toBeVisible();
});

test("the caregiver forgets the password and chooses a new one from the email", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("/login");
  await page.getByRole("link", { name: "Password dimenticata?" }).click();
  await page.waitForURL(/\/login\/password$/);
  const main = page.locator("main:visible");
  await main.getByLabel("Email").fill(CAREGIVER_EMAIL);
  await expectNoSeriousA11yViolations(page, "forgotten password");
  await main.getByRole("button", { name: "Mandami il link" }).click();
  await expect(main.getByRole("heading", { name: "Controlla la posta" })).toBeVisible();

  const email = await waitForEmail(page, CAREGIVER_EMAIL, /nuova password/);
  await page.goto(email.match(/https?:\/\/\S+/)![0]);
  await main.getByLabel("Nuova password").fill("badante-e2e-password-2");
  await expectNoSeriousA11yViolations(page, "new password");
  await main.getByRole("button", { name: "Salva la password" }).click();
  await main.getByRole("link", { name: "Vai all'accesso" }).click();
  await main.getByLabel("Email").fill(CAREGIVER_EMAIL);
  await main.getByLabel("Password", { exact: true }).fill("badante-e2e-password-2");
  await main.getByRole("button", { name: "Accedi" }).click();
  await page.waitForURL(/\/badante$/);
});

test("the admin gives a family its data and erases it", async ({ browser }) => {
  const admin = await staffLogin(browser, "admin@example.org");
  await admin.goto(`/operatore/richieste/${REQUEST_FOR_WEIGHTS}`);
  await admin.getByLabel("Motivo").selectOption("no_longer_needed");
  await admin.getByRole("button", { name: "Chiudi la richiesta" }).click();
  await admin.getByRole("button", { name: "Conferma", exact: true }).click();

  await admin.getByRole("button", { name: "Prepara una copia dei dati" }).click();
  const download = admin.waitForEvent("download");
  await admin.getByRole("button", { name: "Scarica il JSON" }).click();
  const stream = await (await download).createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(chunk as Buffer);
  const { data } = JSON.parse(Buffer.concat(chunks).toString("utf8"));
  expect(data.care_requests[0].id).toBe(REQUEST_FOR_WEIGHTS);
  expect(data.matches.length).toBeGreaterThan(0);

  await admin.getByRole("link", { name: "Chi ha visto questi dati" }).click();
  await admin.waitForURL(/\/admin\/accessi\?dati=/);
  await admin.reload(); // without the notices of before, which fade out while axe looks
  const log = admin.getByRole("table", { name: "Registro degli accessi" });
  await expect(log.getByRole("cell", { name: "Ha copiato i dati di una famiglia" })).toBeVisible();
  await expect(log.getByRole("cell", { name: "Operatore Demo" }).first()).toBeVisible();
  await expectNoSeriousA11yViolations(admin, "access log");
  await admin.goto("/admin/utenti");
  await expect(admin.getByRole("list", { name: "Account" })).toContainText("Operatore Demo");
  await expectNoSeriousA11yViolations(admin, "accounts");
  await admin.getByRole("link", { name: "Admin Demo" }).click();
  await expect(admin.getByRole("heading", { name: "Computer ricordati" })).toBeVisible();
  await expect(admin.getByLabel("Mandami gli avvisi")).toBeChecked();
  await expectNoSeriousA11yViolations(admin, "own account");
  await admin.goto(`/operatore/richieste/${REQUEST_FOR_WEIGHTS}`);

  await admin.getByRole("button", { name: "Cancella i dati" }).click();
  await admin.getByLabel("Scrivi CANCELLA per confermare").fill("CANCELLA");
  await admin.getByRole("button", { name: "Cancella per sempre" }).click();
  await expect(admin).toHaveURL(/\/operatore$/);
  const gone = await admin.request.get(`${API_URL}/requests/${REQUEST_FOR_WEIGHTS}`);
  expect(gone.status()).toBe(404);
});

/** From the request page: confirm consent if needed, start the match, open its card. */
async function openSearch(operator: Page, requestId: string): Promise<void> {
  await operator.goto(`/operatore/richieste/${requestId}`);
  const main = operator.locator("main:visible");
  const find = main.getByRole("button", { name: "Trova badanti" });
  await expect(find).toBeVisible();
  const consent = main.getByRole("button", { name: "Confermo il consenso raccolto al telefono" });
  if (await consent.isVisible()) await consent.click();
  await expect(find).toBeEnabled();
  await find.click();
  await main.getByRole("link", { name: "Apri scheda proposta" }).click();
  await operator.waitForURL(/\/match\/[0-9a-f-]{36}/);
}

async function startMatch(operator: Page, requestId: string): Promise<string> {
  await openSearch(operator, requestId);
  await expect(
    operator.locator("main:visible").getByRole("button", { name: /^Scegli / }),
  ).toHaveCount(3, { timeout: 60_000 });
  return operator.url().split("/match/")[1].split("?")[0];
}
