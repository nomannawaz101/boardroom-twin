"""The Risk & Compliance Analyst's statements, checked by code. Pure code, no network.

Code owns the facts: a regulation may be named only from config.REGULATIONS for the client's
country (else "local data protection rules"); no rule, standard, figure or acronym that the
brief, the case file and that list do not contain; and every risk needs a requirement id or a
case-file fact behind it. What passes becomes ordinary statements in the proposal.
"""

from dataclasses import dataclass, field

import config
from domain.claims import near_duplicate, restates, stems
from domain.revision import invented_in
from schemas.answers import RiskAnalystAnswer
from schemas.case_file import CaseFile
from schemas.claims import ASSUMPTION_PREFIX, Claim, DraftClaim

REFUSED_INVENTED = "it names a rule, standard or figure the brief does not"
REFUSED_UNBACKED = "no requirement or case-file fact behind it"
REFUSED_LONG = f"over {config.CLAIM_MAX_WORDS} words"
REFUSED_REPEAT = "the proposal already says the same"
FACT_MIN_SHARED = 2  # a risk without requirement ids must share this many words with a fact


@dataclass(frozen=True)
class CheckedRisks:
    risks: list[DraftClaim] = field(default_factory=list)  # to Risks and mitigations
    notes: list[DraftClaim] = field(default_factory=list)  # to Assumptions, TO CONFIRM
    refused: list[str] = field(default_factory=list)  # one plain reason per refused statement


def allowed_rules(country_code: str) -> tuple[str, ...]:
    """The regulation names the analyst may use for the client's country."""
    return config.REGULATIONS.get(country_code, ())


def known_source(case_file: CaseFile, brief: str, rules: tuple[str, ...]) -> str:
    """Everything a statement may draw terms from: the brief, the case file and the rules."""
    return " ".join([brief, case_file.model_dump_json(), *rules, config.LOCAL_RULES_PHRASE])


def case_facts(case_file: CaseFile) -> set[str]:
    """Word stems of the case file's stated facts: warnings, the peak and requirement quotes."""
    texts = [w.text for w in case_file.warnings] + [w.quote for w in case_file.warnings]
    texts += [case_file.peak or "", case_file.peak_quote or ""]
    texts += [r.text for r in case_file.requirements] + [r.quote for r in case_file.requirements]
    return stems(" ".join(texts))


def check_answer(
    answer: RiskAnalystAnswer,
    case_file: CaseFile,
    brief: str,
    country_code: str,
    claims: list[Claim],
) -> CheckedRisks:
    rules = allowed_rules(country_code)
    source = known_source(case_file, brief, rules)
    ids = {r.id for r in case_file.requirements if r.id}
    facts = case_facts(case_file)
    kept = CheckedRisks()

    def refusal(text: str) -> str | None:
        if len(text.split()) > config.CLAIM_MAX_WORDS:
            return REFUSED_LONG
        if invented_in(text, source):
            return REFUSED_INVENTED
        if near_duplicate(claims, text) or restates(claims, text):
            return REFUSED_REPEAT
        return None

    for risk in answer.risks[: config.RISK_MAX]:
        text = risk.text.strip()
        covers = [rid for rid in risk.covers if rid in ids]
        reason = refusal(text)
        if reason is None and not covers and len(stems(text) & facts) < FACT_MIN_SHARED:
            reason = REFUSED_UNBACKED
        if not text:
            continue
        if reason:
            kept.refused.append(reason)
            continue
        kept.risks.append(DraftClaim(section="risks", text=text, origin="analyst", covers=covers))
    for note in answer.compliance[: config.COMPLIANCE_MAX]:
        text = note.text.strip().removeprefix(ASSUMPTION_PREFIX).strip()
        if not text:
            continue
        reason = refusal(text)
        if reason:
            kept.refused.append(reason)
            continue
        kept.notes.append(
            DraftClaim(section="assumptions", text=ASSUMPTION_PREFIX + text, origin="assumption")
        )
    return kept
