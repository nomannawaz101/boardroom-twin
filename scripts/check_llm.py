"""Check the model gateway for one tier: three model calls, nothing more.

1. JSON mode (response_format json_object) with temperature and max_tokens set: does the tier
   answer, is the answer JSON, are token counts returned, how long it takes, and which
   rate-limit headers are visible.
2. One tool call with the cost calculator tool exactly as the app offers it. The tool runs
   locally on the model's arguments; the result is not sent back (no second call).
3. A JSON-schema style response_format.

Listing the models is not a model call and checks the base path. Prints PASS or FAIL per check
with counts and timings only. Never prints a key, an address, a model name or a model reply;
on an error it prints the status code and which request parameter the error names, if any.

Usage: python scripts/check_llm.py --tier main|fast
"""

import argparse
import json
import logging
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import openai  # noqa: E402
from openai import OpenAI  # noqa: E402

import config  # noqa: E402
from llm.usage import cost_usd  # noqa: E402
from tools import cost_calculator  # noqa: E402
from tools.registry import ToolContext, run_tool  # noqa: E402

log = logging.getLogger("check_llm")

# Request parameters an error message may name; only these words are ever printed from it.
PARAMETERS = ("temperature", "max_tokens", "response_format", "json_schema", "tools", "tool_choice")
RATE_HEADER_WORDS = ("ratelimit", "rate-limit", "retry-after")
TEMPERATURE = 0.2
SCHEMA_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "ok_answer",
        "schema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
            "required": ["ok"],
            "additionalProperties": False,
        },
    },
}


class CheckFailed(Exception):
    """A check ran but the answer was wrong; the message is a fixed safe phrase."""


class Totals:
    def __init__(self, tier: config.Tier) -> None:
        self.tier = tier
        self.calls = 0
        self.tokens_in = 0
        self.tokens_out = 0

    def add(self, usage: Any) -> bool:  # noqa: ANN401 - the SDK's usage object
        self.calls += 1
        if usage is None:
            return False
        self.tokens_in += usage.prompt_tokens or 0
        self.tokens_out += usage.completion_tokens or 0
        return True

    def cost(self) -> float:
        return cost_usd(self.tier, self.tokens_in, self.tokens_out)


def make_client(tier: config.Tier) -> tuple[OpenAI, str]:
    names = (config.LLM_BASE_URL_VAR, config.LLM_API_KEY_VAR, config.TIER_MODEL_VARS[tier])
    missing = [n for n in names if not os.getenv(n)]
    if missing:
        raise CheckFailed("missing settings: " + ", ".join(missing))
    client = OpenAI(
        base_url=os.environ[config.LLM_BASE_URL_VAR],
        api_key=os.environ[config.LLM_API_KEY_VAR],
        timeout=config.LLM_TIMEOUT_S,
        max_retries=0,  # one call per check, never a retry loop
    )
    return client, os.environ[config.TIER_MODEL_VARS[tier]]


def call(client: OpenAI, totals: Totals, **request: Any) -> tuple[Any, dict[str, str], float]:  # noqa: ANN401
    started = time.monotonic()
    raw = client.chat.completions.with_raw_response.create(**request)
    seconds = time.monotonic() - started
    reply = raw.parse()
    usage_seen = totals.add(reply.usage)
    rate = {k: v for k, v in raw.headers.items() if any(w in k.lower() for w in RATE_HEADER_WORDS)}
    log.info(
        "      %.1f s, usage %s (in %s, out %s), finish %s",
        seconds,
        "returned" if usage_seen else "MISSING",
        reply.usage.prompt_tokens if reply.usage else "-",
        reply.usage.completion_tokens if reply.usage else "-",
        reply.choices[0].finish_reason,
    )
    return reply, rate, seconds


def check_json_mode(client: OpenAI, model: str, totals: Totals) -> None:
    reply, rate, _ = call(
        client,
        totals,
        model=model,
        max_tokens=config.CHECK_MAX_TOKENS,
        temperature=TEMPERATURE,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "Reply with only JSON."},
            {"role": "user", "content": 'Return exactly {"ok": true}.'},
        ],
    )
    names = sorted(rate) or ["none visible"]
    log.info("      rate-limit headers: %s", ", ".join(names))
    if json.loads(reply.choices[0].message.content or "null") != {"ok": True}:
        raise CheckFailed("JSON answer had the wrong shape")


def check_cost_tool(client: OpenAI, model: str, totals: Totals) -> None:
    reply, _, _ = call(
        client,
        totals,
        model=model,
        max_tokens=config.CHECK_MAX_TOKENS,
        temperature=TEMPERATURE,
        messages=[
            {"role": "system", "content": "Use the tools provided."},
            {
                "role": "user",
                "content": "Price one phase: 2 engineers for 10 working days at 600 USD a day.",
            },
        ],
        tools=[cost_calculator.SCHEMA],
        tool_choice="auto",
    )
    calls = reply.choices[0].message.tool_calls or []
    if not calls or calls[0].function.name != cost_calculator.NAME:
        raise CheckFailed("model did not call the cost calculator")
    outcome = run_tool(calls[0].function.name, calls[0].function.arguments, ToolContext())
    if not outcome.ok:
        raise CheckFailed("model sent arguments the cost calculator could not use")
    if outcome.result.get("total") != 12000:
        raise CheckFailed("cost calculator arguments gave an unexpected total")


def check_json_schema(client: OpenAI, model: str, totals: Totals) -> None:
    reply, _, _ = call(
        client,
        totals,
        model=model,
        max_tokens=config.CHECK_MAX_TOKENS,
        response_format=SCHEMA_FORMAT,
        messages=[{"role": "user", "content": 'Return {"ok": true}.'}],
    )
    answer = json.loads(reply.choices[0].message.content or "null")
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        raise CheckFailed("JSON-schema answer had the wrong shape")


def named_parameters(error: openai.APIStatusError) -> list[str]:
    """Which request parameters the error names: fixed words only, never the message."""
    text = f"{error.message} {error.body}".lower()
    return [p for p in PARAMETERS if p in text]


def run_check(
    name: str,
    check: Callable[[OpenAI, str, Totals], None],
    client: OpenAI,
    model: str,
    totals: Totals,
) -> bool:
    try:
        check(client, model, totals)
    except CheckFailed as failure:
        log.info("FAIL  %s: %s", name, failure)
        return False
    except openai.APIStatusError as error:
        totals.calls += 1
        named = ", ".join(named_parameters(error)) or "none named"
        log.info("FAIL  %s: HTTP %s, parameters named: %s", name, error.status_code, named)
        return False
    except Exception as error:  # noqa: BLE001 - only the type is shown, so nothing secret leaks
        log.info("FAIL  %s: %s", name, type(error).__name__)
        return False
    log.info("PASS  %s", name)
    return True


CHECKS: dict[str, Callable[[OpenAI, str, Totals], None]] = {
    "JSON mode with temperature and max_tokens": check_json_mode,
    "tool call (cost calculator)": check_cost_tool,
    "JSON-schema response_format": check_json_schema,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier", choices=["main", "fast"], default="main")
    tier: config.Tier = "sonnet" if parser.parse_args().tier == "main" else "haiku"
    # Only this script's logger prints; library loggers would print request URLs (the gateway host).
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        client, model = make_client(tier)
        listed = len(list(client.models.list()))  # not a model call
        log.info("PASS  list models (%d listed)", listed)
    except CheckFailed as failure:
        log.info("FAIL  setup: %s", failure)
        return 1
    except openai.APIStatusError as error:
        log.info("FAIL  list models: HTTP %s", error.status_code)
        return 1
    except Exception as error:  # noqa: BLE001
        log.info("FAIL  list models: %s", type(error).__name__)
        return 1
    totals = Totals(tier)
    results = []
    for name, check in CHECKS.items():
        ok = run_check(name, check, client, model, totals)
        results.append(ok)
    log.info(
        "TOTAL %d model calls, %d tokens in, %d tokens out, about $%.4f at list prices",
        totals.calls,
        totals.tokens_in,
        totals.tokens_out,
        totals.cost(),
    )
    log.info("OVERALL %s", "PASS" if all(results) else "FAIL")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
