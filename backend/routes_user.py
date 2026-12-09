"""Accounts (sign up / sign in), saved destinations, saved itineraries and community reviews."""
import json
import re
import sqlite3
import time
from collections import defaultdict, deque
from functools import wraps

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import db
from . import destinations as DEST
from .routes_data import _place_key

bp = Blueprint("user", __name__)
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
_attempts = defaultdict(deque)
MAX_ATTEMPTS, WINDOW = 8, 600          # 8 tries per 10 minutes per address+email
MAX_REVIEWS_PER_DAY = 10


def _err(message, code=400):
    return jsonify({"error": message}), code


def uid():
    return session.get("uid")


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not uid():
            return _err("Please sign in first.", 401)
        return fn(*a, **kw)
    return wrapper


def _user_json(row):
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "role": row["role"]
    }


# ---------- auth ----------
@bp.post("/api/auth/register")
def register():
    b = request.get_json(silent=True) or {}
    email, name, pw = str(b.get("email", "")).strip().lower(), str(b.get("name", "")).strip(), str(b.get("password", ""))
    if not EMAIL_RE.match(email):
        return _err("Please enter a valid email address.")
    if not 1 <= len(name) <= 60:
        return _err("Please enter your name (up to 60 characters).")
    if not 8 <= len(pw) <= 128:
        return _err("Password must be 8 to 128 characters.")
    try:
        new_id = db.create_user(email, name, generate_password_hash(pw))
    except sqlite3.IntegrityError:
        return _err("An account with this email already exists.", 409)
    session.clear()
    session["uid"] = new_id
    return jsonify({"user": _user_json(db.user_by_id(new_id))}), 201


@bp.post("/api/auth/login")
def login():
    b = request.get_json(silent=True) or {}
    email, pw = str(b.get("email", "")).strip().lower(), str(b.get("password", ""))
    key, now = (request.remote_addr, email), time.time()
    q = _attempts[key]
    while q and now - q[0] > WINDOW:
        q.popleft()
    if len(q) >= MAX_ATTEMPTS:
        return _err("Too many attempts. Please wait a few minutes and try again.", 429)
    row = db.user_by_email(email)
    if not row or not check_password_hash(row["password_hash"], pw):
        q.append(now)
        return _err("Wrong email or password.", 401)
    session.clear()
    session["uid"] = row["id"]
    return jsonify({"user": _user_json(row)})


@bp.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.get("/api/auth/me")
def me():
    row = db.user_by_id(uid()) if uid() else None
    return jsonify({"user": _user_json(row) if row else None})


# ---------- saved ----------
@bp.get("/api/me/saved")
@login_required
def saved():
    return jsonify(db.saved_overview(uid()))


@bp.route("/api/me/saved-destinations/<dest_id>", methods=["PUT", "DELETE"])
@login_required
def saved_destination(dest_id):
    if not DEST.get(dest_id):
        return _err("Unknown destination.", 404)
    db.set_saved_destination(uid(), dest_id, request.method == "PUT")
    return jsonify({"ok": True})


@bp.route("/api/me/saved-places", methods=["PUT", "DELETE"])
@login_required
def saved_place():
    b = request.get_json(silent=True) or {}
    key = _place_key(b.get("place_key") or request.args.get("place_key"))
    if not key:
        return _err("place_key must be a destination id or an OpenStreetMap id like osm:node/123.")
    db.set_saved_place(uid(), key, str(b.get("name", ""))[:120], str(b.get("category", ""))[:30],
                       str(b.get("dest_id", ""))[:40], request.method == "PUT")
    return jsonify({"ok": True})


@bp.post("/api/me/itineraries")
@login_required
def itinerary_add():
    b = request.get_json(silent=True) or {}
    title, payload = str(b.get("title", "")).strip()[:120], b.get("payload")
    if not title or not isinstance(payload, dict):
        return _err("title and payload are required.")
    if len(json.dumps(payload)) > 200_000:
        return _err("This itinerary is too large to save.", 413)
    return jsonify({"id": db.add_itinerary(uid(), title, payload)}), 201


@bp.get("/api/me/itineraries/<int:iid>")
@login_required
def itinerary_get(iid):
    it = db.get_itinerary(uid(), iid)
    return jsonify(it) if it else _err("Itinerary not found.", 404)


@bp.delete("/api/me/itineraries/<int:iid>")
@login_required
def itinerary_delete(iid):
    return jsonify({"ok": True}) if db.delete_itinerary(uid(), iid) else _err("Itinerary not found.", 404)


# ---------- reviews ----------
def _clean_review(b):
    rating, text = b.get("rating"), str(b.get("text", "")).strip()
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        return None, None, "Rating must be a whole number from 1 to 5."
    if not 10 <= len(text) <= 1000:
        return None, None, "Please write 10 to 1000 characters."
    return rating, text, None


@bp.get("/api/reviews")
def reviews_get():
    key = _place_key(request.args.get("place"))
    if not key:
        return _err("Unknown place.", 404)
    out = db.reviews_for(key, uid())
    out.update({"place": key, "source": "TourismSense community reviews (registered users)",
                "note": None if out["count"] else "No reviews yet. Be the first to review this place."})
    return jsonify(out)


@bp.post("/api/reviews")
@login_required
def review_add():
    b = request.get_json(silent=True) or {}
    key = _place_key(b.get("place"))
    if not key:
        return _err("Unknown place.", 404)
    rating, text, bad = _clean_review(b)
    if bad:
        return _err(bad)
    if db.reviews_today(uid()) >= MAX_REVIEWS_PER_DAY:
        return _err("You have reached today's review limit. Please try again tomorrow.", 429)
    try:
        rid = db.add_review(uid(), key, rating, text)
    except sqlite3.IntegrityError:
        return _err("You have already reviewed this place. You can edit or delete your review.", 409)
    return jsonify({"id": rid}), 201


@bp.put("/api/reviews/<int:rid>")
@login_required
def review_edit(rid):
    rating, text, bad = _clean_review(request.get_json(silent=True) or {})
    if bad:
        return _err(bad)
    return jsonify({"ok": True}) if db.update_review(uid(), rid, rating, text) else _err("Review not found.", 404)


@bp.delete("/api/reviews/<int:rid>")
@login_required
def review_delete(rid):
    return jsonify({"ok": True}) if db.delete_review(uid(), rid) else _err("Review not found.", 404)
