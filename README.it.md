# prontoBadante

**Abbina badanti certificate ad anziani che hanno bisogno di assistenza: l'AI propone e
spiega, un operatore decide.**

[English](README.md) · [Diagrammi](docs/diagrams/) · [Avanzamento](docs/PROGRESS.md)

> Stato: **MVP completo** (progetto di stage, dicembre 2026): i quattro flussi girano da capo a
> fondo e sono provati nel browser a ogni pull request. **Non ancora per dati personali veri**:
> sotto, in «Privacy ed equità», c'è cosa manca.

![L'operatore avvia l'abbinamento e valuta le tre proposte](docs/screenshots/match.gif)

## Cosa fa

1. La **famiglia** compila un modulo guidato, una domanda per schermata, e può chiedere di
   essere contattata al telefono.
2. Le **badanti** si candidano con qualifiche, competenze, lingue e disponibilità
   (convivenza, giorno, notte, a ore); un operatore le verifica di persona.
3. Per ogni richiesta il sistema propone le **3 badanti più adatte**, con percentuale di
   compatibilità, punti di forza e di debolezza.
4. L'**operatore** sceglie; la badante risponde sì o no da un link nell'email o al telefono, e solo
   allora la famiglia riceve la proposta. Esito e controllo a 30 giorni misurano
   la qualità degli abbinamenti.

## Come funziona il matching

Estrazione (LLM) → filtri rigidi (codice) → giudizio dei criteri soft 1-5 su griglia fissa
(LLM) → percentuale e top 3 (codice, pesi configurabili) → spiegazione (LLM) → decisione
dell'operatore. La percentuale non la calcola mai l'LLM. La qualità si misura con
17 casi inventati sul modello vero: in tre prove la badante attesa è arrivata prima 46 volte su 48, e il
92% delle affermazioni nelle spiegazioni era confermato dai dati, secondo lo stesso modello usato come
giudice ([tabella, errori e limiti](eval/README.md#latest-results)).

## Privacy ed equità

Nessun dato su nazionalità, religione o etnia (art. 10 D.Lgs. 276/2003); bisogni e non
diagnosi; all'LLM nessun nome né contatto; consenso esplicito confermato da un operatore,
annullamento e ritiro del consenso da parte della famiglia prima della ricerca, cancellazione
automatica 12 mesi dopo la chiusura di una richiesta e 6 dopo una candidatura rifiutata, copia e cancellazione dei dati di una persona da parte dell'admin, audit, 2FA per lo
staff, [bozza di DPIA](docs/dpia.md); progetto pensato per l'AI Act. Nella repo solo dati sintetici.

**Previsti, non ancora presenti**: un fornitore LLM con accordo GDPR o un
modello ospitato in proprio.

## Avvio rapido

```bash
cp .env.example .env
docker compose up --build
```

App su http://localhost:3000, API su http://localhost:8000/docs, email di prova su
http://localhost:8025. Se la porta 3000 è occupata, cambia `WEB_PORT` nel `.env`. Non serve
nessuna chiave: le richieste di esempio usano risposte registrate dal modello vero, quelle scritte da
te sono valutate da regole fisse e la pagina lo dice. Per usare sempre il modello vero servono
`LLM_MODE=live` e una chiave OpenRouter. Regole di lavoro e comandi: [AGENTS.md](AGENTS.md).

Al riavvio resta tutto: account con la loro 2FA, richieste, badanti ed email. Per ripartire dai soli
dati demo (**cancella** ciò che hai inserito):

```bash
docker compose run --rm migrate python -m app.synthetic.generate --seed 42 --reset --no-fixtures
```

## Licenza

[Apache-2.0](LICENSE).
