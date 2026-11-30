import config
from agents.registry import active_agent_count, registered_count
from domain.status import health_summary
from llm.client import model_badge
from schemas.health import HealthResponse
from services.sample import sample_available, sample_count
from tools.registry import TOOLS


def configured_badges() -> dict[str, str]:
    """Badges of the configured models, so the start panel names what will really answer."""
    return {
        "main": model_badge(config.model_for_tier("sonnet")),
        "fast": model_badge(config.model_for_tier(config.FAST_TIER)),
    }


def health() -> HealthResponse:
    """Never calls a model, so an uptime monitor can ping it for free."""
    summary = health_summary(
        config.run_mode(),
        config.FEATURES,
        config.APP_VERSION,
        registered_count(),
        len(TOOLS),
        active_agent_count(),
    )
    public = list(config.PUBLIC_TOOL_NAMES) if config.public_tools_on() else []
    return HealthResponse.model_validate(
        summary
        | {
            "models": configured_badges(),
            "public_tools": public,
            "sample_available": sample_available(),
            "samples": sample_count(),
            "passcode_required": bool(config.passcode()),
            "state_secret_set": config.state_secret_ok(),
        }
    )
