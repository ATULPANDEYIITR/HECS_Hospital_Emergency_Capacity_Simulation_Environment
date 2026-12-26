from __future__ import annotations

import json
import os
from http.cookiejar import CookieJar
from pathlib import Path
import sys
import threading
import unittest
import uuid

from psycopg.errors import RaiseException
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from http.server import ThreadingHTTPServer

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

import server  # noqa: E402
from db import Database  # noqa: E402
from multiuser import _validate_case_fields, make_handler  # noqa: E402
from security import can_read_case, can_update_case, hash_password, has_permission, verify_password  # noqa: E402


@unittest.skipUnless(
    os.environ.get("HECS_DB_HOST") and os.environ.get("HECS_BINARY"),
    "PostgreSQL and HECS_BINARY are supplied by the CI integration job.",
)
class MultiUserIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.database = Database.from_env()
        cls.database.migrate()
        suffix = uuid.uuid4().hex[:10]
        cls.password = "Test-Password-Only-2026!"
        cls.admin = cls.database.create_user("adm" + suffix, "Test Administrator", cls.password, "admin", must_change_password=False)
        cls.investigator = cls.database.create_user("inv" + suffix, "Test Investigator", cls.password, "investigator", must_change_password=False)
        cls.other_investigator = cls.database.create_user("oth" + suffix, "Other Investigator", cls.password, "investigator", must_change_password=False)
        cls.reviewer = cls.database.create_user("rev" + suffix, "Test Reviewer", cls.password, "reviewer", must_change_password=False)
        cls.viewer = cls.database.create_user("vie" + suffix, "Test Viewer", cls.password, "viewer", must_change_password=False)
        cls.service = server.SimulatorService(Path(os.environ["HECS_BINARY"]), timeout_seconds=30)
        cls.httpd = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(cls.service, cls.database, False, {"127.0.0.1", "localhost"}),
        )
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def client(self, account: dict):
        jar = CookieJar()
        opener = build_opener(HTTPCookieProcessor(jar))
        body = json.dumps({"username": account["username"], "password": self.password}).encode()
        request = Request(
            self.base_url + "/api/auth/login",
            data=body,
            headers={
                "Host": f"127.0.0.1:{self.httpd.server_address[1]}",
                "Origin": self.base_url,
                "Content-Type": "application/json",
            },
        )
        with opener.open(request, timeout=10) as response:
            payload = json.loads(response.read())
            self.assertEqual(response.status, 200)
            self.assertTrue(payload["authenticated"])
        return opener, jar

    def call(self, opener, jar, path: str, method: str = "GET", payload: dict | None = None, add_csrf: bool = True):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Host": f"127.0.0.1:{self.httpd.server_address[1]}"}
        if method in ("POST", "PATCH", "PUT", "DELETE"):
            headers["Origin"] = self.base_url
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if add_csrf and method in ("POST", "PATCH", "PUT", "DELETE"):
            csrf = next((item.value for item in jar if item.name == "hecs_csrf"), "")
            if csrf:
                headers["X-CSRF-Token"] = csrf
        request = Request(self.base_url + path, data=body, headers=headers, method=method)
        try:
            with opener.open(request, timeout=40) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}
        except HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw) if raw else {}

    def create_case(self, opener, jar, title="Emergency capacity investigation"):
        status, payload = self.call(opener, jar, "/api/cases", "POST", {
            "title": title,
            "incident_type": "capacity_disruption",
            "priority": "high",
            "summary": "Operational capacity observations only.",
            "location_code": "ED-ZONE-A",
            "incident_at": None,
            "tags": ["capacity", "operations"],
        })
        self.assertEqual(status, 201, payload)
        return payload["case"]["id"]

    def test_database_connection_uses_non_superuser_role(self) -> None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
            ).fetchone()
        self.assertFalse(row["rolsuper"], "HECS application database role must not be a PostgreSQL superuser.")

    def test_unauthenticated_case_api_is_rejected(self) -> None:
        opener = build_opener()
        status, payload = self.call(opener, CookieJar(), "/api/cases")
        self.assertEqual(status, 401)
        self.assertIn("Authentication", payload["error"])

    def test_investigator_can_create_and_update_owned_case(self) -> None:
        opener, jar = self.client(self.investigator)
        case_id = self.create_case(opener, jar)
        status, detail = self.call(opener, jar, "/api/cases/" + case_id)
        self.assertEqual(status, 200)
        self.assertEqual(detail["case"]["case_number"].split("-")[0], "HECS")
        status, updated = self.call(opener, jar, "/api/cases/" + case_id, "PATCH", {
            "summary": "Updated operational summary.",
            "status": "in_progress",
        })
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["case"]["status"], "in_progress")

    def test_investigator_cannot_read_another_unassigned_case(self) -> None:
        owner, owner_jar = self.client(self.investigator)
        case_id = self.create_case(owner, owner_jar, "Investigator scoped case")
        other, other_jar = self.client(self.other_investigator)
        status, _ = self.call(other, other_jar, "/api/cases/" + case_id)
        self.assertEqual(status, 404)

    def test_viewer_is_read_only(self) -> None:
        investigator, investigator_jar = self.client(self.investigator)
        case_id = self.create_case(investigator, investigator_jar, "Read-only permission case")
        viewer, viewer_jar = self.client(self.viewer)
        status, _ = self.call(viewer, viewer_jar, "/api/cases/" + case_id)
        self.assertEqual(status, 200)
        status, payload = self.call(viewer, viewer_jar, "/api/cases", "POST", {
            "title": "Viewer cannot create",
            "incident_type": "other",
            "priority": "normal",
        })
        self.assertEqual(status, 403)
        status, _ = self.call(viewer, viewer_jar, "/api/cases/" + case_id, "PATCH", {"summary": "forbidden"})
        self.assertEqual(status, 403)

    def test_reviewer_can_review_but_cannot_run_simulations(self) -> None:
        investigator, investigator_jar = self.client(self.investigator)
        case_id = self.create_case(investigator, investigator_jar, "Reviewer workflow case")
        reviewer, reviewer_jar = self.client(self.reviewer)
        status, result = self.call(reviewer, reviewer_jar, "/api/cases/" + case_id, "PATCH", {
            "status": "under_review",
            "review_note": "Operational evidence reviewed.",
        })
        self.assertEqual(status, 200, result)
        self.assertEqual(result["case"]["status"], "under_review")
        status, _ = self.call(reviewer, reviewer_jar, "/api/run", "POST", {"config": {}, "replications": 1})
        self.assertEqual(status, 403)

    def test_csrf_token_is_required_for_mutations(self) -> None:
        admin, jar = self.client(self.admin)
        status, payload = self.call(admin, jar, "/api/cases", "POST", {
            "title": "CSRF protected case",
            "incident_type": "other",
            "priority": "normal",
            "summary": "",
            "tags": [],
        }, add_csrf=False)
        self.assertEqual(status, 403)
        self.assertIn("CSRF", payload["error"])

    def test_case_simulation_is_persisted_and_audited(self) -> None:
        investigator, jar = self.client(self.investigator)
        case_id = self.create_case(investigator, jar, "Linked simulation case")
        config = dict(server.DEFAULT_CONFIG)
        config.update({"horizon_hours": 2, "arrivals_per_hour": 0.0, "seed": 123})
        status, result = self.call(investigator, jar, "/api/cases/" + case_id + "/simulations", "POST", {
            "config": config,
            "replications": 1,
        })
        self.assertEqual(status, 201, result)
        self.assertIn("simulation", result)
        self.assertEqual(result["result"]["summary"]["total_arrivals"], 0)
        status, detail = self.call(investigator, jar, "/api/cases/" + case_id)
        self.assertEqual(status, 200)
        self.assertEqual(len(detail["case"]["simulations"]), 1)
        event_types = [event["event_type"] for event in detail["case"]["events"]]
        self.assertIn("simulation_run", event_types)

    def test_admin_can_provision_user_and_last_admin_is_protected(self) -> None:
        admin, jar = self.client(self.admin)
        suffix = uuid.uuid4().hex[:8]
        status, created = self.call(admin, jar, "/api/admin/users", "POST", {
            "username": "new" + suffix,
            "display_name": "New Investigator",
            "password": "Temporary-Password-2026!",
            "role": "investigator",
            "email": None,
        })
        self.assertEqual(status, 201, created)
        self.assertTrue(created["user"]["must_change_password"])
        status, response = self.call(admin, jar, "/api/admin/users/" + self.admin["id"], "PATCH", {
            "is_active": False,
        })
        self.assertEqual(status, 400)
        self.assertIn("last active administrator", response["error"])

    def test_role_change_revokes_existing_sessions(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        account = self.database.create_user("rol" + suffix, "Role Change Investigator", self.password, "investigator", must_change_password=False)
        investigator, investigator_jar = self.client(account)
        admin, admin_jar = self.client(self.admin)
        status, _ = self.call(
            admin, admin_jar, "/api/admin/users/" + account["id"], "PATCH", {"role": "viewer"}
        )
        self.assertEqual(status, 200)
        status, _ = self.call(investigator, investigator_jar, "/api/cases")
        self.assertEqual(status, 401)

    def test_case_event_history_is_database_append_only(self) -> None:
        investigator, jar = self.client(self.investigator)
        case_id = self.create_case(investigator, jar, "Immutable audit history case")
        with self.assertRaises(RaiseException):
            with self.database.connect() as conn:
                conn.execute(
                    "UPDATE hecs_case_events SET event_type='tampered' WHERE case_id=%s",
                    (uuid.UUID(case_id),),
                )

    def test_deactivated_user_session_is_rejected(self) -> None:
        suffix = uuid.uuid4().hex[:8]
        account = self.database.create_user("tmp" + suffix, "Temporary Investigator", self.password, "investigator", must_change_password=False)
        opener, jar = self.client(account)
        admin, admin_jar = self.client(self.admin)
        status, _ = self.call(admin, admin_jar, "/api/admin/users/" + account["id"], "PATCH", {"is_active": False})
        self.assertEqual(status, 200)
        status, _ = self.call(opener, jar, "/api/cases")
        self.assertEqual(status, 401)


class PasswordAndPolicyUnitTests(unittest.TestCase):
    def test_case_enum_fields_reject_unhashable_json_values(self) -> None:
        for payload in (
            {"title": "Valid investigation title", "incident_type": []},
            {"title": "Valid investigation title", "priority": {}},
            {"status": []},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(server.RequestError):
                    _validate_case_fields(payload, creating=("incident_type" in payload or "priority" in payload))

    def test_password_hash_is_salted_and_verifiable(self) -> None:
        first = hash_password("Long-Unique-Password-2026!")
        second = hash_password("Long-Unique-Password-2026!")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("Long-Unique-Password-2026!", first))
        self.assertFalse(verify_password("wrong-password", first))

    def test_role_permissions_are_explicit(self) -> None:
        self.assertTrue(has_permission({"role": "admin"}, "users.manage"))
        self.assertTrue(has_permission({"role": "investigator"}, "cases.create"))
        self.assertFalse(has_permission({"role": "viewer"}, "cases.create"))
        self.assertFalse(has_permission({"role": "reviewer"}, "simulations.run"))

    def test_investigator_case_scope_uses_creator_or_assignee(self) -> None:
        investigator = {"id": "user-a", "role": "investigator"}
        own = {"created_by": "user-a", "assigned_to": None}
        assigned = {"created_by": "user-b", "assigned_to": "user-a"}
        other = {"created_by": "user-b", "assigned_to": "user-c"}
        self.assertTrue(can_read_case(investigator, own))
        self.assertTrue(can_update_case(investigator, assigned))
        self.assertFalse(can_read_case(investigator, other))


if __name__ == "__main__":
    unittest.main()
