"""Safe server-side user role provisioning tool for ResolveDock demo accounts.

Usage:
    # Sync existing supervisor@resolvedock.demo account into Firestore user_roles/{uid}
    python provision_users.py --mode sync-supervisor

    # Create or sync demo operator account (password via --password or RESOLVEDOCK_OPERATOR_PASSWORD)
    python provision_users.py --mode create-operator --password "<secure-password>"

    # Inspect Firebase Auth users and their server-side Firestore user_roles records
    python provision_users.py --mode verify
"""

import argparse
import os
import sys

from firebase_admin import auth as fb_auth
from google.cloud import firestore

from app.config import get_settings
from app.security.firebase_auth import get_firebase_app
from app.security.permissions import UserRole
from app.services.firestore_repository import COLLECTION_USER_ROLES, get_firestore_client

DEFAULT_SUPERVISOR_EMAIL = "supervisor@resolvedock.demo"
DEFAULT_OPERATOR_EMAIL = "operator@resolvedock.demo"


def _upsert_role_record(
    db: firestore.Client,
    *,
    uid: str,
    email: str | None,
    role: UserRole,
) -> None:
    db.collection(COLLECTION_USER_ROLES).document(uid).set(
        {
            "uid": uid,
            "email": email,
            "role": role.value,
            "active": True,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
    )


def sync_existing_user_role(
    *,
    email: str,
    role: UserRole,
) -> str:
    """Look up an existing Firebase Auth user by email (without changing password) and set its role."""
    cfg = get_settings()
    app = get_firebase_app(cfg.gcp_project_id)
    db = get_firestore_client(cfg)

    user = fb_auth.get_user_by_email(email, app=app)
    _upsert_role_record(db, uid=user.uid, email=user.email, role=role)
    print(f"[SYNCED] uid={user.uid} email={user.email} -> user_roles/{user.uid} role={role.value}")
    return user.uid


def create_or_sync_user(
    *,
    email: str,
    password: str,
    role: UserRole,
    display_name: str,
) -> str:
    """Create a Firebase Auth user if missing and assign its server-controlled Firestore role."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    cfg = get_settings()
    app = get_firebase_app(cfg.gcp_project_id)
    db = get_firestore_client(cfg)

    try:
        user = fb_auth.get_user_by_email(email, app=app)
        print(f"[EXISTS] Firebase Auth user uid={user.uid} email={user.email} (password unchanged)")
    except fb_auth.UserNotFoundError:
        user = fb_auth.create_user(
            email=email,
            password=password,
            display_name=display_name,
            email_verified=True,
            app=app,
        )
        print(f"[CREATED] Firebase Auth user uid={user.uid} email={user.email}")

    _upsert_role_record(db, uid=user.uid, email=user.email, role=role)
    print(f"[ROLE]   user_roles/{user.uid} -> role={role.value}")
    return user.uid


def verify_users() -> bool:
    """Print Firebase Auth users alongside their Firestore user_roles entries."""
    cfg = get_settings()
    app = get_firebase_app(cfg.gcp_project_id)
    db = get_firestore_client(cfg)

    users = list(fb_auth.list_users(app=app).iterate_all())
    if not users:
        print("No Firebase Auth users found.")
        return False

    has_supervisor = False
    for u in users:
        role_snap = db.collection(COLLECTION_USER_ROLES).document(u.uid).get()
        role_data = role_snap.to_dict() if role_snap.exists else None
        role_str = role_data.get("role") if role_data else "UNASSIGNED"
        active_str = role_data.get("active") if role_data else "N/A"
        print(
            f"uid={u.uid} | email={u.email} | disabled={u.disabled} | "
            f"firestore_role={role_str} (active={active_str})"
        )
        if role_str == UserRole.SUPERVISOR.value and active_str is True:
            has_supervisor = True

    return has_supervisor


def main() -> int:
    parser = argparse.ArgumentParser(description="ResolveDock Firebase user & role provisioning")
    parser.add_argument(
        "--mode",
        choices=["sync-supervisor", "create-operator", "verify"],
        required=True,
    )
    parser.add_argument("--email", default=None)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()

    if args.mode == "sync-supervisor":
        sync_existing_user_role(
            email=args.email or DEFAULT_SUPERVISOR_EMAIL,
            role=UserRole.SUPERVISOR,
        )
        return 0

    if args.mode == "create-operator":
        pw = args.password or os.environ.get("RESOLVEDOCK_OPERATOR_PASSWORD", "")
        if not pw:
            print(
                "ERROR: Provide --password or set RESOLVEDOCK_OPERATOR_PASSWORD env var.",
                file=sys.stderr,
            )
            return 1
        create_or_sync_user(
            email=args.email or DEFAULT_OPERATOR_EMAIL,
            password=pw,
            role=UserRole.OPERATOR,
            display_name="ResolveDock Receiving Operator",
        )
        return 0

    if args.mode == "verify":
        ok = verify_users()
        return 0 if ok else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
