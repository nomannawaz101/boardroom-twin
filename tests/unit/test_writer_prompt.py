"""The Proposal Writer's prompt (Phase 9b): the executive summary opens with the client's name.
Only the rule is checked here; code never writes the name into a statement."""

import config
from agents.common import system_prompt

RULE = (
    'The first claim in executive_summary names the client exactly as the case file\'s "client" '
    "gives it, once, in plain wording."
)


def test_the_executive_summary_rule_is_in_the_writers_prompt() -> None:
    prompt = system_prompt("proposal_manager", min_claims=12, max_claims=24, max_words=30)
    assert RULE in prompt
    assert prompt.count("executive_summary names the client") == 1


def test_the_rule_names_no_client() -> None:
    prompt = system_prompt("proposal_manager", min_claims=12, max_claims=24, max_words=30)
    assert not [name for name in config.SAMPLE_CLIENTS if name in prompt]
