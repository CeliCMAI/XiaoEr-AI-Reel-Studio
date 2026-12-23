"""First start without a login form (STUDIO_NO_LOGIN=1): make the owner account that a browser on this computer works as.

Does nothing when an owner already exists or when the login form is on. The password is random and never shown; to use the
login form later, run ``scripts\\auth.ps1 owner`` for a one-time reset code.
"""

from __future__ import annotations

import os
import secrets

from . import auth
from .config import get_settings
from .db import immediate, migrate, session


def ensure_owner() -> bool:
    """True when a new owner was made."""
    if os.getenv("STUDIO_NO_LOGIN", "0") != "1":
        return False
    settings = get_settings()
    migrate(settings)
    with session(settings) as c:
        if not auth.setup_needed(c):
            return False
        secret = secrets.token_urlsafe(32)
        password = auth.encode({"password": secret, "confirm": secret})
        with immediate(c):
            if not auth.setup_needed(c):
                return False
            auth.add(c, {"username": "owner", "email": "owner@studio.invalid", "full_name": "Owner"}, "super_admin", password)
    return True


if __name__ == "__main__":
    if ensure_owner():
        print("Owner account ready")
