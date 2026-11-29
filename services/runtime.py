"""Per-request wiring: the run mode, the live model and today's date. Tests override these."""

import hmac
from datetime import date
from typing import Annotated

from fastapi import Header

import config
from config import RunMode
from domain.errors import BadPasscode, LiveRunsPaused
from llm.client import Runtime
from llm.gateway import GatewayModel
from llm.modes import choose_mode


def current_mode() -> RunMode:
    return choose_mode()


def passcode_ok(given: str | None) -> bool:
    """With PASSCODE set, a live stage needs the same passcode (constant-time compare). The
    passcode is never logged or stored."""
    expected = config.passcode()
    if not expected:
        return True
    return hmac.compare_digest((given or "").encode(), expected.encode())


def require_live(
    x_passcode: Annotated[str | None, Header(alias=config.PASSCODE_HEADER)] = None,
) -> None:
    """Runs before every model stage, before the model client exists: sample mode refuses
    (no model call can happen), and with PASSCODE set a wrong or missing passcode refuses."""
    if current_mode() == "sample":
        raise LiveRunsPaused()
    if not passcode_ok(x_passcode):
        raise BadPasscode()


def make_runtime() -> Runtime:
    """The model client for a live stage; never built in sample mode."""
    mode = current_mode()
    if mode == "sample":
        raise LiveRunsPaused()
    return Runtime(model=GatewayModel.from_env(), lite=mode == "lite")


def today() -> date:
    return date.today()
