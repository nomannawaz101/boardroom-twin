"""Signing the run state that travels in the browser between stages (plan G16). Pure code.

The seal is HMAC-SHA256 over the state version, the stage and the state's canonical JSON, with
STATE_SECRET as the key. It protects integrity only: a changed state, or one signed with
another secret, is refused. It is not replay protection (an unchanged older state still
passes), and the signed cost is not a spending cap.
"""

import hashlib
import hmac
import json

from schemas.state import RunState

STATE_VERSION = 1
# Which stage a request may follow: the stage the state it carries was sealed after.
FOLLOWS: dict[str, tuple[str, ...]] = {
    "draft": ("discover",),
    "board": ("draft",),
    "retry_seat": ("board", "revise"),
    "revise": ("board", "revise"),
    "report": ("board", "revise"),
}


def canonical(state: RunState) -> bytes:
    """The state as signed: every field but the seal, keys sorted, no spaces."""
    body = state.model_dump(mode="json", exclude={"seal"})
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def seal_of(state: RunState, secret: bytes) -> str:
    header = f"{state.state_version}|{state.stage}|".encode()
    return hmac.new(secret, header + canonical(state), hashlib.sha256).hexdigest()


def sealed(state: RunState, secret: bytes) -> RunState:
    """The state with its seal; without a secret it goes unsealed."""
    unsigned = state.model_copy(update={"state_version": STATE_VERSION, "seal": ""})
    if not secret:
        return unsigned
    return unsigned.model_copy(update={"seal": seal_of(unsigned, secret)})


def seal_holds(state: RunState, secret: bytes) -> bool:
    """True when the state carries the seal this secret gives it (constant-time compare)."""
    if not state.seal or state.state_version != STATE_VERSION:
        return False
    return hmac.compare_digest(state.seal, seal_of(state, secret))


def may_follow(request: str, stage: str | None) -> bool:
    return stage in FOLLOWS.get(request, ())
