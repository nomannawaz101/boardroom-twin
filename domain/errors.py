"""Typed errors with the codes of plan section 7.1. The message is the only text a user sees."""

from typing import Literal

FailureCause = Literal["invalid_answer", "service_busy"]
# What a reader sees when a step fails: plain words, chosen by code from the step's error class.
PLAIN_REASONS: dict[FailureCause, str] = {
    "invalid_answer": "The model returned an answer the checks could not use.",
    "service_busy": "The model service was busy or timed out.",
}
BUSY_KINDS = ("rate_limit", "timeout", "server")


def cause_of(error: str | None) -> FailureCause:
    """The plain cause of a step error: the service was busy, or its answer was unusable."""
    kind = (error or "").split(":", 1)[0]
    return "service_busy" if kind in BUSY_KINDS else "invalid_answer"


class AppError(Exception):
    code = "step_failed"
    status = 200
    message = "Something went wrong in this step. Please retry."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class StepFailed(AppError):
    code = "step_failed"

    def __init__(self, message: str | None = None, cause: FailureCause | None = None) -> None:
        self.cause = cause
        if message is None and cause is not None:
            message = f"{PLAIN_REASONS[cause]} Please retry."
        super().__init__(message)


class RateLimited(AppError):
    code = "rate_limited"
    message = "The model service is busy. Please retry in a moment."


class BudgetUsedUp(AppError):
    code = "budget_used_up"
    message = "The live budget is used up. The sample run is still available."


class BadPasscode(AppError):
    code = "bad_passcode"
    status = 403
    message = "That passcode is not right. The sample run is free to watch."


class NotABrief(AppError):
    code = "not_a_brief"
    message = "This does not look like a client brief."


class InputBlocked(AppError):
    code = "input_blocked"
    status = 422


class TooLong(AppError):
    code = "too_long"
    status = 422


class UploadRefused(AppError):
    code = "upload_refused"
    status = 422


class GateNotReviewed(AppError):
    code = "gate_not_reviewed"
    message = "A board seat could not review the proposal. Retry that seat."
