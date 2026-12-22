# 0008. Unsent family answers are kept only on the device, by choice

Date: 2026-12-22 · Status: accepted

## Context
The family form has up to 15 questions and many users are elderly. Its answers lived in
`sessionStorage`, so closing the tab lost them. They include health data of a person who has not
yet given any consent, and the computer may be shared or public.

## Decision
- Nothing outlives the tab unless the person presses "Continua più tardi" and then "Salva su
  questo dispositivo", after reading who could see the answers.
- The copy stays in this browser (`localStorage`). It is never sent to our server.
- It expires 7 days after the last change. It is deleted after sending, on request, and when it
  is expired or unreadable.
- The consent is not stored: the person gives it when sending the request.
- On return, the form says that saved answers exist and shows none of them until the person
  chooses to continue.

Alternative considered: a draft on the server with a link by email. It would work across devices,
but we would store health data before consent, for people who may never send a request.

## Consequences
- The answers cannot be continued on another device.
- They are not encrypted: whoever uses the same browser profile can open them. The screen says so.
- A browser runs no code when nobody visits: an expired copy is unusable, but it is erased only
  when the form is opened again. Safari erases it by itself after 7 days without a visit.
- The caregiver form still keeps its answers for the tab only.
