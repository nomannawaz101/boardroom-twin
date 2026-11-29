"""Signed run state between stages (Phase 6, item 1; fixed in 6b). Fake model only.

The live failure: after the draft, every board request was refused ("seal does not hold"). The
old seal was made over the state's JSON, and the browser's JSON turns 12000.0 into 12000 in the
cost calculator's tool record, so the JSON signed again on the server no longer matched. The
seal is now one opaque token that the page sends back unchanged.
"""

import hashlib
import hmac
import json
import logging
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import pytest

import config
from domain.sealing import open_token, payload_of, sealed
from schemas.state import RunState
from schemas.step import StepRecord, ToolCallRecord
from tests.integration.conftest import Scripted
from tests.integration.test_board import NORTHWIND_ANSWERS
from tests.integration.test_stages import NORTHWIND_CASE, client, draft_script, form, reply_json

SIGNING = "fixture-signing-key"  # a test value, not a real key
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FIXTURE = FIXTURES / "northwind-claude-run-2.json"
MERIDIAN = [
    (FIXTURES / "briefs" / name).read_text(encoding="utf-8")
    for name in ("meridian-brief.txt", "meridian-brief-ascii.txt")
]
REFUSED = (
    "This run's saved data was changed or comes from another session, so it cannot "
    "continue. Please start a new run."
)
TRICKY = (
    "“curly” – — a b • café €1,000 £900 \U0001f680 "
    "اردو العربية     tab\there "
    "crlf\r\nend " + "a very long line " * 600
)


@pytest.fixture
def signed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STATE_SIGNING", raising=False)
    monkeypatch.setenv("STATE_SECRET", SIGNING)


# A long brief is read again in parts (4 for the Meridian briefs): one answer each.
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 4


def as_the_page(value: Any) -> Any:  # noqa: ANN401 - any JSON value
    """What the browser's JSON.parse then JSON.stringify does to numbers: a whole float loses
    its ".0", a large integer becomes the nearest double, and -0 becomes 0."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, float):
        return 0 if value == 0 else int(value) if value.is_integer() else value
    if isinstance(value, int):
        return int(float(value)) if abs(value) > 2**53 else value
    if isinstance(value, dict):
        return {k: as_the_page(v) for k, v in value.items()}
    return [as_the_page(v) for v in value]


def discover_body(scripted: Scripted, brief: str | None = None) -> dict[str, Any]:
    scripted.load(
        [
            reply_json(NORTHWIND_CASE),
            reply_json(NORTHWIND_CASE),
            *PARTS_ANSWERS,
        ]
    )
    return client.post("/api/discover", json=form(brief) if brief else form()).json()


def drafted(scripted: Scripted, sent: dict[str, Any]) -> dict[str, Any]:
    scripted.load(draft_script())
    return client.post("/api/draft", json=sent).json()


def voted(scripted: Scripted, sent: dict[str, Any]) -> Any:  # noqa: ANN401
    scripted.load([reply_json(a) for a in NORTHWIND_ANSWERS])
    return client.post("/api/board", json=sent)


def token_only(state: dict[str, Any]) -> dict[str, Any]:
    return {"seal": state["seal"]}


# --- The live failure, reproduced: the page's own round trip ---


def test_the_board_accepts_the_state_after_the_pages_json_round_trip(
    signed: None, scripted: Scripted
) -> None:
    state = discover_body(scripted)["state"]
    draft = drafted(scripted, token_only(state))
    assert "error" not in draft
    # The whole state object as the old page sent it, numbers changed by the browser's JSON.
    sent = as_the_page(json.loads(json.dumps(draft["state"])))
    tool = sent["steps"][2]["tool_calls"][0]["result"]
    assert tool["total"] == 12000 and isinstance(tool["total"], int)  # was 12000.0
    response = voted(scripted, sent)
    assert response.status_code == 200, response.json()
    assert voted(scripted, token_only(draft["state"])).status_code == 200


def test_the_old_seal_over_json_breaks_on_that_round_trip(signed: None, scripted: Scripted) -> None:
    """The old rule, kept here to show the cause: HMAC over the state's canonical JSON."""
    draft = drafted(scripted, token_only(discover_body(scripted)["state"]))["state"]

    def old_seal(state: dict[str, Any]) -> str:
        model = RunState.model_validate(state)
        body = json.dumps(
            model.model_dump(mode="json", exclude={"seal"}),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
        head = f"{model.state_version}|{model.stage}|".encode()
        return hmac.new(SIGNING.encode(), head + body, hashlib.sha256).hexdigest()

    assert old_seal(draft) != old_seal(as_the_page(draft))  # the live refusal
    assert open_token(draft["seal"], SIGNING.encode()).reason is None  # the token is unchanged


@pytest.mark.parametrize("brief", MERIDIAN, ids=["meridian", "meridian-ascii"])
def test_a_long_brief_goes_through_every_stage(
    signed: None, scripted: Scripted, brief: str
) -> None:
    assert 11_000 < len(brief) <= config.BRIEF_MAX_CHARS
    found = discover_body(scripted, brief)
    assert "error" not in found, found
    draft = drafted(scripted, token_only(found["state"]))
    assert "error" not in draft, draft
    board = voted(scripted, token_only(draft["state"]))
    assert board.status_code == 200 and "error" not in board.json()
    state = board.json()["state"]
    assert open_token(state["seal"], SIGNING.encode()).state.brief == found["brief"]
    # Reported size of the signed state after the board, for this brief.
    assert len(state["seal"].encode()) < 4_500_000 / 20


def test_any_text_or_number_survives_the_token(signed: None) -> None:
    record = ToolCallRecord(
        tool="cost_calculator",
        input={"rate": 600.0, "days": 7.0, "sum": 0.1 + 0.2, "big": 2**60, "neg": -0.0},
        result={"total": 24000.0, "none": None, "nested": {"x": [1.0, -0.0, 10**20]}},
        ok=True,
        ms=3,
    )
    step = StepRecord(
        agent="delivery_manager",
        label="Delivery Manager",
        tier="haiku",
        model="m",
        badge="b",
        stage=2,
        start_ms=0,
        duration_ms=1,
        tokens_in=1,
        tokens_out=1,
        cost_usd=0.0,
        tool_calls=[record],
        status="ok",
    )
    state = RunState(run_id="r1", mode="full", brief=TRICKY, steps=[step], stage="draft")
    token = sealed(state, SIGNING.encode()).seal
    # The page keeps the token as a string: JSON out and back in cannot change it.
    assert json.loads(json.dumps({"seal": token}))["seal"] == token
    opened = open_token(token, SIGNING.encode())
    assert opened.reason is None and opened.state is not None
    assert opened.state.brief == TRICKY
    assert payload_of(opened.state) == payload_of(sealed(state, SIGNING.encode()))


# --- Two instances: one signs, the other checks (real HTTP, separate processes) ---


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def post(port: int, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_two_instances_with_the_same_key_accept_each_others_states() -> None:
    env = {**os.environ, "STATE_SECRET": SIGNING}
    env.pop("STATE_SIGNING", None)
    ports = [free_port(), free_port()]
    root = Path(__file__).resolve().parents[2]
    servers = [
        subprocess.Popen(
            [sys.executable, "-m", "tests.integration.fake_model_server", str(port)],
            cwd=root,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for port in ports
    ]
    try:
        for port in ports:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1)
                    break
                except OSError:
                    time.sleep(0.1)
        a, b = ports
        status, found = post(a, "/api/discover", form(MERIDIAN[0]))
        assert status == 200 and "error" not in found
        # The page parses each answer and sends back only the token.
        status, draft = post(b, "/api/draft", token_only(as_the_page(found["state"])))
        assert status == 200 and "error" not in draft, draft
        status, board = post(a, "/api/board", token_only(as_the_page(draft["state"])))
        assert status == 200 and "error" not in board, board
        # The whole parsed state, as an older page sent it, is accepted too.
        status, again = post(b, "/api/board", as_the_page(draft["state"]))
        assert status == 200 and "error" not in again, again
    finally:
        for server in servers:
            server.terminate()
            server.wait(timeout=10)


# --- Refusals: one plain message, a reason code for the network tab and the log ---


def refused(response: Any, reason: str) -> None:  # noqa: ANN401
    assert response.status_code == 409
    assert response.json() == {"error": "state_refused", "message": REFUSED, "reason": reason}


def test_a_tampered_token_is_refused_before_any_model_call(
    signed: None, scripted: Scripted, caplog: pytest.LogCaptureFixture
) -> None:
    draft = drafted(scripted, token_only(discover_body(scripted)["state"]))["state"]
    version, payload, mac = draft["seal"].split(".")
    body = json.loads(open_token(draft["seal"], SIGNING.encode()).state.model_dump_json())
    body["estimate"]["total"] = 1.0
    changed = json.dumps(body).encode()
    import base64

    forged = base64.urlsafe_b64encode(changed).rstrip(b"=").decode()
    with caplog.at_level(logging.WARNING, logger="boardroom"):
        scripted.load([])
        refused(
            client.post("/api/board", json={"seal": f"{version}.{forged}.{mac}"}), "bad_signature"
        )
    assert scripted.model.requests == []
    line = next(r.message for r in caplog.records if "refused a run state" in r.message)
    assert "reason=bad_signature" in line and "bytes" in line and "payload=" in line
    assert (
        SIGNING not in caplog.text and forged not in caplog.text and "Northwind" not in caplog.text
    )


def test_a_token_signed_with_another_key_is_refused(
    signed: None, scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = discover_body(scripted)["state"]
    monkeypatch.setenv("STATE_SECRET", "fixture-other-signing-key")
    refused(client.post("/api/draft", json=token_only(state)), "bad_signature")


@pytest.mark.parametrize(
    ("token", "reason"),
    [
        ("", "malformed"),
        ("not-a-token", "malformed"),
        ("v2.only-two", "malformed"),
        ("v1.e30.abc", "wrong_version"),
        ("v9.e30.abc", "wrong_version"),
    ],
)
def test_a_broken_or_old_token_is_refused_with_its_reason(
    signed: None, scripted: Scripted, token: str, reason: str
) -> None:
    refused(client.post("/api/draft", json={"seal": token, "run_id": "r", "brief": "b"}), reason)
    assert scripted.model.requests == []


def test_a_state_from_one_run_is_refused_for_another_runs_id_or_brief(
    signed: None, scripted: Scripted
) -> None:
    state = discover_body(scripted)["state"]
    refused(
        client.post("/api/draft", json={**token_only(state), "run_id": "another"}), "state_mismatch"
    )
    other = {**token_only(state), "brief": MERIDIAN[1]}
    refused(client.post("/api/draft", json=other), "state_mismatch")


def test_a_stage_that_cannot_follow_is_refused(signed: None, scripted: Scripted) -> None:
    state = discover_body(scripted)["state"]
    refused(client.post("/api/report", json=token_only(state)), "stage_order")


def test_edits_to_the_visible_copy_are_ignored(signed: None, scripted: Scripted) -> None:
    """The token is what counts: a changed copy beside it changes nothing that was signed."""
    draft = drafted(scripted, token_only(discover_body(scripted)["state"]))["state"]
    changed = {**draft, "claims": [], "estimate": None}
    response = voted(scripted, changed)
    assert response.status_code == 200
    assert response.json()["state"]["estimate"] == draft["estimate"]


def test_an_unchanged_older_token_is_still_accepted(signed: None, scripted: Scripted) -> None:
    # The known and accepted limit: no database, so an unchanged state can be sent again. There
    # is no expiry, so a stage that comes minutes or hours later still works.
    state = discover_body(scripted)["state"]
    first = drafted(scripted, token_only(state))
    again = drafted(scripted, token_only(state))
    assert "error" not in first and "error" not in again


# --- The signing key: never generated, strict on Vercel ---


def test_on_vercel_without_a_key_every_stage_answers_503_before_any_model_call(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("STATE_SIGNING", "off")  # not honoured on Vercel
    for value in ("", "   ", "short-key", '"  "'):
        monkeypatch.setenv("STATE_SECRET", value)
        scripted.load([reply_json(NORTHWIND_CASE)])
        for path, body in [
            ("/api/discover", form()),
            ("/api/draft", {"seal": "x"}),
            ("/api/board", {"seal": "x"}),
            ("/api/board/retry", {"state": {"seal": "x"}, "seat_id": "cfo"}),
            ("/api/revise", {"state": {"seal": "x"}, "round_no": 1}),
            ("/api/report", {"seal": "x"}),
        ]:
            response = client.post(path, json=body)
            assert response.status_code == 503, (path, value)
            assert response.json() == {
                "error": "state_secret_missing",
                "message": "Live runs are not available right now. Please try again later.",
                "reason": "secret_not_set",
            }
        assert scripted.model.requests == []
        assert client.get("/api/health").json()["state_secret_set"] is False


def test_the_key_is_read_without_spaces_or_quotes(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("STATE_SECRET", f'  "{SIGNING}"\n')
    assert config.state_secret() == SIGNING.encode()
    assert client.get("/api/health").json()["state_secret_set"] is True
    state = discover_body(scripted)["state"]
    assert state["seal"].startswith("v2.")
    monkeypatch.setenv("STATE_SECRET", SIGNING)  # the same key without the quotes
    assert "error" not in drafted(scripted, token_only(state))


def test_outside_vercel_an_unset_key_uses_the_fixed_development_key(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.sealed import signing_warning

    monkeypatch.delenv("STATE_SIGNING", raising=False)
    monkeypatch.delenv("STATE_SECRET", raising=False)
    assert config.state_secret() == config.DEV_STATE_SECRET  # fixed, never generated
    assert config.state_secret() == config.state_secret()
    assert signing_warning() == (
        "STATE_SECRET is not set: a fixed development key signs run states (local only)."
    )
    state = discover_body(scripted)["state"]
    assert open_token(state["seal"], config.DEV_STATE_SECRET).reason is None
    assert client.get("/api/health").json()["state_secret_set"] is False


def test_the_startup_line_on_vercel_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from services.sealed import signing_warning

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("STATE_SECRET", raising=False)
    assert signing_warning() == "STATE_SECRET is not set: live runs answer 503."
    monkeypatch.setenv("STATE_SECRET", SIGNING)
    assert signing_warning() == ""


# --- Limits ---


def test_a_brief_over_the_limit_gets_a_plain_message_not_a_cut(scripted: Scripted) -> None:
    scripted.load([reply_json(NORTHWIND_CASE)])
    response = client.post("/api/discover", json=form("x" * 15_001))
    assert response.status_code == 422
    assert response.json()["message"] == (
        "The brief has 15,001 characters. The limit is 15,000. Please shorten it."
    )
    assert scripted.model.requests == []


def test_a_full_run_state_stays_far_under_the_request_limit() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = RunState.model_validate({k: v for k, v in data.items() if k != "report"})
    full = sealed(state.model_copy(update={"stage": "revise"}), SIGNING.encode())
    token = len(full.seal.encode())
    response = len(full.model_dump_json().encode())  # the state and its token
    assert token < 4_500_000 / 20  # what the page sends back
    assert response < 4_500_000 / 10  # what a stage answers with
