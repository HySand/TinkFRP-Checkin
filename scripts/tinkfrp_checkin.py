#!/usr/bin/env python3
"""TinkFRP daily check-in helper.

Environment variables:
  TINKFRP_USERNAME    Username. Preferred login method.
  TINKFRP_PASSWORD    Password. Preferred login method.
  TINKFRP_TOKEN       Existing JWT token. Optional fallback.
  TINKFRP_BASE_URL    Site origin. Defaults to https://frp.tinksp.com.
  TINKFRP_API_BASE    API base path or absolute URL. Defaults to /api/v1.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


DEFAULT_BASE_URL = "https://frp.tinksp.com"
DEFAULT_API_BASE = "/api/v1"
TIMEOUT_SECONDS = 15


class CheckinError(RuntimeError):
    """Expected operational error with a concise user-facing message."""


@dataclass
class ApiClient:
    base_url: str
    api_base: str
    token: str | None = None

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/") + "/"
        if self.api_base.startswith(("http://", "https://")):
            self.api_base = self.api_base.rstrip("/") + "/"
        else:
            self.api_base = self.api_base.strip("/") + "/"

    def api_url(self, path: str) -> str:
        path = path.lstrip("/")
        if self.api_base.startswith(("http://", "https://")):
            return urljoin(self.api_base, path)
        return urljoin(self.base_url, self.api_base + path)

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = None
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Origin": self.base_url.rstrip("/"),
            "Referer": self.base_url,
            "User-Agent": "TinkFRP-Checkin/1.0 (+https://github.com/actions)",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = Request(self.api_url(path), data=body, headers=headers, method=method.upper())

        try:
            with urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return parse_json(raw)
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            data = parse_json(raw, fallback={})
            message = data.get("message") or data.get("error") or raw.strip() or exc.reason
            raise CheckinError(f"HTTP {exc.code}: {message}") from exc
        except URLError as exc:
            raise CheckinError(f"network error: {exc.reason}") from exc
        except TimeoutError as exc:
            raise CheckinError("request timed out") from exc


def parse_json(raw: str, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    if not raw.strip():
        return {} if fallback is None else fallback
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        if fallback is not None:
            return fallback
        raise CheckinError(f"non-JSON response: {raw[:200]}") from exc
    if not isinstance(data, dict):
        raise CheckinError(f"unexpected JSON response: {data!r}")
    return data


def response_data(resp: dict[str, Any]) -> dict[str, Any]:
    data = resp.get("data", {})
    return data if isinstance(data, dict) else {}


def require_token(client: ApiClient) -> str:
    username = os.getenv("TINKFRP_USERNAME", "").strip()
    password = os.getenv("TINKFRP_PASSWORD", "")
    if not username or not password:
        token = os.getenv("TINKFRP_TOKEN", "").strip()
        if token:
            return token
        raise CheckinError(
            "missing credentials: set both TINKFRP_USERNAME and TINKFRP_PASSWORD"
        )

    print("Logging in with username/password...")
    resp = client.request("POST", "/auth/login", {"username": username, "password": password})
    data = response_data(resp)
    token = str(data.get("token") or resp.get("token") or "").strip()
    if not token:
        message = resp.get("message") or "login response did not include token"
        raise CheckinError(str(message))
    return token


def describe_overview(data: dict[str, Any]) -> str:
    username = data.get("username") or "unknown"
    plan = data.get("plan_name") or "unknown"
    bonus = data.get("checkin_bonus_gb")
    traffic_limit = data.get("traffic_limit_gb")
    parts = [f"user={username}", f"plan={plan}"]
    if traffic_limit is not None:
        parts.append(f"traffic_limit={traffic_limit}GB")
    if bonus is not None:
        parts.append(f"checkin_bonus={bonus}GB")
    return ", ".join(parts)


def main() -> int:
    client = ApiClient(
        base_url=os.getenv("TINKFRP_BASE_URL", DEFAULT_BASE_URL),
        api_base=os.getenv("TINKFRP_API_BASE", DEFAULT_API_BASE),
    )

    client.token = require_token(client)

    print("Fetching account overview...")
    overview = response_data(client.request("GET", "/stats/overview"))
    if overview:
        print(f"Overview: {describe_overview(overview)}")
        if overview.get("can_checkin") is False:
            print("Already checked in today. Nothing to do.")
            return 0

    print("Checking in...")
    resp = client.request("POST", "/user/checkin")
    if resp.get("success") is False:
        raise CheckinError(str(resp.get("message") or "check-in failed"))

    data = response_data(resp)
    bonus = data.get("bonus_gb")
    total_bonus = data.get("total_bonus_gb")

    if bonus is not None:
        print(f"Check-in succeeded. Bonus: {bonus} GB")
    else:
        print("Check-in succeeded.")
    if total_bonus is not None:
        print(f"Total check-in bonus: {total_bonus} GB")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckinError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
