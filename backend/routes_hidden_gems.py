"""Community-submitted Hidden Gems API.

Public users can browse/search posts. Signed-in users can submit posts and
delete only their own posts. No admin approval workflow is used.
"""

import json
import re
import uuid
from functools import wraps

from flask import Blueprint, jsonify, request, session, send_from_directory
from . import db
from .config import DATA_DIR

bp = Blueprint("hidden_gems", __name__, url_prefix="/api/hidden-gems")

UPLOAD_DIR = DATA_DIR / "hidden_gems"
MAX_PHOTOS = 5
MAX_PHOTO_BYTES = 3 * 1024 * 1024
CATEGORIES = {
    "Nature", "Waterfall", "Viewpoint", "Beach", "Historical",
    "Religious", "Adventure", "Village", "Other"
}


def _error(message, status=400):
    return jsonify({"error": message}), status


def _signed_in(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user_id = session.get("uid")
        if not user_id or not db.user_by_id(user_id):
            session.clear()
            return _error("Please sign in to share a Hidden Gem.", 401)
        return fn(*args, **kwargs)
    return wrapped


def _valid_image(data):
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def _post_json(row):
    photos = json.loads(row["photos"])
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "author": row["author"],
        "place_name": row["place_name"],
        "address": row["address"],
        "map_link": row["map_link"],
        "category": row["category"],
        "description": row["description"],
        "why_visit": row["why_visit"],
        "photos": [f"/api/hidden-gems/photos/{name}" for name in photos],
        "created_at": row["created_at"]
    }


@bp.get("")
def list_gems():
    search = str(request.args.get("q", "")).strip()[:100]
    with db.conn() as conn:
        if search:
            term = f"%{search}%"
            rows = conn.execute(
                """SELECT g.*, u.name AS author
                   FROM hidden_gems g JOIN users u ON u.id=g.user_id
                   WHERE g.place_name LIKE ? OR g.address LIKE ?
                      OR g.category LIKE ? OR g.description LIKE ?
                      OR g.why_visit LIKE ?
                   ORDER BY g.id DESC LIMIT 200""",
                (term, term, term, term, term)
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT g.*, u.name AS author
                   FROM hidden_gems g JOIN users u ON u.id=g.user_id
                   ORDER BY g.id DESC LIMIT 200"""
            ).fetchall()

    return jsonify({"gems": [_post_json(row) for row in rows]})


@bp.get("/photos/<path:filename>")
def gem_photo(filename):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", filename):
        return _error("Photo not found.", 404)
    return send_from_directory(UPLOAD_DIR, filename, max_age=86400)


@bp.post("")
@_signed_in
def create_gem():
    place_name = str(request.form.get("place_name", "")).strip()
    address = str(request.form.get("address", "")).strip()
    map_link = str(request.form.get("map_link", "")).strip()
    category = str(request.form.get("category", "Other")).strip()
    description = str(request.form.get("description", "")).strip()
    why_visit = str(request.form.get("why_visit", "")).strip()

    if not 2 <= len(place_name) <= 100:
        return _error("Place name must be 2 to 100 characters.")
    if not 3 <= len(address) <= 250:
        return _error("Please enter the place address or location.")
    if category not in CATEGORIES:
        return _error("Please choose a valid category.")
    if not 10 <= len(description) <= 1200:
        return _error("Description must be 10 to 1200 characters.")
    if not 5 <= len(why_visit) <= 500:
        return _error("Tell other travellers why this place is worth visiting.")
    if map_link and not re.match(r"^https?://", map_link, re.I):
        return _error("Map link must start with http:// or https://.")
    if len(map_link) > 500:
        return _error("Map link is too long.")

    uploads = [f for f in request.files.getlist("photos") if f and f.filename]
    if not 1 <= len(uploads) <= MAX_PHOTOS:
        return _error("Upload between 1 and 5 photos.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved = []

    try:
        for photo in uploads:
            data = photo.read(MAX_PHOTO_BYTES + 1)
            if not data or len(data) > MAX_PHOTO_BYTES:
                raise ValueError("Each photo must be smaller than 3 MB.")
            extension = _valid_image(data)
            if not extension:
                raise ValueError("Only JPG, PNG and WEBP image files are allowed.")

            filename = uuid.uuid4().hex + extension
            (UPLOAD_DIR / filename).write_bytes(data)
            saved.append(filename)

        with db.conn() as conn:
            cur = conn.execute(
                """INSERT INTO hidden_gems
                   (user_id, place_name, address, map_link, category,
                    description, why_visit, photos, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session["uid"], place_name, address, map_link, category,
                    description, why_visit, json.dumps(saved), db.now_iso()
                )
            )
            gem_id = cur.lastrowid

        return jsonify({
            "id": gem_id,
            "message": "Your Hidden Gem has been shared."
        }), 201

    except ValueError as exc:
        for filename in saved:
            (UPLOAD_DIR / filename).unlink(missing_ok=True)
        return _error(str(exc))
    except Exception:
        for filename in saved:
            (UPLOAD_DIR / filename).unlink(missing_ok=True)
        raise


@bp.delete("/<int:gem_id>")
@_signed_in
def delete_gem(gem_id):
    with db.conn() as conn:
        row = conn.execute(
            "SELECT photos FROM hidden_gems WHERE id=? AND user_id=?",
            (gem_id, session["uid"])
        ).fetchone()

        if not row:
            return _error("Hidden Gem not found or you do not own this post.", 404)

        conn.execute(
            "DELETE FROM hidden_gems WHERE id=? AND user_id=?",
            (gem_id, session["uid"])
        )

    for filename in json.loads(row["photos"]):
        if re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", filename):
            (UPLOAD_DIR / filename).unlink(missing_ok=True)

    return jsonify({"ok": True})
