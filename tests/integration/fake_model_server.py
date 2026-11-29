"""The real app in its own process with a fake model that answers by endpoint. The two-instance
signing test starts two of these with the same key: one signs, the other checks, as on
serverless hosting. No model is called. Usage: python -m tests.integration.fake_model_server PORT
"""

import os
import sys

os.environ["BOARDROOM_SKIP_ENV_FILE"] = "1"
os.environ.setdefault("LITELLM_MODEL", "fake-main")
os.environ.setdefault("LITELLM_MODEL_FAST", "fake-fast")
os.environ["PUBLIC_TOOLS"] = "off"

import uvicorn  # noqa: E402
from fastapi import Request  # noqa: E402

from app import app  # noqa: E402
from llm.client import Runtime  # noqa: E402
from llm.fake import FakeChatModel, FakeClock, FakeStep, reply_json  # noqa: E402
from services import runtime as wiring  # noqa: E402
from tests.integration import test_stages as stages  # noqa: E402
from tests.integration.test_board import NORTHWIND_ANSWERS  # noqa: E402

# A long brief is read again in parts (4 for the Meridian briefs): one answer each.
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 4


def script_for(path: str) -> list[FakeStep]:
    if path.endswith("/api/discover"):
        # The case file does not quote every brief: the analyst may be asked again, then once
        # for requirements only.
        return [
            reply_json(stages.NORTHWIND_CASE),
            reply_json(stages.NORTHWIND_CASE),
            *PARTS_ANSWERS,
        ]
    if path.endswith("/api/draft"):
        return stages.draft_script()
    if path.endswith("/api/board"):
        return [reply_json(answer) for answer in NORTHWIND_ANSWERS]
    return []


def fake_runtime(request: Request) -> Runtime:
    clock = FakeClock()
    model = FakeChatModel(script_for(request.url.path))
    return Runtime(model=model, sleep=clock.sleep, clock=clock)


app.dependency_overrides[wiring.make_runtime] = fake_runtime

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
