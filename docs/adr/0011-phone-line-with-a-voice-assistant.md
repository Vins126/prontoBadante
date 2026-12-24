# 0011. A phone line answered by a voice assistant

Date: 2026-12-23 · Status: accepted by Vins on 23 December (#112). Steps 1 to 4 are built; the real
number (step 5) needs its own go-ahead, a budget and the DPIA

## Context
Some people who need care, or their relatives, do not use a web form. Today they can ask to be called
back (#59). The idea is a number where an assistant asks the same questions and prepares the request.

The callers are often old, talk about health, and phone lines carry poor audio. A wrong answer noted
silently would do more harm than no assistant.

## Decision
**A guided questionnaire, not a free conversation.** The code asks the questions of the form, one at a
time, repeats each answer and asks for a yes. No LLM takes part in the call: nothing invented, no
delay, no health data leaving the server.

| Part | Choice | License | Why |
|---|---|---|---|
| Phone line | a SIP provider in the EU, with a data processing agreement | service | the only paid part; can be changed |
| Switchboard | Asterisk | GPL-2.0 | hands the audio to our program and can pass the call to a person |
| Speech to text | faster-whisper, on our server | MIT | Italian, and the audio stays with us |
| Voice | the fixed questions recorded once by a person; Piper only to repeat the answers | Piper: GPL-3.0 | clearer for old people, less computing |

Both GPL programs run as separate services: our code stays Apache-2.0.

**Rules of a call**
1. First sentence: this is an automatic assistant, and "operatore" or key 0 reaches a person at any
   moment. Out of hours it leaves a request to be called back (#59).
2. Consent before any question about health. No consent: call back, nothing else is saved.
3. The audio is never written to disk. Only the confirmed answers are kept.
4. An answer not understood twice is left to the operator, who calls anyway, and the next question
   follows. Two questions left out in a row, or silence twice: a person, or the call back. The number
   and the consent are never left out. (Until #166 the call stopped at the first of them.)
5. The result is a **draft**. An operator calls, checks it and only then makes it a request.
   Drafts not checked within 30 days are deleted, as the call backs are.
6. Phone numbers and answers never go in the logs.

## Law
- AI Act, art. 50: people must be told that they are talking to an AI system. It applies since
  2 August 2026. Synthetic voice must also be marked in a machine-readable way: how to do it on a phone
  call has to be checked with a lawyer, and is one more reason to record the questions.
- GDPR: health data by voice, so the DPIA (`docs/dpia.md`) is extended before the first real call.

## Costs
Not quotes: published figures, to be confirmed with the provider.

| 100 calls a month, 8 minutes each | per minute | per month |
|---|---|---|
| Free-phone 800 number, Italian provider (example of 0.10 euro in a sponsored article) | 0.10 euro | about 80 euro |
| Free-phone number, Twilio list price of October 2026 | 0.4574 dollars | about 366 dollars, plus 27 for the number |
| Ordinary city number: the caller pays the call | to be asked | mostly the rent of the number |

The server also counts. Nobody has measured whether speech recognition keeps up on the free Oracle
machine next to the rest. If it does not, a larger server is needed.

## Steps, each useful by itself
1. The questionnaire as code, tried on text: same fields and checks as the form.
2. Speech recognition on **recorded synthetic calls** in Italian, with noise and phone quality. Measured:
   wrong answers accepted (must be 0 after the confirmation), delay, load on the arm64 server.
3. Drafts in the operator's area.
4. Asterisk with a test extension, no public number.
5. A real number, only after the DPIA, the provider's agreement and a test with real older people.

Stop after step 2 if the delay is over two seconds or one answer in five has to be repeated.

## Measured on 23 December 2026
`eval/phone_calls.py`: 20 invented calls spoken by a synthetic voice, spoiled like a phone line, on 4
x86 cores with two recognitions at a time. The caller says yes only when the assistant repeats the
right thing.

| Line | Calls finished | Answers repeated | Left to the operator | Wrong accepted |
|---|---|---|---|---|
| Good | 4 of 4 | 3 of 46 | 1 | 0 |
| Slow and low voice | 4 of 4 | 10 of 46 | 0 | 0 |
| Noise, 12 dB under the voice | 4 of 4 | 12 of 46 | 5 | 0 |
| Television, 20 dB under | 4 of 4 | 6 of 46 | 0 | 0 |
| Television, 12 dB under | 3 of 4 | 7 of 37 | 3 | 0 |

- 19 calls of 20 finish; before #166 they were 9. Part of the gain is the recognition of yes and no, part
  is the rule 4 above: 9 answers of 221 are left to the operator instead of ending the call.
- Answers repeated: 38 of 221, 17%, just under the limit of one in five. With noise it is over.
- With a second voice, of poorer quality: 16 of 20 (it was 1), 74 answers repeated of 198 (37%), 29 left
  to the operator, no wrong one accepted. So the result depends a lot on who speaks.
- A name alone, like "Luigi", was recognised 3 times out of 16 even on a good line: the assistant now asks
  for the whole sentence, "mi chiamo Luigi".
- With the second voice a short "no" was sometimes written down as "Sì". Now a yes needs the sound to
  agree with the words (`settled_yes_or_no`): no false yes in 50 spoiled "no". A word that sounds like
  "sì", as "sette", can still pass for a yes.
- Recognition: half within 1.5 seconds, 95% within 2.3, with two at a time. It starts at the first
  pause of 0.4 seconds, without waiting for the end. In a whole call from the browser, alone on the
  machine, the reply came 1.6 seconds after the last word (median), 2.1 at most.
- A synthetic voice is clearer than an old person on a mobile phone. The arm64 server was not tried.

So: good for the demo and for tests, not yet for a real number.

## Simulated call
The demo has no number. A page of the site plays the phone: the assistant "calls", the visitor answers
and talks through the microphone (`/telefonata`). Same program, same conversation, same drafts: only the
way the sound arrives changes (`api/app/phone/browser.py`).

## Alternatives
- **Call back only (#59).** Already built, costs nothing, and a person talks to the family. Enough until
  the calls are more than the operators can handle.
- **A commercial voice AI.** Quicker to start and more natural, but not open source, paid by the minute,
  and it would send health data by voice to a third party.
- **A free conversation led by an LLM.** More natural, but it can misunderstand or invent, and it is
  harder to test.

## Open questions for the owner
- 800 number or city number, and the monthly budget.
- Who answers when the caller asks for a person, and at what hours.

## Sources
[Twilio, prices for Italy](https://www.twilio.com/en-us/sip-trunking/pricing/it) ·
[ItaliaOggi, sponsored article on free-phone numbers](https://www.italiaoggi.it/native-content/numero-verde-aziendale-costi-normativa-e-ritorno-sullinvestimento-dfzax173) ·
[Goodwin, art. 50 in force](https://www.goodwinlaw.com/en/insights/publications/2026/08/alerts-technology-dpc-eu-ai-act-transparency-obligations-now-in-force) ·
[licenses of the speech components](https://www.layer3labs.io/guides/self-hosted-voice-agent-stack)
