"""Typed errors with the codes of plan section 7.1. The message is the only text a user sees."""

from typing import Literal

FailureCause = Literal["invalid_answer", "service_busy", "timed_out", "quota_exhausted", "call_cap"]
# What a reader sees when a step fails: plain words, chosen by code from the step's error class.
PLAIN_REASONS: dict[FailureCause, str] = {
    "invalid_answer": "The model returned an answer the checks could not use.",
    "service_busy": "The model service was busy.",
    "timed_out": "This step ran out of time before every agent answered.",
    "quota_exhausted": "The model service has reached its daily limit.",
    "call_cap": "This run reached its limit of model calls.",
}
# What follows the reason: a Retry suggestion only where retrying now can help.
NEXT_STEPS: dict[FailureCause, str] = {
    "invalid_answer": "Please retry.",
    "service_busy": "Please retry.",
    "timed_out": "Please retry.",
    "quota_exhausted": "Please try again later.",
    "call_cap": "The run so far is kept.",
}
RETRYABLE: tuple[FailureCause, ...] = ("invalid_answer", "service_busy", "timed_out")
BUSY_KINDS = ("rate_limit", "timeout", "server")
CAUSE_KINDS: dict[str, FailureCause] = {
    "quota_exhausted": "quota_exhausted",
    "call_cap": "call_cap",
    "deadline": "timed_out",  # the request's own time ran out (not one slow call)
}


def cause_of(error: str | None) -> FailureCause:
    """The plain cause of a step error, from its error class (the text before the colon)."""
    kind = (error or "").split(":", 1)[0]
    if kind in CAUSE_KINDS:
        return CAUSE_KINDS[kind]
    return "service_busy" if kind in BUSY_KINDS else "invalid_answer"


def plain_message(cause: FailureCause) -> str:
    return f"{PLAIN_REASONS[cause]} {NEXT_STEPS[cause]}"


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
            message = plain_message(cause)
        super().__init__(message)


class QuotaExhausted(StepFailed):
    """The service's daily quota is used up: never retried, the reader tries again later."""

    def __init__(self) -> None:
        super().__init__(cause="quota_exhausted")


class CallCapReached(StepFailed):
    """The run made config.MODEL_MAX_CALLS_PER_RUN model calls: it stops, keeping what it has."""

    def __init__(self) -> None:
        super().__init__(cause="call_cap")


class RateLimited(AppError):
    code = "rate_limited"
    message = "The model service is busy. Please retry in a moment."


class LiveRunsPaused(AppError):
    """RUN_MODE=sample: nothing calls a model; the recorded sample run is shown instead."""

    code = "live_runs_paused"
    status = 409
    message = "Live runs are paused. Showing the recorded sample run."


class SampleMissing(AppError):
    code = "sample_missing"
    status = 404
    message = "The recorded sample run is not available."


class SampleUnknown(AppError):
    """A sample id that is not in the index."""

    code = "sample_unknown"
    status = 404
    message = "There is no recorded sample run with that name. Please choose one from the list."


class StateRefused(AppError):
    """The run state sent back was changed, signed with another secret, or out of order."""

    code = "state_refused"
    status = 409
    message = (
        "This run's saved data was changed or comes from another session, so it cannot "
        "continue. Please start a new run."
    )

    def __init__(self, reason: str = "") -> None:
        super().__init__()
        # A short code for the network tab and the log (bad_signature, wrong_version,
        # malformed, state_mismatch, stage_order); the page shows only the message.
        self.reason = reason


class StateSecretMissing(AppError):
    """On Vercel without a usable STATE_SECRET: nothing can be signed, so no stage starts."""

    code = "state_secret_missing"
    status = 503
    message = "Live runs are not available right now. Please try again later."
    reason = "secret_not_set"


class BudgetUsedUp(AppError):
    code = "budget_used_up"
    message = "The live budget is used up. The sample run is still available."


class BadPasscode(AppError):
    code = "bad_passcode"
    status = 403
    message = "That passcode is not right. The recorded sample run is free to watch."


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
    message = "A reviewer could not review the proposal. Retry that reviewer."
