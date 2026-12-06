"""Faculty authentication helpers backed by Streamlit Secrets (or test env)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from typing import Mapping

import streamlit as st

PBKDF2_PREFIX = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 200_000


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    return f"{PBKDF2_PREFIX}${iterations}${salt}${digest}"


def verify_password(password: str, stored_secret: str) -> bool:
    """Verify a candidate password against either a PBKDF2 hash or plaintext secret."""
    if not stored_secret:
        return False

    if stored_secret.startswith(f"{PBKDF2_PREFIX}$"):
        parts = stored_secret.split("$")
        if len(parts) != 4:
            return False
        _, iter_str, salt, expected_hex = parts
        try:
            iterations = int(iter_str)
        except ValueError:
            return False
        candidate_hex = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
        ).hex()
        return hmac.compare_digest(candidate_hex, expected_hex)

    return hmac.compare_digest(password.encode("utf-8"), stored_secret.encode("utf-8"))


def get_configured_faculty_users() -> dict[str, str]:
    """Load configured `{username: password_or_hash}` mapping without leaking errors."""
    env_json = os.environ.get("SAMS_FACULTY_USERS_JSON")
    if env_json:
        try:
            parsed = json.loads(env_json)
            if isinstance(parsed, Mapping):
                return {str(k).strip(): str(v) for k, v in parsed.items() if str(k).strip()}
        except json.JSONDecodeError:
            return {}

    try:
        if "faculty_users" in st.secrets:
            raw = st.secrets["faculty_users"]
            return {str(k).strip(): str(v) for k, v in raw.items() if str(k).strip()}
    except Exception:
        return {}

    return {}


def authenticate_faculty(username: str, password: str) -> bool:
    """Validate faculty credentials against configured users."""
    clean_user = username.strip()
    if not clean_user or not password:
        return False

    users = get_configured_faculty_users()
    stored = users.get(clean_user)
    if stored is None:
        return False
    return verify_password(password, stored)


def is_faculty_authenticated() -> bool:
    """Return True if the current Streamlit session is signed in as faculty."""
    return bool(st.session_state.get("faculty_authenticated", False))


def get_current_faculty_user() -> str | None:
    """Return the signed-in faculty username, or None if in public view-only mode."""
    if not is_faculty_authenticated():
        return None
    return st.session_state.get("faculty_username")


def sign_in_faculty(username: str) -> None:
    """Mark the current session as authenticated faculty."""
    st.session_state["faculty_authenticated"] = True
    st.session_state["faculty_username"] = username.strip()


def sign_out_faculty() -> None:
    """Clear faculty authentication from the current session."""
    st.session_state["faculty_authenticated"] = False
    st.session_state.pop("faculty_username", None)
