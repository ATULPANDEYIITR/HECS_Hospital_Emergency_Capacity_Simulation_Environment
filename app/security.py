"""Password hashing and role policy for the authenticated HECS deployment."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

PBKDF2_ITERATIONS = 600_000
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")

# A syntactically valid hash used to keep unknown-user login attempts expensive.
_DUMMY_SALT = bytes.fromhex("00112233445566778899aabbccddeeff")
_DUMMY_DIGEST = hashlib.pbkdf2_hmac("sha256", b"invalid-account-placeholder", _DUMMY_SALT, PBKDF2_ITERATIONS)
DUMMY_PASSWORD_HASH = "pbkdf2_sha256$%d$%s$%s" % (
    PBKDF2_ITERATIONS,
    base64.urlsafe_b64encode(_DUMMY_SALT).decode("ascii"),
    base64.urlsafe_b64encode(_DUMMY_DIGEST).decode("ascii"),
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": frozenset({
        "users.manage", "cases.create", "cases.read_all", "cases.update_all",
        "cases.assign", "cases.review", "simulations.run",
    }),
    "investigator": frozenset({
        "cases.create", "cases.read_scoped", "cases.update_scoped", "simulations.run",
    }),
    "reviewer": frozenset({"cases.read_all", "cases.review"}),
    "viewer": frozenset({"cases.read_all"}),
}
VALID_ROLES = frozenset(ROLE_PERMISSIONS)


def normalise_username(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Username must be text.")
    username = value.strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("Username must be 3–64 characters and use letters, numbers, dots, underscores or hyphens.")
    return username


def validate_password(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Password must be text.")
    if not PASSWORD_MIN_LENGTH <= len(value) <= PASSWORD_MAX_LENGTH:
        raise ValueError(f"Password must contain {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} characters.")
    if len(value.encode("utf-8")) > 1024:
        raise ValueError("Password is too long.")
    return value


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (
        PBKDF2_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds_text, salt_text, digest_text = encoded.split("$", 3)
        rounds = int(rounds_text)
        if algorithm != "pbkdf2_sha256" or not 100_000 <= rounds <= 2_000_000:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
        if len(salt) != 16 or len(expected) != 32:
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
        return hmac.compare_digest(candidate, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def has_permission(user: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(str(user.get("role", "")), frozenset())


def can_read_case(user: dict, case: dict) -> bool:
    if has_permission(user, "cases.read_all"):
        return True
    if has_permission(user, "cases.read_scoped"):
        user_id = str(user.get("id"))
        return str(case.get("created_by")) == user_id or str(case.get("assigned_to")) == user_id
    return False


def can_update_case(user: dict, case: dict) -> bool:
    if has_permission(user, "cases.update_all"):
        return True
    if has_permission(user, "cases.update_scoped"):
        user_id = str(user.get("id"))
        return str(case.get("created_by")) == user_id or str(case.get("assigned_to")) == user_id
    return False
