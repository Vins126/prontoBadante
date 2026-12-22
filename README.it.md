# prontoBadante

**Abbina badanti certificate ad anziani che hanno bisogno di assistenza: l'AI propone e
spiega, un operatore decide.**

[English](README.md) · [Diagrammi](docs/diagrams/) · [Avanzamento](docs/PROGRESS.md)

> Stato: **MVP completo** (progetto di stage, dicembre 2026): i quattro flussi girano da capo a
> fondo e sono provati nel browser a ogni pull request. Non ancora per dati personali veri:
> manca la cancellazione automatica allo scadere della conservazione.

![L'operatore avvia l'abbinamento e valuta le tre proposte](docs/screenshots/match.gif)

## Cosa fa

1. La **famiglia** compila un modulo guidato, una domanda per schermata, oppure chiede di
   essere richiamata.
2. Le **badanti** si candidano con qualifiche, competenze, lingue e disponibilità
   (convivenza, giorno, notte, a ore); un operatore le verifica di persona.
3. Per ogni richiesta il sistema propone le **3 badanti più adatte**, con percentuale di
   compatibilità, punti di forza e di debolezza.
4. L'**operatore** valuta, decide e invia la proposta; esito e controllo a 30 giorni misurano
   la qualità degli abbinamenti.

## Come funziona il matching

Estrazione (LLM) → filtri rigidi (codice) → giudizio dei criteri soft 1-5 su griglia fissa
(LLM) → percentuale e top 3 (codice, pesi configurabili) → spiegazione (LLM) → decisione
dell'operatore. La percentuale non la calcola mai l'LLM.

## Privacy ed equità

Nessun dato su nazionalità, religione o etnia (art. 10 D.Lgs. 276/2003); bisogni e non
diagnosi; all'LLM nessun nome né contatto; consenso esplicito, conservazione limitata,
export e cancellazione, audit, 2FA; progetto pensato per l'AI Act. Nella repo solo dati
sintetici.

## Avvio rapido

```bash
cp .env.example .env
docker compose up --build
```

App su http://localhost:3000, API su http://localhost:8000/docs, email di prova su
http://localhost:8025. Se la porta 3000 è occupata, cambia `WEB_PORT` nel `.env`. L'AI usa
risposte registrate, valide solo per le richieste di esempio: per abbinare una richiesta scritta
da te servono `LLM_MODE=live` e una chiave OpenRouter. Regole di lavoro e comandi: [AGENTS.md](AGENTS.md).

Al riavvio resta tutto: account con la loro 2FA, richieste, badanti ed email. Per ripartire dai soli
dati demo (**cancella** ciò che hai inserito):

```bash
docker compose run --rm migrate python -m app.synthetic.generate --seed 42 --reset --no-fixtures
```

## Licenza

[Apache-2.0](LICENSE).
