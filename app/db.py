"""PostgreSQL persistence for users, sessions, investigation cases and runs."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import uuid

import psycopg
from psycopg.rows import dict_row
from psycopg.errors import UniqueViolation

from security import DUMMY_PASSWORD_HASH, hash_password, normalise_username, validate_password, verify_password

APP_ROOT = Path(__file__).resolve().parent
MIGRATIONS = APP_ROOT / "migrations"


class Database:
    def __init__(
        self,
        host: str,
        port: int,
        dbname: str,
        user: str,
        password: str,
        sslmode: str = "prefer",
    ) -> None:
        self.connection_args = {
            "host": host,
            "port": port,
            "dbname": dbname,
            "user": user,
            "password": password,
            "sslmode": sslmode,
            "connect_timeout": 5,
            "row_factory": dict_row,
        }

    @classmethod
    def from_env(cls) -> "Database":
        required = ("HECS_DB_HOST", "HECS_DB_NAME", "HECS_DB_USER", "HECS_DB_PASSWORD")
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise RuntimeError("Missing database environment setting(s): " + ", ".join(missing))
        try:
            port = int(os.environ.get("HECS_DB_PORT", "5432"))
        except ValueError as exc:
            raise RuntimeError("HECS_DB_PORT must be an integer.") from exc
        if not 1 <= port <= 65535:
            raise RuntimeError("HECS_DB_PORT must be between 1 and 65535.")
        return cls(
            os.environ["HECS_DB_HOST"],
            port,
            os.environ["HECS_DB_NAME"],
            os.environ["HECS_DB_USER"],
            os.environ["HECS_DB_PASSWORD"],
            os.environ.get("HECS_DB_SSLMODE", "prefer"),
        )

    def connect(self):
        return psycopg.connect(**self.connection_args)

    def migrate(self) -> None:
        with self.connect() as conn:
            # Prevent two replicas from applying the same migration simultaneously.
            conn.execute("SELECT pg_advisory_xact_lock(481516, 2341)")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS hecs_schema_migrations "
                "(version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())"
            )
            applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM hecs_schema_migrations").fetchall()
            }
            for migration in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
                version = migration.name
                if version in applied:
                    continue
                sql = migration.read_text(encoding="utf-8")
                conn.execute(sql, prepare=False)
                conn.execute(
                    "INSERT INTO hecs_schema_migrations(version) VALUES (%s)",
                    (version,),
                )

    def health(self) -> bool:
        with self.connect() as conn:
            return conn.execute("SELECT 1 AS ready").fetchone()["ready"] == 1

    @staticmethod
    def _public_user(row: dict | None) -> dict | None:
        if row is None:
            return None
        return {
            "id": str(row["id"]),
            "username": row["username"],
            "display_name": row["display_name"],
            "email": row.get("email"),
            "role": row["role"],
            "is_active": row["is_active"],
            "must_change_password": row["must_change_password"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_login_at": row.get("last_login_at"),
        }

    def active_admin_exists(self) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT EXISTS (SELECT 1 FROM hecs_users WHERE role='admin' AND is_active=TRUE) AS present"
            ).fetchone()
            return bool(row["present"])

    def ensure_bootstrap_admin(self, username: str | None, display_name: str | None, password: str | None) -> None:
        if self.active_admin_exists():
            return
        if not username or not display_name or not password:
            raise RuntimeError(
                "No active administrator exists. Set HECS_BOOTSTRAP_ADMIN_USERNAME, "
                "HECS_BOOTSTRAP_ADMIN_DISPLAY_NAME and HECS_BOOTSTRAP_ADMIN_PASSWORD for first startup."
            )
        existing = self.get_user_by_username(username)
        if existing:
            raise RuntimeError("The bootstrap username already exists but no active administrator is available.")
        self.create_user(
            username=username,
            display_name=display_name,
            password=password,
            role="admin",
            email=None,
            must_change_password=False,
        )

    def get_user_by_username(self, username: str) -> dict | None:
        normalized = normalise_username(username)
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM hecs_users WHERE username=%s",
                (normalized,),
            ).fetchone()
            return self._public_user(row)

    def create_user(
        self,
        username: str,
        display_name: str,
        password: str,
        role: str,
        email: str | None = None,
        must_change_password: bool = True,
    ) -> dict:
        normalized = normalise_username(username)
        validate_password(password)
        display_name = display_name.strip() if isinstance(display_name, str) else ""
        if not 1 <= len(display_name) <= 120:
            raise ValueError("Display name must contain 1–120 characters.")
        if role not in ("admin", "investigator", "reviewer", "viewer"):
            raise ValueError("Role must be admin, investigator, reviewer or viewer.")
        if email is not None:
            if not isinstance(email, str):
                raise ValueError("Email address must be text.")
            email = email.strip().lower()
            if len(email) > 254 or ("@" not in email and email != ""):
                raise ValueError("Email address is invalid.")
            if email == "":
                email = None
        user_id = uuid.uuid4()
        try:
            with self.connect() as conn:
                row = conn.execute(
                    """
                    INSERT INTO hecs_users
                        (id, username, display_name, email, password_hash, role, must_change_password)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        user_id, normalized, display_name, email, hash_password(password),
                        role, must_change_password,
                    ),
                ).fetchone()
        except UniqueViolation as exc:
            raise ValueError("That username is already registered.") from exc
        return self._public_user(row)

    def list_users(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, username, display_name, email, role, is_active,
                       must_change_password, created_at, updated_at, last_login_at
                FROM hecs_users
                ORDER BY username
                """
            ).fetchall()
            return [self._public_user(row) for row in rows]

    def update_user(
        self,
        user_id: str,
        role: str | None = None,
        is_active: bool | None = None,
        reset_password: str | None = None,
    ) -> dict:
        target_id = uuid.UUID(user_id)
        if role is not None and role not in ("admin", "investigator", "reviewer", "viewer"):
            raise ValueError("Role must be admin, investigator, reviewer or viewer.")
        if is_active is not None and not isinstance(is_active, bool):
            raise ValueError("is_active must be a boolean.")
        if reset_password is not None:
            validate_password(reset_password)

        with self.connect() as conn:
            # Serialize administrator demotions/deactivations so two concurrent
            # requests cannot both observe another active administrator and
            # leave the deployment with no active administrator.
            conn.execute("SELECT pg_advisory_xact_lock(481516, 2342)")
            current = conn.execute(
                "SELECT * FROM hecs_users WHERE id=%s FOR UPDATE",
                (target_id,),
            ).fetchone()
            if current is None:
                raise LookupError("User not found.")
            next_role = role if role is not None else current["role"]
            next_active = is_active if is_active is not None else current["is_active"]
            if current["role"] == "admin" and current["is_active"] and (
                next_role != "admin" or not next_active
            ):
                count = conn.execute(
                    "SELECT COUNT(*) AS count FROM hecs_users "
                    "WHERE role='admin' AND is_active=TRUE AND id<>%s",
                    (target_id,),
                ).fetchone()["count"]
                if count < 1:
                    raise ValueError("The last active administrator cannot be demoted or disabled.")

            assignments = ["role=%s", "is_active=%s", "updated_at=NOW()"]
            values: list = [next_role, next_active]
            if reset_password is not None:
                assignments.extend(["password_hash=%s", "must_change_password=TRUE", "failed_login_attempts=0", "locked_until=NULL"])
                values.append(hash_password(reset_password))
            if reset_password is not None or next_role != current["role"] or next_active != current["is_active"]:
                # Role and account-status changes take effect immediately across all active sessions.
                conn.execute("DELETE FROM hecs_sessions WHERE user_id=%s", (target_id,))
            values.append(target_id)
            row = conn.execute(
                "UPDATE hecs_users SET " + ", ".join(assignments) + " WHERE id=%s RETURNING *",
                values,
            ).fetchone()
            return self._public_user(row)

    def authenticate(self, username: str, password: str) -> tuple[dict, str, str] | None:
        try:
            normalized = normalise_username(username)
        except ValueError:
            normalized = ""
        if not isinstance(password, str) or len(password) > 128:
            verify_password("invalid-login-placeholder", DUMMY_PASSWORD_HASH)
            return None

        with self.connect() as conn:
            row = None
            if normalized:
                row = conn.execute(
                    "SELECT * FROM hecs_users WHERE username=%s FOR UPDATE",
                    (normalized,),
                ).fetchone()
            if row is None:
                verify_password(password, DUMMY_PASSWORD_HASH)
                return None
            if not row["is_active"]:
                verify_password(password, row["password_hash"])
                return None
            if row["locked_until"] is not None and row["locked_until"] > datetime.now(timezone.utc):
                verify_password(password, row["password_hash"])
                return None
            if not verify_password(password, row["password_hash"]):
                attempts = int(row["failed_login_attempts"]) + 1
                conn.execute(
                    """
                    UPDATE hecs_users
                    SET failed_login_attempts=%s,
                        locked_until=CASE WHEN %s >= 8 THEN NOW() + INTERVAL '15 minutes' ELSE NULL END,
                        updated_at=NOW()
                    WHERE id=%s
                    """,
                    (attempts, attempts, row["id"]),
                )
                return None

            token = secrets.token_urlsafe(32)
            csrf_token = secrets.token_urlsafe(32)
            conn.execute(
                """
                INSERT INTO hecs_sessions(token_hash, user_id, csrf_token, expires_at)
                VALUES (%s, %s, %s, NOW() + INTERVAL '8 hours')
                """,
                (hashlib.sha256(token.encode("utf-8")).hexdigest(), row["id"], csrf_token),
            )
            updated = conn.execute(
                """
                UPDATE hecs_users
                SET failed_login_attempts=0, locked_until=NULL, last_login_at=NOW(), updated_at=NOW()
                WHERE id=%s RETURNING *
                """,
                (row["id"],),
            ).fetchone()
            return self._public_user(updated), token, csrf_token

    def session_for_token(self, token: str) -> dict | None:
        if not isinstance(token, str) or not 20 <= len(token) <= 100:
            return None
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT u.*, s.csrf_token
                FROM hecs_sessions s
                JOIN hecs_users u ON u.id=s.user_id
                WHERE s.token_hash=%s AND s.expires_at>NOW() AND u.is_active=TRUE
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            return {"user": self._public_user(row), "csrf_token": row["csrf_token"]}

    def revoke_session(self, token: str | None) -> None:
        if not token:
            return
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self.connect() as conn:
            conn.execute("DELETE FROM hecs_sessions WHERE token_hash=%s", (token_hash,))

    def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        validate_password(new_password)
        target_id = uuid.UUID(user_id)
        with self.connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM hecs_users WHERE id=%s FOR UPDATE",
                (target_id,),
            ).fetchone()
            if row is None or not verify_password(current_password, row["password_hash"]):
                raise ValueError("Current password is incorrect.")
            conn.execute(
                """
                UPDATE hecs_users
                SET password_hash=%s, must_change_password=FALSE, updated_at=NOW()
                WHERE id=%s
                """,
                (hash_password(new_password), target_id),
            )
            conn.execute("DELETE FROM hecs_sessions WHERE user_id=%s", (target_id,))

    def create_case(self, actor_id: str, values: dict) -> dict:
        case_id = uuid.uuid4()
        with self.connect() as conn:
            sequence = conn.execute("SELECT nextval('hecs_case_number_seq') AS value").fetchone()["value"]
            year = datetime.now(timezone.utc).year
            case_number = f"HECS-{year}-{sequence:06d}"
            row = conn.execute(
                """
                INSERT INTO hecs_investigation_cases
                    (id, case_number, title, incident_type, priority, status, summary,
                     location_code, incident_at, tags, created_by, assigned_to)
                VALUES (%s, %s, %s, %s, %s, 'open', %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    case_id, case_number, values["title"], values["incident_type"],
                    values["priority"], values["summary"], values.get("location_code"),
                    values.get("incident_at"), values.get("tags", []), uuid.UUID(actor_id),
                    uuid.UUID(values["assigned_to"]) if values.get("assigned_to") else None,
                ),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO hecs_case_events(case_id, actor_id, event_type, details)
                VALUES (%s, %s, 'created', %s::jsonb)
                """,
                (case_id, uuid.UUID(actor_id), json.dumps({"case_number": case_number, "title": values["title"]})),
            )
            return self._case_summary(row)

    @staticmethod
    def _case_summary(row: dict) -> dict:
        return {
            **row,
            "created_by": str(row["created_by"]),
            "assigned_to": str(row["assigned_to"]) if row["assigned_to"] else None,
            "id": str(row["id"]),
        }

    def get_case(self, case_id: str) -> dict | None:
        target_id = uuid.UUID(case_id)
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT c.*, creator.display_name AS created_by_name,
                       assignee.display_name AS assigned_to_name
                FROM hecs_investigation_cases c
                JOIN hecs_users creator ON creator.id=c.created_by
                LEFT JOIN hecs_users assignee ON assignee.id=c.assigned_to
                WHERE c.id=%s
                """,
                (target_id,),
            ).fetchone()
            if row is None:
                return None
            events = conn.execute(
                """
                SELECT e.id, e.event_type, e.details, e.created_at, u.username, u.display_name
                FROM hecs_case_events e JOIN hecs_users u ON u.id=e.actor_id
                WHERE e.case_id=%s ORDER BY e.created_at DESC, e.id DESC
                """,
                (target_id,),
            ).fetchall()
            simulations = conn.execute(
                """
                SELECT id, created_by, scenario, result, created_at
                FROM hecs_simulation_runs WHERE case_id=%s ORDER BY created_at DESC
                """,
                (target_id,),
            ).fetchall()
            row = self._case_summary(row)
            row["created_by_name"] = row.pop("created_by_name")
            row["assigned_to_name"] = row.pop("assigned_to_name")
            row["events"] = events
            row["simulations"] = simulations
            return row

    def list_cases(
        self,
        user: dict,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        where: list[str] = []
        params: list = []
        if user["role"] == "investigator":
            where.append("(c.created_by=%s OR c.assigned_to=%s)")
            params.extend([uuid.UUID(user["id"]), uuid.UUID(user["id"])])
        if status:
            where.append("c.status=%s")
            params.append(status)
        if priority:
            where.append("c.priority=%s")
            params.append(priority)
        clause = " WHERE " + " AND ".join(where) if where else ""
        with self.connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS count FROM hecs_investigation_cases c" + clause,
                params,
            ).fetchone()["count"]
            rows = conn.execute(
                """
                SELECT c.id, c.case_number, c.title, c.incident_type, c.priority, c.status,
                       c.location_code, c.created_at, c.updated_at,
                       creator.display_name AS created_by_name,
                       assignee.display_name AS assigned_to_name,
                       c.created_by, c.assigned_to
                FROM hecs_investigation_cases c
                JOIN hecs_users creator ON creator.id=c.created_by
                LEFT JOIN hecs_users assignee ON assignee.id=c.assigned_to
                """
                + clause
                + " ORDER BY c.updated_at DESC LIMIT %s OFFSET %s",
                params + [limit, offset],
            ).fetchall()
            output = []
            for row in rows:
                item = dict(row)
                item["id"] = str(item["id"])
                item["created_by"] = str(item["created_by"])
                item["assigned_to"] = str(item["assigned_to"]) if item["assigned_to"] else None
                output.append(item)
            return {"items": output, "total": total, "limit": limit, "offset": offset}

    def update_case(self, actor_id: str, case_id: str, changes: dict, event_type: str = "updated") -> dict:
        target_id = uuid.UUID(case_id)
        if not changes:
            case = self.get_case(case_id)
            if case is None:
                raise LookupError("Case not found.")
            return case
        columns = {
            "title": "title",
            "incident_type": "incident_type",
            "priority": "priority",
            "status": "status",
            "summary": "summary",
            "location_code": "location_code",
            "incident_at": "incident_at",
            "tags": "tags",
            "review_note": "review_note",
            "assigned_to": "assigned_to",
        }
        if set(changes) - set(columns):
            raise ValueError("Unsupported case update field.")
        if "assigned_to" in changes and changes["assigned_to"] is not None:
            changes = dict(changes)
            changes["assigned_to"] = uuid.UUID(changes["assigned_to"])
        assignments = [columns[key] + "=%s" for key in changes]
        values = list(changes.values())
        if "status" in changes:
            assignments.append("closed_at=CASE WHEN %s='closed' THEN COALESCE(closed_at, NOW()) ELSE NULL END")
            values.append(changes["status"])
        assignments.append("updated_at=NOW()")
        with self.connect() as conn:
            before = conn.execute(
                "SELECT * FROM hecs_investigation_cases WHERE id=%s FOR UPDATE",
                (target_id,),
            ).fetchone()
            if before is None:
                raise LookupError("Case not found.")
            values.append(target_id)
            after = conn.execute(
                "UPDATE hecs_investigation_cases SET " + ", ".join(assignments) +
                " WHERE id=%s RETURNING *",
                values,
            ).fetchone()
            conn.execute(
                """
                INSERT INTO hecs_case_events(case_id, actor_id, event_type, details)
                VALUES (%s, %s, %s, %s::jsonb)
                """,
                (
                    target_id, uuid.UUID(actor_id), event_type,
                    json.dumps({"before": {key: str(before[key]) for key in changes},
                                "after": {key: str(after[key]) for key in changes}}),
                ),
            )
            return self._case_summary(after)

    def save_simulation(self, actor_id: str, case_id: str, scenario: dict, result: dict) -> dict:
        run_id = uuid.uuid4()
        target_id = uuid.UUID(case_id)
        with self.connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM hecs_investigation_cases WHERE id=%s",
                (target_id,),
            ).fetchone()
            if not exists:
                raise LookupError("Case not found.")
            row = conn.execute(
                """
                INSERT INTO hecs_simulation_runs(id, case_id, created_by, scenario, result)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)
                RETURNING id, case_id, created_by, created_at
                """,
                (
                    run_id, target_id, uuid.UUID(actor_id),
                    json.dumps(scenario), json.dumps(result),
                ),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO hecs_case_events(case_id, actor_id, event_type, details)
                VALUES (%s, %s, 'simulation_run', %s::jsonb)
                """,
                (
                    target_id, uuid.UUID(actor_id),
                    json.dumps({"simulation_id": str(run_id), "mode": result.get("mode")}),
                ),
            )
            return {key: str(value) if isinstance(value, uuid.UUID) else value for key, value in row.items()}
