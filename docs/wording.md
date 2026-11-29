# Wording: what the user sees

> Each phase that adds an agent or feature also updates the Brief page text and the stats box. Until then, no planned agent or feature (Risk & Compliance Analyst, Fact Checker, Presales Lead, UX Designer, meeting prep, prototype) is named on the page.

Every display name for an internal code, id or role lives in `static/js/labels.js`. A rename is one edit there and one line here. Internal codes, ids, API fields and the run JSON never change.

## Roles

| Shown | Replaces | Internal id |
|---|---|---|
| Revision Editor | Bid Manager | `bid_manager` |
| Proposal Writer | Proposal Manager | `proposal_manager` |
| Fact Checker | QA Reviewer | `qa_reviewer` |

Other role names are unchanged: Business Analyst, Solution Architect, Delivery Manager, Risk & Compliance Analyst, Presales Lead, and the seat titles.

## Board

| Shown | Replaces | Internal code |
|---|---|---|
| reviewer(s) | seat(s) | `seat_id`, `seats` |
| "5 reviewers", "0 of 5 reviewers can approve" | "5 seats", "0 of 5 can proceed" (also "can proceed" in code-written text) | `progress.able`, `progress.total` |
| Retry this reviewer / Retrying this reviewer… | Retry this seat / Retrying this seat… | `/api/board/retry` |
| "This reviewer did not answer." (status stays "Not reviewed") | "… couldn't answer …" | `status: not_reviewed` |
| scoring reviewers | scoring seats | `kind: scoring` |
| sign-off check(s), "Sign-off checks" | gate(s), "gates" | `kind: gate` |
| sign-off reviewer(s) | gatekeeper(s) | `kind: gate` |
| Signs off or blocks it | Passes or blocks it | `kind: gate` |
| Signs off (scoreboard role) | (new) | `kind: gate` |
| Signed off | Pass | `outcome: pass` |
| Signed off, with conditions | Pass, with conditions | `outcome: pass_with_conditions` |
| Blocked | Blocked | `outcome: blocked` |
| Required | MUST | `must: true` |
| "Sign-off reviewers answer three checklist questions. They do not give a score." | "Gatekeepers answer three checklist questions. …" | |
| Decided by fixed rules, not AI | Decided by code, not AI | |

## Proposal and ids

| Shown | Replaces | Data id |
|---|---|---|
| statement(s), "17 statements" | claim(s) | `claims` |
| S1, S2 … | C1, C2 … (proposal claims) | `claims[].id` = `C1` … |
| #1, #2 … | O1, O2 … (objections the proposal can fix) | `tracker[].id` = `O1` … |
| Q1, Q2 … | C1, C2 … (items only the client can answer) | `tracker[].id` = `C1` … |
| Final draft (draft 3) | final version (draft 3) | `draft_no` |

## Statuses

| Shown | Replaces | Code |
|---|---|---|
| Changed, awaiting re-read | Answered | `answered_in` not empty |
| Resolved in round 1 | Fixed R1 | `status: fixed` + history |
| Ask the client | Confirm, Client to confirm | `kind: C` |
| Needs your decision | Needs a Lumen Works decision | `decision: true` |
| Decisions for you | Decisions for Lumen Works | `report.decisions` |
| N items for the client to confirm | N conditions to confirm | `report.numbers` note |
| What to do next | Close these items | |
| Board scoreboard: Scores / Signs off, Score (needed), Biggest issue, "No open objections" | (new) | `kind`, `score`, `needed`, tracker |
| Scores by reviewer, draft 1 → final; ▲ ▼ = | (new) | `rounds[].seats[].score` |

## Tags and chips

| Shown | Replaces |
|---|---|
| Fixed rules | Code, no AI |
| Key facts from the brief | Context flags |
| Live run | Full mode |
| Lite run | Lite mode |
| Sample run | Sample run (unchanged) |

## Legends

- Under each stage intro: "AI = written by a model. Fixed rules = decided by code, the same every time."
- At the foot of each stage page: "Red = rejected or blocked. Amber = conditions or to confirm. Green = met or resolved. Purple = AI. Grey = fixed rules."

## Code-written server text

Step labels, summaries, handoff lines, stop lines, the report summary and the key-number labels and notes are written by code on the server. `codeText()` in `labels.js` shows them in the words above: role names, Pass → Signed off, seat → reviewer, claim → statement, gate → sign-off check, context flags → key facts, conditions to confirm → items for the client to confirm, and ids O1 → #1, and C1 → Q1 only when C1 is a client-only item in the current tracker (a statement id such as C7 stays as written). Model-written text (objections, quotes, conditions, reasons, proposal statements) is never rewritten.

## Tests that assert display strings (updated with the renames)

`tests/js/board_screen.test.mjs` and `tests/js/loop_screens.test.mjs`: the not-reviewed texts, "Retry this reviewer", shown ids (#1, Q1, S7), "Ask the client", reviewer counts, "Required item", "Signed off", the tracker statuses, "Revision Editor" lines, "items for the client to confirm", "Decisions for you". The assertions on internal codes, classes and attributes are unchanged.

## Reviewer names

Every screen, including the activity rail, names a reviewer by its seat title from the board plan (for example "VP, Customer Support"). Before the board plan is known, and for every other agent, the role label is used (`stepName()` in `labels.js`).

## Follow-up 2 additions

| Shown | Replaces |
|---|---|
| 6.4 of 10, needs 7.0 of 10 | 6.4, needs 7.0 |
| weight 40% | ×0.40 |
| Average score of the scoring reviewers (out of 10) | Average score, scoring seats |
| Objections resolved | Objections fixed |
| 4 items for the client to confirm | +4 conditions to confirm |
| 3 of 5 reviewers can approve this draft | 3 of 5 board seats can proceed |
| What they need (memo column) | Reason |
| Passes to … | Hands to … |
| board picker | Board composer |
| summary of the brief | case file |
| Cost fixed by code | Locked cost |
| N code calculations | N tool calls / N tools |
| AI steps | agent calls |
| Tokens (AI text units) | Tokens |
| Boardroom Twin: {stage} (tab title) | Boardroom Twin |
| Coming in the full build: meeting questions and a prototype preview. | the Meeting prep and prototype cards |

Takeaway lines under each stage title and the Brief intro line and five steps are also in `labels.js` or built in `static/js/takeaways.js` from run data.

## Follow-up 3 additions

| Shown | Replaces |
|---|---|
| Did not answer in this round. | "Did not answer, so this seat is not reviewed. Retry the seat." and "This reviewer did not answer. Retry the reviewer." (where no retry button is shown) |
| — (memo score of a scoring reviewer that did not answer) | sign-off |
| Signs off (memo score of a sign-off check) | sign-off |
| Every total and verdict is decided by fixed rules. AI writes the ratings and reasons. | Every number is decided by code, not by AI. |
| Of 5 reviewers: 1 can approve, 2 rejected or blocked, 2 did not answer. | 1 of 5 reviewers can approve (this draft) |
| Why on the board (scoreboard column) | the "Board for this brief" tiles |
| Fix first (objections log column, 1 to 3) | the "What to fix first" list |
| Objection tracker (one table on Revisions) | the tracker list and "Objections and what changed" |
| the full model name the server reports, never cut | the name cut to 14 characters with "…" |
| estimate | est. |
| (estimate) | (estimate from tokens) |
| Not applied: this figure is fixed by code and cannot be changed | Refused by code: a calculated statement is locked |
| Not applied: … (every refused change) | Refused by code: … |
| Answered only some questions | Partial answer |
| Stopped by fixed rules | Stopped by code |

## Phase 4c additions

| Shown | Where |
|---|---|
| Not applied: this is Lumen Works' decision | A Bid Manager change about pricing, or for a decision item |
| Not applied: it states something as already done or in place | A change with "is established", "already", "formally verified" and the like |
| Not applied: the brief does not say this | A change that calls something read-only when the brief does not |
| Not applied: the proposal already says the same | A near-duplicate statement |
| Raised by CFO and Enterprise Architect | The tracker and the objections log, when more than one reviewer raised the same objection |
| The option list under a decision ("Keep time and materials", "Time and materials with a not-to-exceed cap at $81,000", "Fixed price for the same scope") | Decisions for you (Report) and the tracker (Revisions) |
| "seat's words" quote under a gate item; the item text is the code-written fix ("State how scope changes are handled.") | Client board log, Revisions tracker |
| Requirements from the brief: 7 of 8 covered | Proposal team line and Report tile |
| Not addressed in the proposal yet | What to do next (Report) |
| Cost $81,000 · Phase 1 $40,500, Phase 2 $40,500 | Report tile when the estimate has more than one phase (one phase keeps "Phase 1 cost") |
| The score did not improve; the open pricing decision is what holds it back. | Report headline, when it applies |
| First, make this decision: {hint}. Then confirm N items with the client. | Report top sentence |
| N agents and a board of 3 to 5 reviewers, with N code calculations | This run (Brief), replacing "14, with 3 tools so far" |

## Phase 4c follow-up

| Shown | Where |
|---|---|
| Business Analyst (extra requirements pass) | Step label, when the focused requirements call ran |
| The model returned an answer the checks could not use. | A failed or skipped step (run rail), a failed stage's retry card |
| The model service was busy. | Same places, when the service rate-limited, timed out or errored |
| Revision round N did not complete: {reason} | Why the loop stopped (Revisions) and the top of the Report |
| (hidden) Or upload a client document · PDF, Word and text upload arrives in a later build. | Brief: the upload control and its hint are hidden until upload is built; the disabled control stays in the page |
| (hidden) Passcode for live runs · Passcodes for live runs arrive in a later build. | Brief: the passcode field and its hint are hidden until passcodes are built; "Start a live run with my brief" stays |
| Watch the sample run · The recorded sample run arrives in a later build. | Brief: unchanged, button and hint both shown |

## Phase 4d

| Shown | Where |
|---|---|
| The model service was busy. Please retry. | A failed stage after rate limits, timeouts or service errors (replaces "busy or timed out") |
| The model service has reached its daily limit. Please try again later. | A failed stage on the daily quota; no Retry button |
| This run reached its limit of model calls. The run so far is kept. | A stage stopped by the run's call cap; no Retry button |
| Revision round N did not complete: {reason} | As before; quota and call cap add their next step |
| Not applied: the new text is the same as the old | A replace that changes nothing |
| Keep the dates · Start later, after the peak · Start earlier, so go-live is before the peak | Options under a dates decision |
| Keep as planned · Change the plan (Lumen Works decides) | Options under a decision on another locked fact |
| {verdict}. First, choose the commercial model. / First, choose how to handle the dates. / First, make this decision. | Report top sentence, when a decision is open |
| Choose how to handle the dates: {hint} | Decisions for you (Report) |
| OUR COMMITMENT | Tag on a statement Lumen Works promises (change requests, encryption, access, acceptance terms) |
| OUR COMMITMENT: a promise Lumen Works makes; check it before sending. | Tag legend under each proposal |
| Check before sending | Third group in What to do next (Report) |
| Stage 1: 3 engineers x 25 days x $540 = $40,500. | Calculated cost and timeline lines (was "Phase 1: ...") |
| Cost · $24,000 · 40 engineer-days | Report tile with one stage (was "Phase 1 cost" with "Total $24,000") |
| Cost · $81,000 · Stage 1 $40,500, Stage 2 $40,500 | Report tile with more than one stage |

## Phase 4e

| Shown | Where |
|---|---|
| Not applied: it does not name the deliverable the objection asks for | A change to a design, plan, document or spec objection that names no deliverable |
| Not applied: it names a rule, standard or figure the objection and brief do not | An assumption with an invented term |
| Which dates does the approved budget period cover? | Ask the client, for a budget-period objection |
| The score did not improve; the open decisions are what hold it back. | Report headline, when more than pricing is open |
| Choose the commercial model / Choose how to handle the dates / Make this decision, then the options | Decisions for you (Report), with no reviewer hint |
| The CFO still raises a point that is your decision: Choose the commercial model. | Revisions summary |

## Phase 4f

| Shown | Where |
|---|---|
| Waiting for the client | Status of a client item that already has its assumption (Revisions tracker) |
| Decide about the total cost / Decide about the timeline / Decide about the plan | Title of a decision about a locked fact (replaces "Make this decision") |
| 1 try refused / 2 tries refused | Under an objection's final result in a round (Revisions log) |
| After 2 rounds, 1 of 4 objections is resolved. 2 decisions are yours: the commercial model and the dates. | Revisions summary, when more than one kind of item is open |
| Draft 1 scored 6.0. After 2 revision rounds it scored 6.2. The open decisions are what hold it back. | Report banner headline, when several kinds of items are open |

## Phase 10b

| Shown | Where |
|---|---|
| The run reached its per-run cost limit. | Why the loop stopped, when the cost limit stops it (was "The run's cost guard tripped.") |
| Can you confirm which data rules apply and how the work meets them? | Confirm with the client list (Report), each item as a question |
| First, ask the client: {question} | Report top sentence, when a client item leads |

## Phase 10c

| Shown | Where |
|---|---|
| Not applied: this objection is ours to answer, not a question for the client | A "Confirm with the client" answer to one of our own objections |
| The deal size was unclear, so code assumed a large deal. | Business Analyst summary, when seniority was unclear |
| VP (large deal) (assumed by code) | Key facts, Deal level |
| The limit of Revision Editor rounds was reached. | Why the loop stopped (was "Bid Manager rounds") |
| Every reviewer can approve. / no more reviewers could approve | Why the loop stopped |
| Average score, scoring reviewers | Report key number (was "scoring seats") |
| N of M reviewers can approve. | Report summary (was "board seats can proceed") |

## Phase 5

| Shown | Where |
|---|---|
| Dates skip weekends and national public holidays in {country}: {dates}. | Locked CALCULATED line in Timeline, when holidays were checked |
| Dates skip weekends and national public holidays in {country}; none fall in this period. | The same, when none fall in the period |
| Weekends and national public holidays skipped | Go-live key-number note (Report), when checked |
| Public holidays · {country}, {start} to {end} · N holidays · public holiday API / holidays library | Tool box on the Delivery Manager card |
| Not checked: weekdays only | The same tool box, when no source answered |
| Risk & Compliance Analyst | Fifth agent card on the Proposal team page; Brief page step 2 |
| Named N risks and M compliance notes that code kept: the risks go to Risks and mitigations, the notes to Assumptions as TO CONFIRM. | Analyst card summary |
| Did not finish: {reason} The proposal goes ahead without its risks. | Analyst card summary when its call failed |
| N agents and a board of 3 to 5 reviewers, with 3 code calculations and N public tools (public holidays, currency rates) | This run (Brief) |
| For reference: $24,000 is about 21,904 EUR at the Fri Nov 27, 2026 rate of 0.9127 (European Central Bank reference rate). | Locked CALCULATED line in Team and cost, when the client's currency differs |
| Currency rate · USD to EUR, {date} · {rate} on {date} · {source} / Not converted | Tool box on the Delivery Manager card |

## Phase 6

| Shown | Where |
|---|---|
| This run's saved data was changed or comes from another session, so it cannot continue. Please start a new run. | Any stage, when the signed run state is refused |
| Recorded sample run. Not generated from your brief. | Banner on every screen while the recorded sample is shown |
| … s recorded / … s of agent work, recorded | Agent rail durations while the recorded sample is shown |
| Live runs are paused. Showing the recorded sample run. | Brief page in sample mode, and the refusal of every model stage |
| The recorded sample run is not available right now. | Brief page, when the recording cannot be loaded |
| Live runs need the passcode you were given. The recorded sample run needs none. | Brief page, under the passcode field (shown only when a passcode is required) |
| That passcode is not right. The recorded sample run is free to watch. | Brief page, when a live run is refused for its passcode |
| The service is busy. Retrying in a few seconds… | Under the banner, while the page waits to send a busy stage again |
| Try this step again | The one button on a failure screen where retrying can help |
| Watch the recorded sample instead | The one button on a failure screen where retrying cannot help |
| The brief did not pass the checks / Your brief is still in the box, so you can change it and start again. | Brief page, brief checks failed (the server's reason in between) |
| The passcode was not accepted / Your brief is still in the box. | Brief page, wrong passcode |
| The service stayed busy / The model service was still busy after several tries. / Everything from the earlier stages is kept. | Failure screen, busy after the retries |
| The daily limit is reached / The model service has reached its daily limit, so live runs stop until tomorrow. | Failure screen, daily quota |
| This step ran out of time / The step came close to its time limit before every agent answered. | Failure screen, timed out near the limit |
| This run cannot continue / Its saved data was changed or comes from another session, so the server refused it. / Your brief is still on the first page, so you can start a new run. | Failure screen, state refused |
| The connection was lost / The page could not reach the server. / Everything on screen is kept in this page. | Failure screen, network lost |
| This run reached its limit of model calls / No more model calls can be made for this run. | Failure screen, call cap |
| Live runs are not available | Failure screen, live budget used up or live runs paused |
| This step did not finish | Failure screen, any other failed step (the server's reason below) |
| This step ran out of time before every agent answered. | Server reason for a step stopped at the time limit |

## Phase 4c (proposal for the client)

| Shown | Where |
|---|---|
| Proposal for the client (PDF) | Report page, main action |
| Print internal report | Report page, secondary action (was "Print or save as PDF") |
| Preview it first | Report page, opens the client view without printing |
| Run data (JSON) | Report page, small link (was "Download this run") |
| N items to confirm. The client board did not clear this draft. | Report page, beside the main action when the verdict is Not ready yet |
| Back to the report / Print or save as PDF | Client view toolbar (not printed) |
| Preview of the document for the client. Nothing internal is in it. | Client view toolbar (not printed) |
| The firm name / Draft for discussion | Client document header |
| Proposal for {client} | Client document title |
| Executive summary; Our understanding of your situation; Proposed solution; Scope: in and out; Timeline and milestones; Team and cost; Risks and how we handle them; Assumptions and items to confirm; Next steps | Client document section headings (the internal report says Client situation, Risks and mitigations, Assumptions) |
| Items to confirm | Client document, the list under Assumptions and items to confirm |
| Please confirm: ... | Client document, each TO CONFIRM statement (replaces "Confirm with the client:") |
| Stage / Dates / Working days / Go-live | Client document, timeline table |
| Stage / Engineers / Days / Cost / Total / ... engineer-days | Client document, cost table |
| Dates count weekdays only; public holidays are not checked yet. | Client document, note under the timeline table when holidays were not checked |
| We will agree this with you. | Client document, a section with nothing else to show |
| Stage (for Phase) / basis (for model, as in "commercial model") | Client document text, except phrases taken from the brief |
| Page N of M | Client document print, bottom margin |

## Phase 4c follow-up (items to confirm)

| Shown | Where |
|---|---|
| In the print dialog, turn off Headers and footers. | Report page, under "Proposal for the client (PDF)" |
| No open items at this time. | Client document, under Items to confirm when nothing is left to confirm |
| Please confirm X. | Client document, an item from the report worded "Can you confirm X?" or "Can you confirm that <client> confirms X" |

## Phase 8a (brief upload)

| Shown | Where |
|---|---|
| Upload a brief (PDF, Word or text) | Brief page, upload box title (was "Or upload a client document") |
| Up to 3 MB. The text goes into the box above for you to check before you start. The file is not kept. | Brief page, upload box hint (was the "arrives in a later build" note) |
| Reading the file… | Upload box, while the file is read |
| Remove | Upload box, beside the chosen file's name |
| The file was longer than the brief limit; the first part was used. | Upload box, when the text was cut at 15,000 characters |
| Only the first 30 pages of the PDF were read. | Upload box, for a PDF over 30 pages |
| Please choose a file to upload. | Upload box, no file or no file name |
| This file is larger than 3 MB. Please use a smaller file or paste the brief instead. | Upload box, file over 3 MB (page and server) |
| This file type is not supported. Please upload a PDF, Word (.docx) or text file. | Upload box, any other extension |
| This file's content does not match its type. Please check the file or paste the brief instead. | Upload box, extension and content disagree |
| This file has no readable text. Please paste the brief instead. | Upload box, empty or scanned file, or under 40 characters of text |
| This PDF is password-protected. Please paste the brief instead. | Upload box, a PDF that needs a password |
| This Word file is password-protected. Please paste the brief instead. | Upload box, a protected Word file |
| Word files with macros (.docm) are not accepted. Save it as .docx or paste the brief instead. | Upload box, a .docm or a macro-enabled file renamed .docx |
| This file could not be read. It may be damaged. Please paste the brief instead. | Upload box, a damaged PDF or Word file |
| The file could not be sent. Please try again or paste the brief instead. | Upload box, the connection failed |
| This file could not be read. Please paste the brief instead. | Upload box, an unexpected reply |

## Phase 6b (run state signing fix)

| Shown | Where |
|---|---|
| Live runs are not available right now. Please try again later. | Any stage, on the deployed site when STATE_SECRET is missing or too short (503) |
| STATE_SECRET is not set on the server, so live runs cannot be signed. | `scripts/smoke.py` output, when `/api/health` says `state_secret_set` is false |

The refusal message for a changed or foreign run state is unchanged.

## Phase 4g (facts from the brief)

| Shown | Where |
|---|---|
| Optional. Taken from the brief if empty. | Brief page, Client name placeholder and hint |
| Detect from the brief / Other (named in the brief) | Brief page, first and last Country options (no default country) |
| Client brief * | Brief page, brief label |
| I confirm this brief uses made-up or public data * | Brief page, the confirmation box (was "This is public or made-up information. It is not real client, customer or company data.") |
| * required | Brief page, under the confirmation box |
| The brief is too short: add at least N more characters. | Under the brief, under 40 characters |
| The brief has N characters. The limit is 15,000. | Under the brief, over the limit |
| Tick this box to continue | Under the confirmation box |
| To start, add a client brief / a longer brief / a shorter brief and the made-up data confirmation. | Beside Start, what is missing |
| Ready to start | Beside Start, when nothing is missing |
| Client: X (read from your brief / as you entered it / assumed) · Country: Y (...) | Brief page, after the Brief stage |
| The client name on the form (X) is not in the brief, so it was not used. | Report, Checks against your brief |
| The country on the form (X) is not in the brief, so it was not used. | Report, Checks against your brief |
| The brief does not name the client, so the proposal says "the client". | Report, Checks against your brief |
| The brief does not name the client's country, so public holidays and local data rules were not checked. | Report, Checks against your brief |
| Weekends skipped. Public holidays were not checked for <country> | Report, Go-live note |
| The brief states "<quote>"; this plan covers N working days. | Timeline statement (FROM BRIEF) and the plan length decision |
| The plan length differs from the brief | Report, decision title |
| Plan to the stated duration / Deliver a smaller first release in the shorter plan / Ask the client | Report, that decision's options |
| Confirm with the client: the commercial basis for the engagement | Assumptions, when the brief states no commercial basis |
| N of M extracted requirements covered | Report, Requirements tile (was "N of M covered") |
| The brief may contain more requirements: about M requirement sentences were found. | Report, Requirements tile note; Checks against your brief |
| Extracted requirements: N of M covered | Proposal team page (was "Requirements from the brief: N of M covered") |
| Business Analyst (requirements, brief read in parts) | Activity rail, the per-part requirements pass |
| Brief check (fixed rules) / N passed, M to check / All N checks passed | Activity rail, after the draft and each revision |
| Checks against your brief / Fixed rules compared the final draft with the facts in your brief. / Passed / Check | Report section |
| The draft names X. / No statement names the client (X). | Brief check, client |
| No other client is named. / Another client's name was in the draft; code replaced it. | Brief check, other client |
| A statement named X, which is not in the brief; it now says Y. | Check before sending |
| Country and data rules match X. / The draft names ..., but the client is in X. | Brief check, country |
| The brief states no duration. / The plan length fits the brief's stated duration. / There is no plan length to compare with the brief's yet. | Brief check, duration |
| The commercial basis is the brief's. / No commercial basis is stated; the client is asked to confirm it. / The draft names a commercial basis the brief does not state. | Brief check, commercial basis |
| N requirements extracted from the brief. | Brief check, requirements |

## Phase 9 (polish)

| Shown | Where |
|---|---|
| The plan covers N working days; the brief states X (A to B working days). | Brief check, duration (passed or to check); the plan length decision |
| You chose X. The brief names Y. | Brief check (amber), Check before sending, and under the brief box before Start |
| Country: X (chosen), the brief names Y | Brief page, after the Brief stage, when the chosen country differs |
| Read from your brief: Client X · Country Y (change it above if this is wrong) | Under the brief box, while typing or after an upload |
| Client not found in the brief | Same line, no labelled client line |
| Country not found in the brief; it will be read at the next step | Same line, no country named |
| Can you secure ...? / Can you obtain ...? (the instruction's own verb) | Report, Confirm with the client; client view, items to confirm |
| Please confirm which dates are busiest for you. | A dates objection with no dated peak (the report asks "Can you confirm which dates are busiest for you?") |
| Requirements and where they are covered / Show the table / Hide the table | Internal report, screen only |
| Requirement / What it asks / Covered by | Requirements table columns |
| Not covered yet | Requirements table, amber |
| Where each is covered | Link on the Requirements tile |
| Each requirement code extracted from the brief, and the statements in the final draft that cover it. | Requirements table intro |
| Mon 7 Dec 2026 | Every date in the client view (was "November 29, 2026" and "Mon Dec 7 2026") |
| Stage N | Client view, a numbered stage in our own statements (was "stage N" or "phase N") |
| Dates count weekdays only; public holidays are not included. | Client view, under the timeline, when holidays were not checked (was "... are not checked yet.") |
| Objections log table / Board scoreboard table / Board decision memo table / Objections and what changed table | Names of the tables that scroll sideways (read by screen readers) |
