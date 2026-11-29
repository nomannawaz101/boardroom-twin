"""Signing the run state that travels in the browser between stages (plan G16). Pure code.

The seal is one opaque token, `v2.<payload>.<mac>`: the payload is the state's JSON as the
server wrote it, base64url-encoded, and the mac is HMAC-SHA256 with STATE_SECRET over the
exact text `v2.<payload>`. The browser stores the token and sends it back unchanged; the
server checks the mac over those same bytes and then reads the state from the payload.

Nothing is signed over JSON that the browser parsed and wrote again: its JSON turns 12000.0
into 12000, so a seal over re-serialised JSON failed after any stage that recorded such a
number (the draft's cost calculator does). The seal covers only the secret and the payload
bytes: no session, address, browser or time. It protects integrity only: an unchanged older
token still passes (no database), and the signed cost is not a spending cap.
"""

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from schemas.state import RunState

STATE_VERSION = 2
TOKEN_PREFIX = f"v{STATE_VERSION}"
# Which stage a request may follow: the stage the state it carries was sealed after.
FOLLOWS: dict[str, tuple[str, ...]] = {
    "draft": ("discover",),
    "board": ("draft",),
    "retry_seat": ("board", "revise"),
    "revise": ("board", "revise"),
    "report": ("board", "revise"),
}

Reason = Literal["bad_signature", "wrong_version", "malformed"]


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def payload_of(state: RunState) -> bytes:
    """The state as sealed: every field but the seal, keys sorted, no spaces."""
    body = state.model_dump(mode="json", exclude={"seal"})
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def mac_of(signed_text: str, secret: bytes) -> str:
    return b64(hmac.new(secret, signed_text.encode("ascii"), hashlib.sha256).digest())


def token_for(state: RunState, secret: bytes) -> str:
    signed_text = f"{TOKEN_PREFIX}.{b64(payload_of(state))}"
    return f"{signed_text}.{mac_of(signed_text, secret)}"


def sealed(state: RunState, secret: bytes) -> RunState:
    """The state with its token in `seal`; without a secret it goes unsealed."""
    unsigned = state.model_copy(update={"state_version": STATE_VERSION, "seal": ""})
    if not secret:
        return unsigned
    return unsigned.model_copy(update={"seal": token_for(unsigned, secret)})


@dataclass(frozen=True)
class Opened:
    """A checked token: the state it carries, or why it was refused (never the state)."""

    state: RunState | None
    reason: Reason | None = None
    parts: tuple[int, ...] = ()  # lengths of the token's parts, for the log


def open_token(token: str, secret: bytes) -> Opened:
    """Check the mac over the token's exact text, then read the state from its payload."""
    parts = token.split(".") if token else []
    lengths = tuple(len(p) for p in parts)
    if len(parts) != 3 or not all(parts):
        return Opened(None, "malformed", lengths)
    version, payload, mac = parts
    if version != TOKEN_PREFIX:
        return Opened(None, "wrong_version", lengths)
    if not hmac.compare_digest(mac, mac_of(f"{version}.{payload}", secret)):
        return Opened(None, "bad_signature", lengths)
    try:
        state = RunState.model_validate(json.loads(unb64(payload)))
    except (ValueError, binascii.Error, ValidationError):
        return Opened(None, "malformed", lengths)
    return Opened(state.model_copy(update={"seal": token}), None, lengths)


def may_follow(request: str, stage: str | None) -> bool:
    return stage in FOLLOWS.get(request, ())
