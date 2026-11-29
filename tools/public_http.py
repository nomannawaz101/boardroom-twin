"""The HTTP client the public tools share: short timeout, one retry, never raises.

It uses the HTTP library the model client already brings, so no second one is added. Tests
replace the network with a fake transport here; the app never sets it.
"""

from typing import Any

import httpx2

import config

_transport: httpx2.AsyncBaseTransport | None = None


def use_transport(transport: httpx2.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = transport


def http_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        timeout=config.PUBLIC_TOOL_TIMEOUT_S, follow_redirects=True, transport=_transport
    )


async def get_json(
    client: httpx2.AsyncClient, url: str, params: dict[str, str] | None = None
) -> Any:  # noqa: ANN401 - JSON from a public API
    """One answer from a public API, with config.PUBLIC_TOOL_RETRIES more tries; None if no
    try gave a 200 with JSON. Errors are never raised: the caller falls back."""
    for _ in range(1 + config.PUBLIC_TOOL_RETRIES):
        try:
            response = await client.get(url, params=params)
            if response.status_code == 200:
                return response.json()
        except (httpx2.HTTPError, ValueError):
            continue
    return None
