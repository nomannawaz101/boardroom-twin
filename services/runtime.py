"""Per-request wiring: the run mode, the live model and today's date. Tests override these."""

from datetime import date

from config import RunMode
from domain.errors import LiveRunsPaused
from llm.client import Runtime
from llm.gateway import GatewayModel
from llm.modes import choose_mode


def current_mode() -> RunMode:
    return choose_mode()


def make_runtime() -> Runtime:
    """The model client for a live stage. In sample mode it is never built: the request is
    refused first, so no model call can happen."""
    mode = current_mode()
    if mode == "sample":
        raise LiveRunsPaused()
    return Runtime(model=GatewayModel.from_env(), lite=mode == "lite")


def today() -> date:
    return date.today()
