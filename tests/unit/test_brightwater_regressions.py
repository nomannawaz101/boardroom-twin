"""Regressions from two real Brightwater runs (tests/fixtures/brightwater-run*.json).

The fixtures hold what the screens showed, not the raw model answers, so each test feeds their
recorded objections and Bid Manager changes through today's code and checks what it does now.
"""

import json
from pathlib import Path

import pytest

from domain.claims import apply_change
from domain.revision import apply_bid_changes
from domain.tracker import ItemDraft, add_items, apply_reread, flag_decisions
from schemas.answers import Change
from schemas.claims import Claim
from schemas.state import RunState, TrackerItem

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RUNS = ("brightwater-run.json", "brightwater-run-2.json")


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def state(name: str) -> RunState:
    data = load(name)
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def recorded_changes(name: str) -> list[tuple[str, Change]]:
    """Every applied Bid Manager change in a fixture, as the change the model sent."""
    out = []
    for bid_round in load(name)["revisions"]:
        for c in bid_round["changes"]:
            if c["outcome"] != "applied":
                continue
            change = Change.model_validate(
                {
                    "objection_id": c["objection_id"],
                    "action": c["action"],
                    "claim_id": c.get("claim_id"),
                    "text": c.get("new_text") or "",
                }
            )
            out.append((c.get("new_text") or "", change))
    return out


# --- Item 1: pricing is a decision ---

PRICING_ASSUMPTIONS = {
    "brightwater-run.json": ["fixed-price arrangement"],
    "brightwater-run-2.json": ["not-to-exceed cap", "binding cost ceiling"],
}


@pytest.mark.parametrize("name", RUNS)
def test_pricing_assumptions_from_the_runs_are_refused(name: str) -> None:
    run = state(name)
    claims = [c for c in run.claims if c.origin != "assumption" or "Confirm" not in c.text]
    refused = []
    for text, change in recorded_changes(name):
        if change.action in ("assume", "add", "replace"):
            outcome = apply_change(claims, change)
            if outcome.refused == "decision":
                refused.append(text)
    for phrase in PRICING_ASSUMPTIONS[name]:
        assert any(phrase in t for t in refused), phrase


@pytest.mark.parametrize("name", RUNS)
def test_every_pricing_objection_is_a_decision_whatever_its_kind_or_seat(name: str) -> None:
    run = state(name)
    reset = [t.model_copy(update={"decision": False}) for t in run.tracker]
    flagged = flag_decisions(reset, "tm")
    pricing = [t for t in flagged if "time and materials" in (t.text + t.resolve_hint).lower()]
    assert pricing and all(t.decision and t.status == "open" for t in pricing)
    assert {t.kind for t in pricing} == {"O", "C"}


def test_a_decision_is_never_resolved_by_a_re_read_or_answered_by_a_change() -> None:
    item = TrackerItem(
        id="C5",
        seat="cfo",
        kind="C",
        text="T&M has no cap",
        resolve_hint="Agree a not-to-exceed cap.",
        raised_round=1,
    )
    [decision] = flag_decisions([item], "tm")
    [still] = apply_reread([decision], {"C5": "resolved"}, 2)
    assert (still.status, still.decision) == ("open", True)
    claims = [Claim(id="C1", section="scope", text="Support.", origin="proposal")]
    change = Change(
        objection_id="C5",
        action="assume",
        text="Confirm with the client: the budget owner signs off.",
    )
    _, applied, marked = apply_bid_changes(claims, [decision], [change], 1)
    assert applied[0].outcome == "decision" and marked[0].answered_in == []


# --- Item 2: one item per objection, across kinds, seats and rounds ---

PRICING_IDS = {
    "brightwater-run.json": {"O1", "O2", "C5", "C6"},
    "brightwater-run-2.json": {"O1", "C2", "C5", "C6", "C7"},
}


def replay(name: str) -> list[TrackerItem]:
    """Raise the fixture's objections again, in the order they were raised, through add_items."""
    tracker: list[TrackerItem] = []
    for old in state(name).tracker:
        draft = ItemDraft(
            seat=old.seat,
            kind=old.kind,
            severity=old.severity,
            text=old.text,
            item_id=old.item_id,
            resolve_hint=old.resolve_hint,
        )
        tracker = add_items(tracker, [draft], old.raised_round)
    return tracker


@pytest.mark.parametrize("name", RUNS)
def test_the_repeated_time_and_materials_objections_become_one_item(name: str) -> None:
    tracker = replay(name)
    pricing = [t for t in tracker if "time and materials" in (t.text + t.resolve_hint).lower()]
    assert len(pricing) == 1
    seats = {pricing[0].seat, *pricing[0].also_raised_by}
    old_seats = {t.seat for t in state(name).tracker if t.id in PRICING_IDS[name]}
    assert seats == old_seats
    assert len(tracker) < len(state(name).tracker)


# --- Item 3: one decision, with options written by code ---


@pytest.mark.parametrize("name", RUNS)
def test_the_pricing_decision_carries_options_from_the_estimate(name: str) -> None:
    run = state(name)
    tracker = flag_decisions(replay(name), "tm", run.estimate)
    # Phase 4e: a dates objection is a decision too; this test is about the pricing one.
    [decision] = [t for t in tracker if t.decision_kind == "pricing"]
    assert decision.options == [
        "Keep time and materials",
        "Time and materials with a not-to-exceed cap at $81,000",
        "Fixed price for the same scope",
    ]
    others = [t for t in tracker if not t.decision]
    assert all(t.options == [] for t in others)
    assert all(t.decision_kind == "schedule" for t in tracker if t.decision and t is not decision)


def test_report_decision_details_list_each_decision_once_with_options() -> None:
    from domain.report import decision_details

    run = state("brightwater-run-2.json")
    tracker = flag_decisions(replay("brightwater-run-2.json"), "tm", run.estimate)
    details = decision_details(tracker)
    assert [d.title for d in details].count("Choose the commercial model") == 1
    assert all(len(d.options) == 3 for d in details)


# --- Item 4: lists show the action, gate items read as code-written fixes ---


def test_gate_items_use_the_registry_fix_and_keep_the_seat_words_as_the_quote() -> None:
    from domain.tracker import gate_drafts
    from schemas.answers import GateObjection
    from schemas.board import ChecklistResult

    reason = "The proposal does not address compliance with Brightwater Utilities' data rules."
    items = [
        ChecklistResult(
            id="data_rules_fit",
            label="Fit with the client's data rules",
            must=False,
            status="partly",
            reason=reason,
        )
    ]
    [draft] = gate_drafts(
        "security", items, [GateObjection(item_id="data_rules_fit", text="", needs_client=True)]
    )
    assert draft.text == "Confirm which data rules apply and how the work meets them."
    assert draft.resolve_hint == draft.text and draft.quote == reason
    assert "as the seat described" not in draft.resolve_hint


@pytest.mark.parametrize("name", RUNS)
def test_report_lists_show_the_action_not_the_complaint(name: str) -> None:
    from domain.report import decisions, open_conditions

    run = state(name)
    tracker = flag_decisions(replay(name), "tm", run.estimate)
    for line in open_conditions(tracker):
        assert any(line in (t.resolve_hint, t.text) for t in tracker)
    hints = {t.resolve_hint for t in tracker if t.resolve_hint}
    assert set(open_conditions(tracker)) <= hints | {t.text for t in tracker}
    # Phase 4e: decisions show their code-written titles, never a seat's hint.
    assert set(decisions(tracker)) <= {
        "Choose the commercial model",
        "Choose how to handle the dates",
        "Make this decision",
    }


# --- Item 5: requirements from the brief ---

# What the brief asks for that neither run's proposal mentions, each with its exact words.
MISSED = [
    ("Customer data stays in the EU", "constraint", "requires all customer data to stay in the EU"),
    (
        "Production access only for named people",
        "constraint",
        "access to production limited to named people",
    ),
    (
        "Hand over with documentation and a runbook",
        "goal",
        "handed over with documentation and a runbook",
    ),
    (
        "Winter billing peak in late February",
        "risk",
        "Winter bills go out in the last week of February",
    ),
    ("Phase 2 decision in March", "later_phase", "will be taken in March"),
]


@pytest.mark.parametrize("name", RUNS)
def test_the_requirements_the_runs_missed_are_quoted_and_show_as_gaps(name: str) -> None:
    from domain.requirements import coverage_line, numbered, requirement_gaps
    from guards.output import contains_quote
    from schemas.case_file import Requirement

    run = state(name)
    assert all(contains_quote(quote, run.brief) for _, _, quote in MISSED)
    reqs = numbered([Requirement(text=t, kind=k, quote=q) for t, k, q in MISSED])
    # The recorded claims have no covers: every requirement is a gap, and the line says so.
    assert [r.id for r in requirement_gaps(reqs, run.claims)] == ["R1", "R2", "R3", "R4", "R5"]
    assert coverage_line(reqs, run.claims) == "0 of 5 extracted requirements covered"


def test_the_report_shows_the_coverage_tile_and_lists_the_gaps() -> None:
    from domain.report import build_report
    from schemas.case_file import Requirement

    run = state("brightwater-run-2.json")
    reqs = [
        Requirement(id=f"R{i}", text=t, kind=k, quote=q) for i, (t, k, q) in enumerate(MISSED, 1)
    ]
    claims = [c.model_copy(update={"covers": ["R1"]}) if c.id == "C3" else c for c in run.claims]
    case_file = run.case_file.model_copy(update={"requirements": reqs})
    report = build_report(run.model_copy(update={"case_file": case_file, "claims": claims}))
    tile = next(n for n in report.numbers if n.label == "Requirements from the brief")
    assert tile.value == "1 of 5 extracted requirements covered"
    assert report.requirement_gaps == [t for t, _, _ in MISSED[1:]]


# --- Item 7: our own commitments go to their section ---

SECTION_CASES = [
    ("change_control", "add", "assumptions", "team_cost"),
    ("acceptance_payment", "assume", "assumptions", "team_cost"),
    ("data_protection", "add", "assumptions", "risks"),
    ("access_control", "add", "proposed_solution", "risks"),
    ("data_rules_fit", "assume", "risks", "assumptions"),
]


@pytest.mark.parametrize(("line", "action", "chosen", "expected"), SECTION_CASES)
def test_answers_to_checklist_lines_go_to_their_section_as_our_commitment(
    line: str, action: str, chosen: str, expected: str
) -> None:
    import config

    run = state("brightwater-run.json")
    # Phase 10c: only a client item can be an assumption; our own terms are always ours.
    kind = "C" if action == "assume" and line not in config.OWN_TERMS_ITEMS else "O"
    tracker = [
        TrackerItem(id="O9", seat="security", kind=kind, text="x", item_id=line, raised_round=1)
    ]
    text = "We will document every scope change in a written change request."
    if action == "assume":
        text = "Confirm with the client: the acceptance milestones the finance team will sign."
    change = Change(objection_id="O9", action=action, text=text, section=chosen)
    claims, applied, _ = apply_bid_changes(run.claims, tracker, [change], 1)
    if kind == "O" and action == "assume":
        assert applied[0].outcome == "ours_to_answer"
        return
    assert applied[0].outcome == "applied"
    added = claims[-1]
    # Phase 4d: our own term is OUR COMMITMENT; an "assume" for the client stays TO CONFIRM.
    origin = "assumption" if action == "assume" else "commitment"
    assert (added.section, added.origin) == (expected, origin)


def test_an_objection_without_a_checklist_line_keeps_the_model_section() -> None:
    run = state("brightwater-run.json")
    tracker = [TrackerItem(id="O9", seat="cfo", kind="O", text="x", raised_round=1)]
    change = Change(
        objection_id="O9", action="add", text="We will hold a weekly review.", section="scope"
    )
    claims, _, _ = apply_bid_changes(run.claims, tracker, [change], 1)
    assert claims[-1].section == "scope"


# --- Item 8: one objection, one statement ---


def draft_one(name: str) -> list[Claim]:
    """The fixture's draft 1: every claim no Bid Manager change created."""
    made = {
        c.get("claim_id")
        for r in load(name)["revisions"]
        for c in r["changes"]
        if c["action"] in ("add", "assume")
    }
    return [c for c in state(name).claims if c.id not in made]


@pytest.mark.parametrize("name", RUNS)
def test_an_objection_answered_twice_edits_its_one_statement(name: str) -> None:
    run = state(name)
    tracker = [t.model_copy(update={"status": "open", "decision": False}) for t in run.tracker]
    tracker = flag_decisions(tracker, "tm", run.estimate)
    claims = draft_one(name)
    for bid_round in load(name)["revisions"]:
        changes = [
            Change.model_validate(
                {
                    "objection_id": c["objection_id"],
                    "action": c["action"],
                    "claim_id": c.get("claim_id"),
                    "text": c.get("new_text") or "",
                }
            )
            for c in bid_round["changes"]
            if c["outcome"] == "applied"
        ]
        claims, _, tracker = apply_bid_changes(claims, tracker, changes, bid_round["no"])
    answered = [c.answers for c in claims if c.answers]
    assert answered and len(answered) == len(
        set(answered)
    )  # never two statements for one objection


def test_the_second_answer_replaces_the_first_text_under_the_same_id() -> None:
    claims = [Claim(id="C1", section="scope", text="Support.", origin="proposal")]
    tracker = [
        TrackerItem(
            id="O6",
            seat="security",
            kind="O",
            text="Data rules",
            item_id="data_rules_fit",
            raised_round=1,
        )
    ]
    first = Change(
        objection_id="O6", action="add", text="We will check which data rules apply at kickoff."
    )
    claims, _, _ = apply_bid_changes(claims, tracker, [first], 1)
    second = Change(
        objection_id="O6",
        action="add",
        text="We will follow the client's data rules in every change.",
    )
    claims, applied, _ = apply_bid_changes(claims, tracker, [second], 2)
    assert [c.id for c in claims] == ["C1", "C2"]
    assert claims[1].text == "We will follow the client's data rules in every change."
    assert (applied[0].action, applied[0].claim_id, applied[0].outcome) == (
        "replace",
        "C2",
        "applied",
    )


def test_a_statement_in_team_and_cost_that_answers_an_objection_stays_editable() -> None:
    claims = [
        Claim(
            id="C1",
            section="team_cost",
            text="Changes go through a written request.",
            origin="assumption",
            answers="O4",
        )
    ]
    tracker = [
        TrackerItem(
            id="O4",
            seat="procurement",
            kind="O",
            text="x",
            item_id="change_control",
            raised_round=1,
        )
    ]
    change = Change(
        objection_id="O4",
        action="add",
        text="We will agree each scope change in writing before work starts.",
    )
    new, applied, _ = apply_bid_changes(claims, tracker, [change], 2)
    assert applied[0].outcome == "applied" and len(new) == 1
    assert (new[0].section, new[0].origin) == ("team_cost", "assumption")


# --- Item 9: near-duplicate statements ---


def test_the_budget_constraints_pair_from_run_two_is_one_statement() -> None:
    from domain.claims import near_duplicate

    run = state("brightwater-run-2.json")
    texts = {c.id: c.text for c in run.claims}
    first, second = (
        texts["C27"],
        texts["C33"],
    )  # "tied to budget constraints" / "tied to the budget constraints"
    others = [c for c in run.claims if c.id != "C33"]
    assert near_duplicate(others, second)
    change = Change(objection_id="C3", action="assume", text=second)
    assert apply_change(others, change).refused == "duplicate"
    assert first != second


def test_a_different_statement_is_not_a_near_duplicate() -> None:
    from domain.claims import near_duplicate

    claims = [
        Claim(id="C1", section="risks", text="Personal data is encrypted in transit and at rest.")
    ]
    assert not near_duplicate(claims, "Production access is limited to named engineers.")
    assert near_duplicate(claims, "personal data will be encrypted in transit and at rest")
    assert not near_duplicate(
        claims, "personal data will be encrypted in transit and at rest", skip="C1"
    )


# --- Item 10: no invented status or facts ---

STATUS_TEXTS = {
    "brightwater-run.json": ["C25"],  # "fully integrated into our operational procedures"
    "brightwater-run-2.json": ["C13", "C34"],  # "formally verified ... read-only", "is established"
}


@pytest.mark.parametrize("name", RUNS)
def test_revision_text_that_states_a_status_is_refused(name: str) -> None:
    run = state(name)
    texts = {c.id: c.text for c in run.claims}
    for claim_id in STATUS_TEXTS[name]:
        change = Change(objection_id="O9", action="add", text=texts[claim_id])
        assert apply_change(draft_one(name), change).refused == "status", texts[claim_id]


def test_read_only_needs_the_brief_to_say_so() -> None:
    run = state("brightwater-run-2.json")
    tracker = [
        TrackerItem(id="O7", seat="enterprise_architect", kind="O", text="x", raised_round=1)
    ]
    change = Change(
        objection_id="O7", action="add", text="We will keep the billing integration read-only."
    )
    _, applied, _ = apply_bid_changes(
        draft_one("brightwater-run-2.json"), tracker, [change], 2, run.brief
    )
    assert applied[0].outcome == "unsupported"
    _, allowed, _ = apply_bid_changes(
        draft_one("brightwater-run-2.json"), tracker, [change], 2, "A read-only copy."
    )
    assert allowed[0].outcome == "applied"


def test_a_refused_client_item_change_gets_the_retry() -> None:
    from agents.bid_manager import missing_ids
    from schemas.revision import AppliedChange

    item = TrackerItem(id="C4", seat="security", kind="C", text="Data rules", raised_round=1)
    refused = AppliedChange(
        objection_id="C4", action="assume", outcome="status", proposed_text="x is established."
    )
    assert missing_ids([item], [refused]) == ["C4"]
    assert missing_ids([item], []) == []  # a client item nobody answered needs no retry


def test_the_design_uses_named_systems_and_no_invented_read_only() -> None:
    from domain.design import checked_design
    from schemas.answers import SolutionArchitectAnswer
    from schemas.case_file import NamedSystem

    run = state("brightwater-run-2.json")
    design = SolutionArchitectAnswer.model_validate(load("brightwater-run-2.json")["design"])
    assert design.integrations[0].system == "Existing Systems" and design.integrations[0].read_only
    systems = [NamedSystem(name="legacy billing system", quote="A legacy billing system")]
    checked = checked_design(design, systems, run.brief)
    assert checked.integrations == []  # the generic "Existing Systems" is dropped
    named = design.model_copy(
        update={
            "integrations": [
                design.integrations[0].model_copy(update={"system": "Legacy billing system"})
            ]
        }
    )
    [kept] = checked_design(named, systems, run.brief).integrations
    assert kept.read_only is None  # the brief never says read-only


def test_a_draft_statement_saying_read_only_is_left_out_unless_the_brief_says_it() -> None:
    from domain.design import without_unsupported_read_only

    claims = [
        Claim(id="C1", section="scope", text="The integration stays read-only."),
        Claim(id="C2", section="scope", text="We fix the billing pipeline."),
    ]
    kept = without_unsupported_read_only(claims, "Fix the pipeline.")
    assert [c.id for c in kept if c.section == "scope"] == ["C2"]
    assert without_unsupported_read_only(claims, "A read-only copy is fine.") == claims


# --- Item 12: the cost tile ---


def test_a_two_stage_estimate_shows_the_total_with_each_stage_in_the_note() -> None:
    from domain.report import cost_number

    tile = cost_number(state("brightwater-run-2.json"))
    assert (tile.label, tile.value, tile.note) == (
        "Cost",
        "$81,000",
        "Stage 1 $40,500, Stage 2 $40,500",
    )


def test_a_one_stage_estimate_shows_cost_without_a_stage_name_or_repeated_total() -> None:
    from domain.report import cost_number

    tile = cost_number(state("brightwater-run.json"))
    assert (tile.label, tile.value, tile.note) == ("Cost", "$81,000", "150 engineer-days")


# --- Item 13: the headline when the score did not improve ---


@pytest.mark.parametrize(
    ("name", "start"),
    [
        ("brightwater-run.json", "Draft 1 scored 6.5. After 2 revision rounds it scored 5.9."),
        ("brightwater-run-2.json", "Draft 1 scored 6.7. After 2 revision rounds it scored 6.7."),
    ],
)
def test_the_headline_names_what_holds_the_score_back_when_it_did_not_rise(
    name: str, start: str
) -> None:
    from domain.report import headline

    run = state(name)
    tracker = flag_decisions(run.tracker, "tm", run.estimate)
    text = headline(run.rounds, len(run.revisions), tracker)
    # Phase 4e: these runs have other open items too, so pricing is not blamed alone.
    assert text == f"{start} The score did not improve; the open decisions are what hold it back."
    only_pricing = [t for t in tracker if t.decision_kind == "pricing"]
    assert headline(run.rounds, len(run.revisions), only_pricing) == (
        f"{start} The score did not improve; the open pricing decision is what holds it back."
    )
    no_decision = [t.model_copy(update={"decision": False}) for t in run.tracker]
    assert headline(run.rounds, len(run.revisions), no_decision) == start


def test_brightwater_options_never_fall_back_to_the_current_model() -> None:
    from domain.requirements import contract_type_from_brief
    from domain.tracker import pricing_options

    run = state("brightwater-run.json")
    options = pricing_options(contract_type_from_brief(run.brief), run.estimate)
    assert options[0] == "Keep time and materials"
