from pydantic import BaseModel

from config import RunMode


class HealthResponse(BaseModel):
    status: str
    mode: RunMode
    features: dict[str, bool]
    version: str
    agents: int
    tools: int
    active_agents: int = 0  # agents a run uses today (switched-off ones are not counted)
    public_tools: list[str] = []  # the public tools a run uses today (none when switched off)
    sample_available: bool = False  # the recorded sample run can be watched
    samples: int = 0  # how many recorded sample runs a visitor can choose from
    state_secret_set: bool = False  # STATE_SECRET is set and long enough (never its value)
    passcode_required: bool = False  # a live run needs the passcode (never the passcode itself)
    models: dict[str, str]  # badges of the configured main and fast models


class VersionResponse(BaseModel):
    commit: str
