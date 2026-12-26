"""Authenticated multi-user HTTP application for HECS."""
from __future__ import annotations

from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from typing import Any
from urllib.parse import urlsplit
import uuid

from db import Database
from security import can_read_case, can_update_case, has_permission
from server import (
    APP_ROOT,
    STATIC_FILES,
    STATIC_ROOT,
    RequestError,
    SimulatorService,
    _json_object_without_duplicate_keys,
    validate_config,
    validate_replications,
)

MAX_REQUEST_BYTES = 32 * 1024
SESSION_COOKIE = "hecs_session"
CSRF_COOKIE = "hecs_csrf"
SESSION_MAX_AGE = 8 * 60 * 60
CASE_STATUSES = {"open", "in_progress", "under_review", "closed"}
CASE_PRIORITIES = {"low", "normal", "high", "critical"}
CASE_TYPES = {
    "capacity_disruption", "staffing_shortage", "demand_surge", "bed_blockage",
    "equipment_outage", "service_disruption", "other",
}
CASE_ID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")


class APIError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _parse_iso_datetime(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) > 64:
        raise RequestError("incident_at must be an ISO 8601 date-time.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RequestError("incident_at must be an ISO 8601 date-time.") from exc
    if parsed.tzinfo is None:
        raise RequestError("incident_at must include a timezone.")
    return parsed.astimezone(timezone.utc)


def _validate_case_fields(payload: Any, creating: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise RequestError("Case data must be a JSON object.")
    if creating and ({"status", "review_note"} & set(payload)):
        raise RequestError("New cases always start open and cannot include review notes.")
    allowed = {
        "title", "incident_type", "priority", "summary", "location_code",
        "incident_at", "tags", "assigned_to", "status", "review_note",
    }
    unknown = set(payload) - allowed
    if unknown:
        raise RequestError("Unsupported case field(s): " + ", ".join(sorted(unknown)))
    result: dict[str, Any] = {}
    if creating or "title" in payload:
        title = payload.get("title")
        if not isinstance(title, str) or not 5 <= len(title.strip()) <= 160:
            raise RequestError("title must contain 5–160 characters.")
        result["title"] = title.strip()
    if creating or "incident_type" in payload:
        incident_type = payload.get("incident_type", "other")
        if not isinstance(incident_type, str) or incident_type not in CASE_TYPES:
            raise RequestError("incident_type is not supported.")
        result["incident_type"] = incident_type
    if creating or "priority" in payload:
        priority = payload.get("priority", "normal")
        if not isinstance(priority, str) or priority not in CASE_PRIORITIES:
            raise RequestError("priority must be low, normal, high or critical.")
        result["priority"] = priority
    if creating or "summary" in payload:
        summary = payload.get("summary", "")
        if not isinstance(summary, str) or len(summary) > 5000:
            raise RequestError("summary must be text with at most 5000 characters.")
        result["summary"] = summary.strip()
    if "location_code" in payload or creating:
        location = payload.get("location_code")
        if location is not None:
            if not isinstance(location, str) or len(location.strip()) > 100:
                raise RequestError("location_code must be at most 100 characters.")
            location = location.strip() or None
        result["location_code"] = location
    if "incident_at" in payload or creating:
        result["incident_at"] = _parse_iso_datetime(payload.get("incident_at"))
    if "tags" in payload or creating:
        tags = payload.get("tags", [])
        if not isinstance(tags, list) or len(tags) > 10:
            raise RequestError("tags must be a list containing at most 10 items.")
        cleaned = []
        for tag in tags:
            if not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 30:
                raise RequestError("Each tag must contain 1–30 characters.")
            cleaned.append(tag.strip().lower())
        result["tags"] = cleaned
    if "assigned_to" in payload:
        value = payload["assigned_to"]
        if value is not None:
            if not isinstance(value, str) or not CASE_ID_RE.fullmatch(value):
                raise RequestError("assigned_to must be a valid user ID or null.")
            result["assigned_to"] = str(uuid.UUID(value))
        else:
            result["assigned_to"] = None
    if "status" in payload:
        if not isinstance(payload["status"], str) or payload["status"] not in CASE_STATUSES:
            raise RequestError("status is not supported.")
        result["status"] = payload["status"]
    if "review_note" in payload:
        note = payload["review_note"]
        if not isinstance(note, str) or len(note) > 3000:
            raise RequestError("review_note must be text with at most 3000 characters.")
        result["review_note"] = note.strip()
    return result


def _public_case(case: dict) -> dict:
    # Keep API payloads limited to operational investigation metadata.
    return {
        key: value for key, value in case.items()
        if key not in {"password_hash", "csrf_token", "token_hash"}
    }


def make_handler(service: SimulatorService, database: Database, cookie_secure: bool, allowed_hosts: set[str]):
    class HECSMultiUserHandler(BaseHTTPRequestHandler):
        server_version = "HECSMultiUser/1.6.0"
        sys_version = ""

        def _security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            )

        @staticmethod
        def _json_default(value: Any):
            if isinstance(value, (datetime,)):
                return value.isoformat()
            if isinstance(value, uuid.UUID):
                return str(value)
            raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")

        def _send_bytes(self, status: int, body: bytes, content_type: str, extra_headers: list[tuple[str, str]] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._security_headers()
            for name, value in extra_headers or []:
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(
            self,
            status: int,
            payload: dict,
            extra_headers: list[tuple[str, str]] | None = None,
        ) -> None:
            body = json.dumps(
                payload, ensure_ascii=False, separators=(",", ":"), default=self._json_default
            ).encode("utf-8")
            self._send_bytes(status, body, "application/json; charset=utf-8", extra_headers)

        def _send_error_json(self, status: int, message: str) -> None:
            self._send_json(status, {"error": message})

        def _check_host(self) -> bool:
            value = self.headers.get("Host", "")
            if not value or len(value) > 255 or any(ch in value for ch in "\r\n"):
                self._send_error_json(400, "Invalid Host header.")
                return False
            parsed = urlsplit("//" + value)
            if parsed.hostname not in allowed_hosts:
                self._send_error_json(403, "Host is not in HECS_ALLOWED_HOSTS.")
                return False
            return True

        def _check_origin(self) -> bool:
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if not origin:
                self._send_error_json(403, "Origin is required for state-changing requests.")
                return False
            parsed = urlsplit(origin)
            if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != host.lower():
                self._send_error_json(403, "Cross-origin requests are not accepted.")
                return False
            return True

        def _read_json(self) -> dict:
            if self.headers.get("Transfer-Encoding"):
                raise RequestError("Transfer-Encoding requests are not supported.")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise RequestError("Content-Type must be application/json.")
            length_text = self.headers.get("Content-Length")
            if length_text is None:
                raise RequestError("Content-Length is required.")
            try:
                length = int(length_text)
            except ValueError as exc:
                raise RequestError("Content-Length must be an integer.") from exc
            if length < 1 or length > MAX_REQUEST_BYTES:
                raise RequestError(f"Request body must be between 1 and {MAX_REQUEST_BYTES} bytes.")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise RequestError("Request body was incomplete.")
            try:
                data = json.loads(
                    raw.decode("utf-8"),
                    object_pairs_hook=_json_object_without_duplicate_keys,
                )
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RequestError("Request body must contain valid UTF-8 JSON.") from exc
            if not isinstance(data, dict):
                raise RequestError("Request body must be a JSON object.")
            return data

        def _cookie(self, name: str) -> str | None:
            jar = SimpleCookie()
            try:
                jar.load(self.headers.get("Cookie", ""))
            except Exception:
                return None
            morsel = jar.get(name)
            return morsel.value if morsel else None

        def _session(self) -> dict | None:
            return database.session_for_token(self._cookie(SESSION_COOKIE) or "")

        def _authenticated(self, allow_password_change: bool = False) -> tuple[dict | None, dict | None]:
            session = self._session()
            if session is None:
                self._send_error_json(401, "Authentication is required.")
                return None, None
            user = session["user"]
            if user["must_change_password"] and not allow_password_change:
                self._send_error_json(403, "Change the temporary password before using the workspace.")
                return None, None
            return user, session

        def _csrf_ok(self, session: dict) -> bool:
            cookie_token = self._cookie(CSRF_COOKIE) or ""
            header_token = self.headers.get("X-CSRF-Token", "")
            stored_token = session.get("csrf_token", "")
            ok = (
                bool(cookie_token)
                and bool(header_token)
                and hmac.compare_digest(cookie_token, stored_token)
                and hmac.compare_digest(header_token, stored_token)
            )
            if not ok:
                self._send_error_json(403, "CSRF token is missing or invalid.")
            return ok

        def _state_change_session(self, allow_password_change: bool = False) -> dict | None:
            user, session = self._authenticated(allow_password_change=allow_password_change)
            if user is None or session is None:
                return None
            if not self._csrf_ok(session):
                return None
            return user

        def _require_permission(self, user: dict, permission: str) -> None:
            if not has_permission(user, permission):
                raise APIError(403, "Your role does not permit this action.")

        def _set_session_cookies(self, token: str, csrf_token: str) -> list[tuple[str, str]]:
            secure = "; Secure" if cookie_secure else ""
            return [
                (
                    "Set-Cookie",
                    f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_MAX_AGE}{secure}",
                ),
                (
                    "Set-Cookie",
                    f"{CSRF_COOKIE}={csrf_token}; Path=/; SameSite=Strict; Max-Age={SESSION_MAX_AGE}{secure}",
                ),
            ]

        def _clear_session_cookies(self) -> list[tuple[str, str]]:
            secure = "; Secure" if cookie_secure else ""
            return [
                ("Set-Cookie", f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0{secure}"),
                ("Set-Cookie", f"{CSRF_COOKIE}=; Path=/; SameSite=Strict; Max-Age=0{secure}"),
            ]

        def _case_id_from_path(self, path: str) -> str | None:
            parts = path.strip("/").split("/")
            if len(parts) < 3 or parts[:2] != ["api", "cases"] or not CASE_ID_RE.fullmatch(parts[2]):
                return None
            return str(uuid.UUID(parts[2]))

        def _case_visible(self, user: dict, case: dict) -> bool:
            if can_read_case(user, case):
                return True
            self._send_error_json(404, "Case not found.")
            return False

        def do_GET(self) -> None:
            if not self._check_host():
                return
            path = urlsplit(self.path).path
            try:
                if path == "/api/health":
                    try:
                        database.health()
                    except Exception:
                        self._send_json(503, {"status": "unavailable", "database": "unavailable"})
                        return
                    self._send_json(200, {
                        "status": "ok",
                        "application": "HECS Hospital Emergency Capacity Simulation Environment",
                        "version": "1.6.0",
                        "mode": "multi-user",
                        "database": "connected",
                        "simulator": "available",
                    })
                    return
                if path == "/api/auth/session":
                    session = self._session()
                    if session is None:
                        self._send_json(200, {"authenticated": False})
                    else:
                        self._send_json(200, {
                            "authenticated": True,
                            "user": session["user"],
                            "csrf_token": session["csrf_token"],
                        })
                    return
                if path in STATIC_FILES:
                    filename, content_type = STATIC_FILES[path]
                    body = (STATIC_ROOT / filename).read_bytes()
                    if path == "/":
                        page = body.decode("utf-8")
                        page = page.replace(
                            '<link rel="stylesheet" href="/static/styles.css">',
                            '<link rel="stylesheet" href="/static/styles.css">\n  <link rel="stylesheet" href="/static/secure.css">',
                        )
                        page = page.replace(
                            '<script src="/static/app.js" defer></script>',
                            '<script src="/static/app.js" defer></script>\n  <script src="/static/secure.js" defer></script>',
                        )
                        body = page.encode("utf-8")
                    self._send_bytes(200, body, content_type)
                    return
                if path == "/static/secure.js":
                    self._send_bytes(200, (STATIC_ROOT / "secure.js").read_bytes(), "text/javascript; charset=utf-8")
                    return
                if path == "/static/secure.css":
                    self._send_bytes(200, (STATIC_ROOT / "secure.css").read_bytes(), "text/css; charset=utf-8")
                    return

                user, _ = self._authenticated()
                if user is None:
                    return
                if path == "/api/cases":
                    status = self.headers.get("X-HECS-Case-Status")
                    priority = self.headers.get("X-HECS-Case-Priority")
                    query = urlsplit(self.path).query
                    params = __import__("urllib.parse", fromlist=["parse_qs"]).parse_qs(query)
                    status = (params.get("status") or [status])[0]
                    priority = (params.get("priority") or [priority])[0]
                    if status and status not in CASE_STATUSES:
                        raise APIError(400, "Invalid case status filter.")
                    if priority and priority not in CASE_PRIORITIES:
                        raise APIError(400, "Invalid case priority filter.")
                    try:
                        limit = int((params.get("limit") or ["50"])[0])
                        offset = int((params.get("offset") or ["0"])[0])
                    except ValueError as exc:
                        raise APIError(400, "limit and offset must be integers.") from exc
                    if not 1 <= limit <= 100 or not 0 <= offset <= 100000:
                        raise APIError(400, "limit must be 1–100 and offset must be 0–100000.")
                    self._send_json(200, database.list_cases(user, status, priority, limit, offset))
                    return
                if path == "/api/admin/users":
                    self._require_permission(user, "users.manage")
                    self._send_json(200, {"items": database.list_users()})
                    return
                case_id = self._case_id_from_path(path)
                if case_id and path == f"/api/cases/{case_id}":
                    case = database.get_case(case_id)
                    if case is None or not self._case_visible(user, case):
                        return
                    self._send_json(200, {"case": _public_case(case)})
                    return
                self._send_error_json(404, "Resource not found.")
            except APIError as exc:
                self._send_error_json(exc.status, str(exc))
            except (RequestError, ValueError) as exc:
                self._send_error_json(400, str(exc))
            except Exception:
                self._send_error_json(500, "The authenticated dashboard encountered an unexpected error.")

        def do_POST(self) -> None:
            if not self._check_host() or not self._check_origin():
                return
            path = urlsplit(self.path).path
            try:
                payload = self._read_json()
                if path == "/api/auth/login":
                    authenticated = database.authenticate(payload.get("username"), payload.get("password"))
                    if authenticated is None:
                        self._send_error_json(401, "Invalid username or password.")
                        return
                    user, token, csrf_token = authenticated
                    self._send_json(
                        200,
                        {"authenticated": True, "user": user, "csrf_token": csrf_token},
                        self._set_session_cookies(token, csrf_token),
                    )
                    return

                if path == "/api/auth/logout":
                    user, session = self._authenticated(allow_password_change=True)
                    if user is None or session is None or not self._csrf_ok(session):
                        return
                    database.revoke_session(self._cookie(SESSION_COOKIE))
                    self._send_json(200, {"ok": True}, self._clear_session_cookies())
                    return

                if path == "/api/auth/change-password":
                    user = self._state_change_session(allow_password_change=True)
                    if user is None:
                        return
                    current = payload.get("current_password")
                    new = payload.get("new_password")
                    if not isinstance(current, str) or not isinstance(new, str):
                        raise APIError(400, "current_password and new_password are required.")
                    database.change_password(user["id"], current, new)
                    self._send_json(200, {"ok": True, "message": "Password changed. Sign in again."}, self._clear_session_cookies())
                    return

                user = self._state_change_session()
                if user is None:
                    return
                if path == "/api/run":
                    self._require_permission(user, "simulations.run")
                    result = service.run(payload.get("config"), payload.get("replications", 1))
                    self._send_json(200, result)
                    return
                if path == "/api/compare":
                    self._require_permission(user, "simulations.run")
                    result = service.compare(
                        payload.get("config"),
                        payload.get("replications", 1),
                        payload.get("parameter"),
                        payload.get("change_percent"),
                    )
                    self._send_json(200, result)
                    return
                if path == "/api/cases":
                    self._require_permission(user, "cases.create")
                    values = _validate_case_fields(payload, creating=True)
                    if "assigned_to" in values:
                        self._require_permission(user, "cases.assign")
                        self._validate_assignee(values["assigned_to"])
                    case = database.create_case(user["id"], values)
                    self._send_json(201, {"case": case})
                    return
                if path == "/api/admin/users":
                    self._require_permission(user, "users.manage")
                    allowed = {"username", "display_name", "email", "password", "role"}
                    if set(payload) - allowed:
                        raise APIError(400, "Unsupported user field.")
                    created = database.create_user(
                        username=payload.get("username"),
                        display_name=payload.get("display_name"),
                        password=payload.get("password"),
                        role=payload.get("role"),
                        email=payload.get("email"),
                        must_change_password=True,
                    )
                    self._send_json(201, {"user": created})
                    return
                case_id = self._case_id_from_path(path)
                if case_id and path == f"/api/cases/{case_id}/simulations":
                    self._require_permission(user, "simulations.run")
                    case = database.get_case(case_id)
                    if case is None or not self._case_visible(user, case):
                        return
                    if not can_update_case(user, case):
                        raise APIError(403, "You may not add a simulation to this case.")
                    config = validate_config(payload.get("config"))
                    replications = validate_replications(payload.get("replications", 1))
                    result = service.run(config, replications)
                    stored = database.save_simulation(user["id"], case_id, {
                        "config": config, "replications": replications,
                    }, result)
                    self._send_json(201, {"simulation": stored, "result": result})
                    return
                self._send_error_json(404, "API route not found.")
            except APIError as exc:
                self._send_error_json(exc.status, str(exc))
            except RequestError as exc:
                self._send_error_json(400, str(exc))
            except (ValueError, LookupError) as exc:
                self._send_error_json(400, str(exc))
            except TimeoutError as exc:
                self._send_error_json(504, str(exc))
            except RuntimeError as exc:
                self._send_error_json(502, str(exc))
            except Exception:
                self._send_error_json(500, "The authenticated dashboard encountered an unexpected error.")

        def _validate_assignee(self, user_id: str | None) -> None:
            if user_id is None:
                return
            person = next((u for u in database.list_users() if u["id"] == user_id), None)
            if person is None or not person["is_active"] or person["role"] not in ("admin", "investigator"):
                raise APIError(400, "Cases may only be assigned to active administrators or investigators.")

        def do_PATCH(self) -> None:
            if not self._check_host() or not self._check_origin():
                return
            path = urlsplit(self.path).path
            try:
                payload = self._read_json()
                user = self._state_change_session()
                if user is None:
                    return
                if path.startswith("/api/admin/users/"):
                    self._require_permission(user, "users.manage")
                    user_id = path.rsplit("/", 1)[-1]
                    if not CASE_ID_RE.fullmatch(user_id):
                        raise APIError(400, "Invalid user ID.")
                    allowed = {"role", "is_active", "reset_password"}
                    if set(payload) - allowed:
                        raise APIError(400, "Unsupported user update field.")
                    updated = database.update_user(
                        user_id,
                        role=payload.get("role"),
                        is_active=payload.get("is_active"),
                        reset_password=payload.get("reset_password"),
                    )
                    self._send_json(200, {"user": updated})
                    return

                case_id = self._case_id_from_path(path)
                if not case_id or path != f"/api/cases/{case_id}":
                    self._send_error_json(404, "API route not found.")
                    return
                case = database.get_case(case_id)
                if case is None or not self._case_visible(user, case):
                    return
                changes = _validate_case_fields(payload, creating=False)
                if user["role"] == "admin":
                    pass
                elif user["role"] == "investigator":
                    if not can_update_case(user, case):
                        raise APIError(403, "Investigators may update only cases they created or are assigned.")
                    permitted = {"title", "incident_type", "priority", "summary", "location_code", "incident_at", "tags", "status"}
                    if set(changes) - permitted:
                        raise APIError(403, "Investigators cannot reassign cases or edit review notes.")
                    if "status" in changes and changes["status"] not in ("open", "in_progress"):
                        raise APIError(403, "Investigators may set status to open or in_progress only.")
                elif user["role"] == "reviewer":
                    if not has_permission(user, "cases.review"):
                        raise APIError(403, "Your role does not permit review.")
                    permitted = {"status", "review_note"}
                    if not changes or set(changes) - permitted:
                        raise APIError(403, "Reviewers may update review status and review note only.")
                    if "status" in changes and changes["status"] not in ("under_review", "closed"):
                        raise APIError(403, "Reviewers may set status to under_review or closed only.")
                else:
                    raise APIError(403, "Your role is read-only.")
                if "assigned_to" in changes:
                    self._require_permission(user, "cases.assign")
                    self._validate_assignee(changes["assigned_to"])
                updated = database.update_case(user["id"], case_id, changes,
                    event_type="reviewed" if user["role"] == "reviewer" else "updated")
                self._send_json(200, {"case": updated})
            except APIError as exc:
                self._send_error_json(exc.status, str(exc))
            except RequestError as exc:
                self._send_error_json(400, str(exc))
            except (ValueError, LookupError) as exc:
                self._send_error_json(400, str(exc))
            except Exception:
                self._send_error_json(500, "The authenticated dashboard encountered an unexpected error.")

        def log_message(self, format_string: str, *args: Any) -> None:
            # Do not log credentials, cookies, request bodies or case summaries.
            super().log_message(format_string, *args)

    return HECSMultiUserHandler


def run_multiuser(service: SimulatorService, host: str, port: int) -> int:
    database = Database.from_env()
    database.migrate()
    database.ensure_bootstrap_admin(
        os.environ.get("HECS_BOOTSTRAP_ADMIN_USERNAME"),
        os.environ.get("HECS_BOOTSTRAP_ADMIN_DISPLAY_NAME"),
        os.environ.get("HECS_BOOTSTRAP_ADMIN_PASSWORD"),
    )
    secure_value = os.environ.get("HECS_COOKIE_SECURE", "false").strip().lower()
    if secure_value not in ("true", "false", "1", "0"):
        raise RuntimeError("HECS_COOKIE_SECURE must be true or false.")
    cookie_secure = secure_value in ("true", "1")
    configured_hosts = {
        item.strip().lower()
        for item in os.environ.get("HECS_ALLOWED_HOSTS", "localhost,127.0.0.1,::1").split(",")
        if item.strip()
    }
    if not configured_hosts:
        raise RuntimeError("HECS_ALLOWED_HOSTS must contain at least one hostname.")
    # Keep the container-local health probe and loopback administration path
    # valid even when a public reverse-proxy hostname is added.
    allowed_hosts = configured_hosts | {"localhost", "127.0.0.1", "::1"}

    httpd = ThreadingHTTPServer(
        (host, port),
        make_handler(service, database, cookie_secure, allowed_hosts),
    )
    httpd.daemon_threads = True
    print(f"HECS 1.6.0 multi-user service listening on {host}:{port}")
    print("Use a TLS reverse proxy, set HECS_COOKIE_SECURE=true and configure HECS_ALLOWED_HOSTS before shared deployment.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping HECS multi-user service.")
    finally:
        httpd.server_close()
    return 0
