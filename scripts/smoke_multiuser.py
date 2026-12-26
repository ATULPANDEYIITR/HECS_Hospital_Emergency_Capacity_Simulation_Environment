#!/usr/bin/env python3
"""Smoke-test the authenticated Docker Compose deployment over loopback."""
from __future__ import annotations

import json
import os
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE_URL = os.environ.get("HECS_SMOKE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
USERNAME = os.environ.get("HECS_SMOKE_ADMIN_USERNAME", "ci-admin")
PASSWORD = os.environ.get("HECS_SMOKE_ADMIN_PASSWORD", "CI-Only-Password-2026!")


def request(opener, path, method="GET", payload=None, csrf=True, cookie_jar=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Origin": BASE_URL} if method in ("POST", "PATCH", "PUT", "DELETE") else {}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if csrf and method in ("POST", "PATCH", "PUT", "DELETE"):
        if cookie_jar is not None:
            token = next((cookie.value for cookie in cookie_jar if cookie.name == "hecs_csrf"), "")
            if token:
                headers["X-CSRF-Token"] = token
    req = Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with opener.open(req, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except HTTPError as exc:
        raw = exc.read()
        return exc.code, json.loads(raw) if raw else {}


def main() -> int:
    guest = build_opener()
    status, _ = request(guest, "/api/cases")
    if status != 401:
        raise SystemExit(f"Expected unauthenticated case API to return 401, received {status}")

    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    status, login = request(opener, "/api/auth/login", "POST", {
        "username": USERNAME,
        "password": PASSWORD,
    }, csrf=False, cookie_jar=jar)
    if status != 200 or not login.get("authenticated"):
        raise SystemExit(f"Bootstrap login failed: HTTP {status}")

    status, created = request(opener, "/api/cases", "POST", {
        "title": "Container authentication smoke case",
        "incident_type": "capacity_disruption",
        "priority": "normal",
        "summary": "Non-patient operational smoke-test record.",
        "location_code": "CI-TEST",
        "incident_at": None,
        "tags": ["smoke"],
    }, cookie_jar=jar)
    if status != 201:
        raise SystemExit(f"Case creation failed: HTTP {status}: {created}")
    case_id = created["case"]["id"]

    status, listed = request(opener, "/api/cases?limit=10", cookie_jar=jar)
    if status != 200 or not any(item["id"] == case_id for item in listed["items"]):
        raise SystemExit("The new case was not persisted and returned by the case register.")

    status, logout = request(opener, "/api/auth/logout", "POST", {}, cookie_jar=jar)
    if status != 200 or not logout.get("ok"):
        raise SystemExit(f"Logout failed: HTTP {status}")
    print("Authenticated container smoke test passed: login, CSRF, case persistence and logout.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
