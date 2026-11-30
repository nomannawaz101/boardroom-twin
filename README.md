# Boardroom Twin

Boardroom Twin rehearses a proposal before the real meeting. A team of AI agents writes a proposal from a client brief, then an AI copy of the client's board scores it, raises objections and decides whether it would sign off. Fixed rules in code decide every total, score, vote and verdict, so you see what the board would challenge and what to fix before you send anything.

It is a simulation with made-up data, not a prediction.

## Try it in two minutes

1. Open the live app: https://boardroom-twin.vercel.app
2. Choose one of the recorded sample runs on the start page. It replays stage by stage; it needs no key and costs nothing.
3. To run it live, paste or upload your own made-up brief (PDF, Word or text, up to 3 MB), tick the box confirming the data is made up or public, and press **Start a live run with my brief**. A passcode may be needed if the site has one set.
4. User guide: [docs/Boardroom-Twin-User-Guide.pdf](docs/Boardroom-Twin-User-Guide.pdf)

At the end, the report shows the verdict, what to confirm with the client and what to decide. **Proposal for the client (PDF)** prints a clean proposal without any internal notes.

## How a run flows

```mermaid
flowchart LR
    B[Client brief] --> BA[Business Analyst]
    BA --> SA[Solution Architect]
    SA --> DM[Delivery Manager]
    DM --> PW[Proposal Writer]
    DM --> RA[Risk and Compliance Analyst]
    PW --> D1[Draft 1]
    RA --> D1
    D1 --> BOARD[Client board: reviewers who score and sign-off checks]
    BOARD --> RULES{Fixed rules: votes, scores, stop rules}
    RULES -- objections to answer --> RE[Revision Editor]
    RE --> BOARD
    RULES -- loop stops --> REP[Report]
    REP --> CP[Client proposal PDF]
```

Code checks the brief before any model call and checks every draft against the brief afterwards ("Checks against your brief"). The board is chosen from the brief by fixed rules: three to five reviewers.

## The agents

| Agent | Tier | What it does |
|---|---|---|
| Business Analyst | fast | Reads the brief and writes the case file: requirements with exact quotes, systems, warnings and the facts that choose the board. A long brief is read again in parts for requirements. |
| Solution Architect | main | Designs the parts, integrations and delivery stages. |
| Delivery Manager | main | Sizes each stage (engineers and weeks). Code turns this into days, dates and cost. |
| Proposal Writer | main | Writes draft 1 as short statements in nine sections, each linked to the requirements it covers. |
| Risk and Compliance Analyst | fast | Adds delivery risks and data rules, checked by code against the brief and the country. |
| Revision Editor | main | Answers the board's objections, one revision round at a time. |
| CFO, VP (the department the brief names), Enterprise Architect | main | Score the proposal against their criteria and raise objections. |
| Procurement, Security Officer | fast | Sign-off checks: each one signs off, signs off with conditions, or blocks. |

"Main" and "fast" are the two model tiers the app is configured with; the model names live only in environment variables.

## What code decides and what models write

Models write text: the case file, the design, the statements, the reviewers' ratings and reasons, and the revisions. Code decides everything that must be exact:

- Every cost, every date and the plan length, from the stage sizes. A day rate is used only if the brief states it.
- Every score, vote, stop rule and verdict.
- Which reviewers sit on the board.
- Which statement covers which requirement.
- The client and country, read from the form or the brief and never defaulted.
- The commercial basis, written only when the brief states one.
- The checks against the brief, and what goes on "Check before sending".

Each statement carries a tag (FROM BRIEF, CALCULATED, TO CONFIRM, OUR COMMITMENT), so you can see where it came from.

## Public tools

- **Public holidays.** The schedule skips the national holidays of the client's country. They come from a public holiday service, or from the pure-Python `holidays` library if that service does not answer.
- **Currency reference.** When the client's country uses another currency, the report adds a reference total at a public reference rate.

Both have short timeouts and a fallback. Set `PUBLIC_TOOLS=off` to run without them.

## Run modes

- **Live**: the agents run on the configured models. `RUN_MODE=full`, or `auto`, which is the same today. `RUN_MODE=lite` uses the fast tier for every agent.
- **Sample replay**: `RUN_MODE=sample` turns live runs off. The page replays the recorded sample run, and the model stages refuse before any model call.
- **Passcode**: with `PASSCODE` set, a live run needs it. The sample never does.

## Environment variables

Names only; values belong in `.env.local` on your machine or in the hosting settings, never in the repository.

`LITELLM_BASE_URL`, `LITELLM_API_KEY`, `LITELLM_MODEL`, `LITELLM_MODEL_FAST`, `RUN_MODE`, `MODEL_CALLS_PER_MINUTE`, `MODEL_MAX_CALLS_PER_RUN`, `PUBLIC_TOOLS`, `PASSCODE`, `STATE_SECRET`

See `.env.example` for what each one does.

## Hosting limits

- **Request time.** Each stage is one request and never runs past 240 seconds. Every model call's timeout is cut to the time left.
- **Nothing stored between requests.** The run state travels in the browser and comes back with each stage.
- **Signed run state.** The run state is signed with `STATE_SECRET` as one opaque token. The server refuses a changed state or a state from another run. On the hosted site a missing key stops every stage with a plain message.
- **Size.** Request and response bodies stay far under the host's 4.5 MB limit.

## Privacy

- Use made-up or public information only. The app checks the brief for some real personal data, such as card numbers, phone numbers and email addresses, and refuses it, but cannot find everything.
- Nothing is stored: there is no database, uploaded files are turned into text and dropped, and brief content and model output are never logged.
- Keys live only in environment variables.

## Run it locally

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt    # on macOS or Linux: .venv/bin/python
.venv/Scripts/python -m uvicorn app:app --reload
```

Open http://127.0.0.1:8000. Without model settings you can still watch the sample run.

Tests use a fake model and never call a real one:

```sh
.venv/Scripts/python -m pytest
.venv/Scripts/python -m ruff check . && .venv/Scripts/python -m ruff format --check .
python scripts/smoke.py http://127.0.0.1:8000             # a local server
python scripts/smoke.py https://boardroom-twin.vercel.app  # the live app, after a deploy
```

The JavaScript tests run inside `pytest` when Node is installed. `scripts/a11y_check.mjs` is an optional accessibility check; see `docs/accessibility.md`.

## Known limits

- **Ratings vary between reads.** A reviewer re-reads the whole draft each round, and AI ratings can move either way.
- **Scores are AI assessments**, not a forecast of a real board's decision.
- **Proposal depth depends on the model** behind each tier.
- **No OCR.** A scanned PDF has no readable text; paste the brief instead.
- **Rough counts.** The requirement count and the duration found in the brief are read by code and are approximate. The report says so when the list may be incomplete.
