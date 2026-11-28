"""Pure health summary. Lives in domain/ so the first deploy proves nested imports on Vercel."""

HEALTHY = "ok"


def health_summary(
    mode: str,
    features: dict[str, bool],
    version: str,
    agents: int,
    tools: int,
    active_agents: int = 0,
) -> dict[str, object]:
    """Counts come from the registries, so the page can never overstate them."""
    return {
        "status": HEALTHY,
        "mode": mode,
        "features": dict(features),
        "version": version,
        "agents": agents,
        "tools": tools,
        "active_agents": active_agents,
    }
