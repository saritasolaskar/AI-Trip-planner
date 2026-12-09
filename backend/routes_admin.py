
"""Admin-only APIs for the TourismSense AI dashboard."""

from functools import wraps

from flask import Blueprint, jsonify, session

from . import db
from . import destinations as DEST

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def admin_required(fn):
    """Allow access only to a signed-in administrator."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        user_id = session.get("uid")

        if not user_id:
            return jsonify({"error": "Please sign in first."}), 401

        user = db.user_by_id(user_id)

        if not user:
            session.clear()
            return jsonify({"error": "Account not found."}), 401

        if user["role"] != "admin":
            return jsonify({"error": "Admin access required."}), 403

        return fn(*args, **kwargs)

    return wrapper


@bp.get("/overview")
@admin_required
def overview():
    """Return real counts from the project's database."""

    return jsonify(db.admin_overview(
        destination_count=len(DEST.all_destinations())
    ))


@bp.get("/users")
@admin_required
def users():
    """Return registered users without password hashes."""

    return jsonify({"users": db.admin_user_list()})
