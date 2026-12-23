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
4. Two failed answers in a row: a person, or the call back.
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
