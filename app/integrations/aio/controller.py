"""Provisional read-only advertiser adapter; unused unless explicitly enabled."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import json
import math
import re
import time
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx

from .advertisers import ADVERTISER_ACTION, ADVERTISER_REPOSITORY, ADVERTISER_TABLE, AioAdvertiserClient
from .client import AioApiError, AioClientConfig

RequestClass = Literal["manual", "scheduled", "bulk"]
TENANT_ALIASES = frozenset({"ta", "ai-buying-g", "theraw"})
TERMINAL_STATES = frozenset({"succeeded", "failed"})
PENDING_STATES = frozenset({"queued", "running"})
HEADER_ALLOWLIST = frozenset({
    "content-type", "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining",
    "x-ratelimit-reset", "x-heavy-limit-used", "x-heavy-limit-budget", "x-heavy-limit-window",
    "x-concurrency-limit-used", "x-concurrency-limit-max",
})
NETWORK_ERRORS = frozenset({"upstream_transport_error", "upstream_timeout"})


@dataclass(frozen=True, slots=True)
class AioControllerConfig:
    base_url: str
    service_token: str = field(repr=False)
    max_wait_seconds: float = 600.0

    def __post_init__(self) -> None:
        url = urlsplit(self.base_url)
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or url.path not in {"", "/"} or url.query or url.fragment):
            raise ValueError("AIO controller requires an HTTPS origin")
        if not self.service_token.strip() or any(char in self.service_token for char in "\r\n"):
            raise ValueError("AIO controller service credential is required")
        if not math.isfinite(self.max_wait_seconds) or self.max_wait_seconds <= 0:
            raise ValueError("AIO controller max wait must be positive")


class AioControllerTransport(httpx.AsyncBaseTransport):
    """Translate only the three existing advertiser reads, never proxy raw URLs.

    All paths/aliases/states are provisional until the Explorer contract is final.
    Queue ambiguity raises AioApiError (not TransportError), so existing caller
    retry loops cannot submit an unseen second job with a different UUID.
    """

    def __init__(
        self, config: AioControllerConfig, *, tenant_alias: str,
        request_class: RequestClass, client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        before_request: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        if tenant_alias not in TENANT_ALIASES:
            raise ValueError("Unsupported AIO controller tenant alias")
        if request_class not in {"manual", "scheduled", "bulk"}:
            raise ValueError("Unsupported AIO controller request class")
        self.config = config
        self.tenant_alias = tenant_alias
        self.request_class = request_class
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=config.base_url.rstrip("/"), timeout=25.0,
            headers={"Accept": "application/json", "Authorization": "Bearer "+config.service_token},
            follow_redirects=False,
        )
        self._sleep = sleep
        self._clock = clock
        self._before_request = before_request

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _operation(self, request: httpx.Request) -> tuple[str, dict[str, Any]]:
        path = request.url.path
        if request.method == "GET" and path == "/api/v1/auth/user":
            return "tenants", {}
        if request.method != "POST":
            raise AioApiError("AIO controller operation is not allowed")
        try:
            payload = json.loads(request.content)
        except (ValueError, UnicodeDecodeError):
            raise AioApiError("Invalid AIO controller operation payload") from None
        if path == "/api/v1/tables/data":
            try:
                table = payload["request"][ADVERTISER_TABLE]
                page, limit = table["page"], table["limit"]
            except (KeyError, TypeError):
                raise AioApiError("Invalid AIO advertiser list payload") from None
            if (not isinstance(table, dict) or type(page) is not int or page < 1
                    or type(limit) is not int or not 1 <= limit <= 100):
                raise AioApiError("Invalid AIO advertiser list payload")
            expected = AioAdvertiserClient(AioClientConfig(
                token="controller-managed", tenant_id="controller-managed", page_size=limit,
            )).build_list_payload(page)
            if payload != expected:
                raise AioApiError("Invalid AIO advertiser list payload")
            return "tables", payload
        if path == "/api/v1/actions/data" and isinstance(payload, dict):
            uuids = payload.get("uuids")
            if (set(payload) != {"uuids", "action", "arguments", "repository"}
                    or payload.get("action") != ADVERTISER_ACTION
                    or payload.get("repository") != ADVERTISER_REPOSITORY
                    or payload.get("arguments") != [] or not isinstance(uuids, list)
                    or len(uuids) != 1 or not isinstance(uuids[0], str)):
                raise AioApiError("Invalid AIO advertiser parameters payload")
            try:
                identifier = str(UUID(uuids[0]))
            except ValueError:
                raise AioApiError("Invalid AIO advertiser identifier") from None
            return "advertiser_parameters", {**payload, "uuids": [identifier]}
        raise AioApiError("AIO controller operation is not allowed")

    async def _call(self, method: str, path: str, deadline: float, **kwargs: Any) -> httpx.Response:
        for attempt in range(3):
            remaining = deadline-self._clock()
            if remaining <= 0:
                raise AioApiError("AIO controller wait expired; outcome remains unknown")
            try:
                response = await self._client.request(
                    method, self.config.base_url.rstrip("/")+path,
                    headers={"Authorization": "Bearer "+self.config.service_token},
                    timeout=min(25.0, remaining), follow_redirects=False, **kwargs,
                )
            except httpx.TransportError:
                if attempt == 2:
                    raise AioApiError("AIO controller unavailable; outcome remains unknown") from None
            else:
                if response.status_code not in {429, 500, 502, 503, 504}:
                    if response.status_code not in {200, 202}:
                        raise AioApiError("AIO controller rejected the request")
                    return response
                if attempt == 2:
                    raise AioApiError("AIO controller unavailable; outcome remains unknown")
            await self._sleep(min(float(2**attempt), max(0.0, deadline-self._clock())))
        raise AssertionError("unreachable")

    @staticmethod
    def _envelope(response: httpx.Response, expected_id: str | None = None) -> dict[str, Any]:
        try:
            value = response.json()
        except ValueError:
            raise AioApiError("Invalid AIO controller response") from None
        if (not isinstance(value, dict) or not isinstance(value.get("id"), str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value["id"])
                or (expected_id is not None and value["id"] != expected_id)
                or not isinstance(value.get("state"), str)
                or value["state"] not in PENDING_STATES | TERMINAL_STATES):
            raise AioApiError("Invalid AIO controller job envelope")
        return value

    def _response(self, value: dict[str, Any], request: httpx.Request) -> httpx.Response:
        status = value.get("http_status")
        if value.get("error") == "upstream_outcome_unknown":
            raise AioApiError("AIO controller upstream outcome is unknown; reconciliation required")
        if status is None and isinstance(value.get("error"), str) and value["error"] in NETWORK_ERRORS:
            raise httpx.TransportError("AIO controller upstream network error")
        if type(status) is not int or not 200 <= status <= 599 or "body" not in value:
            raise AioApiError("AIO controller returned a terminal error")
        raw_headers = value.get("headers", {})
        if not isinstance(raw_headers, dict):
            raise AioApiError("Invalid AIO controller response headers")
        headers = {}
        for name, content in raw_headers.items():
            if name.lower() in HEADER_ALLOWLIST:
                if not isinstance(content, str) or any(char in content for char in "\r\n"):
                    raise AioApiError("Invalid AIO controller response headers")
                headers[name] = content
        body = value["body"]
        if not isinstance(body, str):
            raise AioApiError("AIO controller body must be raw UTF-8 text")
        return httpx.Response(status, content=body.encode("utf-8"), headers=headers, request=request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if self._before_request:
            await self._before_request()
        operation, payload = self._operation(request)
        deadline = self._clock()+self.config.max_wait_seconds
        submission = {"operation": operation, "tenant": self.tenant_alias,
                      "request_class": self.request_class, "idempotency_key": str(uuid4()),
                      "payload": payload}
        response = await self._call("POST", "/api/aio-controller/v1/requests", deadline, json=submission)
        value = self._envelope(response)
        job_id = value["id"]
        while value["state"] in PENDING_STATES:
            response = await self._call("GET", "/api/aio-controller/v1/requests/"+job_id,
                                        deadline, params={"wait": min(20, max(0, int(deadline-self._clock()-1)))})
            value = self._envelope(response, job_id)
            if value["state"] in PENDING_STATES:
                await self._sleep(min(1.0, max(0.0, deadline-self._clock())))
        return self._response(value, request)
