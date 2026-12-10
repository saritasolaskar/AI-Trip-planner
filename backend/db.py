
"""SQLite storage for accounts, roles, saved destinations/itineraries,
reviews and live-crowd readings."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .config import DATA_DIR

DB_PATH = DATA_DIR / "tourismsense.db"


# =========================================================
# DATABASE SCHEMA
# =========================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_destinations(
    user_id INTEGER NOT NULL,
    dest_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(user_id, dest_id)
);

CREATE TABLE IF NOT EXISTS saved_places(
    user_id INTEGER NOT NULL,
    place_key TEXT NOT NULL,
    name TEXT,
    category TEXT,
    dest_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY(user_id, place_key)
);

CREATE TABLE IF NOT EXISTS itineraries(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    place_key TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, place_key)
);

CREATE TABLE IF NOT EXISTS live_crowd(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    place_key TEXT NOT NULL,
    level TEXT NOT NULL,
    count INTEGER,
    source TEXT NOT NULL,
    measured_at TEXT NOT NULL
);



CREATE TABLE IF NOT EXISTS hidden_gems(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    place_name TEXT NOT NULL,
    address TEXT NOT NULL,
    map_link TEXT,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    why_visit TEXT NOT NULL,
    photos TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_hidden_gems_created
ON hidden_gems(created_at);


CREATE INDEX IF NOT EXISTS idx_live_place
ON live_crowd(place_key, measured_at);

CREATE INDEX IF NOT EXISTS idx_reviews_place
ON reviews(place_key);
"""


# =========================================================
# COMMON DATABASE FUNCTIONS
# =========================================================

def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def conn():
    DATA_DIR.mkdir(exist_ok=True)

    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row

    try:
        yield c
        c.commit()
    finally:
        c.close()


# =========================================================
# DATABASE INITIALIZATION AND MIGRATION
# =========================================================

def init():
    with conn() as c:
        c.executescript(SCHEMA)

        # Check whether the existing users table already has a role column.
        columns = {
            row["name"]
            for row in c.execute("PRAGMA table_info(users)").fetchall()
        }

        # Add the role column to older databases without deleting users.
        if "role" not in columns:
            c.execute("""
                ALTER TABLE users
                ADD COLUMN role TEXT NOT NULL DEFAULT 'user'
            """)


# =========================================================
# USER ACCOUNT FUNCTIONS
# =========================================================

def create_user(email, name, password_hash):
    with conn() as c:
        cur = c.execute(
            """
            INSERT INTO users(
                email,
                name,
                password_hash,
                role,
                created_at
            )
            VALUES (?, ?, ?, 'user', ?)
            """,
            (email, name, password_hash, now_iso())
        )

        return cur.lastrowid


def user_by_email(email):
    with conn() as c:
        return c.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()


def user_by_id(uid):
    with conn() as c:
        return c.execute(
            """
            SELECT id, email, name, role, created_at
            FROM users
            WHERE id=?
            """,
            (uid,)
        ).fetchone()


# =========================================================
# ROLE MANAGEMENT
# =========================================================

def set_user_role(email, role):
    """
    Change a registered user's role.

    Allowed roles:
    - user
    - admin

    This function is intended for controlled administrative
    setup, not direct public registration.
    """

    if role not in ("user", "admin"):
        raise ValueError("Invalid role")

    with conn() as c:
        result = c.execute(
            """
            UPDATE users
            SET role=?
            WHERE email=?
            """,
            (role, email.strip().lower())
        )

        return result.rowcount > 0


# =========================================================
# SAVED DESTINATIONS
# =========================================================

def saved_overview(uid):
    with conn() as c:

        dests = [
            r["dest_id"]
            for r in c.execute(
                """
                SELECT dest_id
                FROM saved_destinations
                WHERE user_id=?
                ORDER BY created_at
                """,
                (uid,)
            )
        ]

        places = [
            dict(r)
            for r in c.execute(
                """
                SELECT place_key, name, category, dest_id
                FROM saved_places
                WHERE user_id=?
                ORDER BY created_at
                """,
                (uid,)
            )
        ]

        trips = [
            dict(r)
            for r in c.execute(
                """
                SELECT id, title, created_at
                FROM itineraries
                WHERE user_id=?
                ORDER BY id DESC
                """,
                (uid,)
            )
        ]

    return {
        "destinations": dests,
        "places": places,
        "itineraries": trips
    }


def set_saved_destination(uid, dest_id, on):
    with conn() as c:

        if on:
            c.execute(
                """
                INSERT OR IGNORE INTO saved_destinations
                VALUES (?, ?, ?)
                """,
                (uid, dest_id, now_iso())
            )

        else:
            c.execute(
                """
                DELETE FROM saved_destinations
                WHERE user_id=? AND dest_id=?
                """,
                (uid, dest_id)
            )


def set_saved_place(uid, key, name, category, dest_id, on):
    with conn() as c:

        if on:
            c.execute(
                """
                INSERT OR IGNORE INTO saved_places
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, key, name, category, dest_id, now_iso())
            )

        else:
            c.execute(
                """
                DELETE FROM saved_places
                WHERE user_id=? AND place_key=?
                """,
                (uid, key)
            )


# =========================================================
# SAVED ITINERARIES
# =========================================================

def add_itinerary(uid, title, payload):
    with conn() as c:
        return c.execute(
            """
            INSERT INTO itineraries(
                user_id,
                title,
                payload,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (uid, title, json.dumps(payload), now_iso())
        ).lastrowid


def get_itinerary(uid, iid):
    with conn() as c:
        r = c.execute(
            """
            SELECT *
            FROM itineraries
            WHERE id=? AND user_id=?
            """,
            (iid, uid)
        ).fetchone()

    if not r:
        return None

    return {
        "id": r["id"],
        "title": r["title"],
        "created_at": r["created_at"],
        "payload": json.loads(r["payload"])
    }


def delete_itinerary(uid, iid):
    with conn() as c:
        return c.execute(
            """
            DELETE FROM itineraries
            WHERE id=? AND user_id=?
            """,
            (iid, uid)
        ).rowcount


# =========================================================
# REVIEWS
# =========================================================

def reviews_for(place_key, uid=None):
    with conn() as c:
        rows = c.execute(
            """
            SELECT
                r.id,
                r.rating,
                r.text,
                r.created_at,
                r.user_id,
                u.name
            FROM reviews r
            JOIN users u ON u.id = r.user_id
            WHERE r.place_key=?
            ORDER BY r.id DESC
            LIMIT 100
            """,
            (place_key,)
        ).fetchall()

    out = [
        {
            "id": r["id"],
            "rating": r["rating"],
            "text": r["text"],
            "created_at": r["created_at"],
            "author": r["name"].split()[0],
            "mine": uid is not None and r["user_id"] == uid
        }
        for r in rows
    ]

    avg = (
        round(sum(r["rating"] for r in out) / len(out), 1)
        if out else None
    )

    return {
        "count": len(out),
        "average": avg,
        "reviews": out
    }


def add_review(uid, place_key, rating, text):
    """Raises sqlite3.IntegrityError if the user already reviewed this place."""

    with conn() as c:
        return c.execute(
            """
            INSERT INTO reviews(
                user_id,
                place_key,
                rating,
                text,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (uid, place_key, rating, text, now_iso())
        ).lastrowid


def update_review(uid, rid, rating, text):
    with conn() as c:
        return c.execute(
            """
            UPDATE reviews
            SET rating=?, text=?
            WHERE id=? AND user_id=?
            """,
            (rating, text, rid, uid)
        ).rowcount


def delete_review(uid, rid):
    with conn() as c:
        return c.execute(
            """
            DELETE FROM reviews
            WHERE id=? AND user_id=?
            """,
            (rid, uid)
        ).rowcount


def reviews_today(uid):
    since = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    with conn() as c:
        return c.execute(
            """
            SELECT COUNT(*) n
            FROM reviews
            WHERE user_id=? AND created_at>=?
            """,
            (uid, since)
        ).fetchone()["n"]


# =========================================================
# LIVE CROWD DATA
# =========================================================

def add_live_crowd(place_key, level, count, source, measured_at):
    with conn() as c:
        return c.execute(
            """
            INSERT INTO live_crowd(
                place_key,
                level,
                count,
                source,
                measured_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (place_key, level, count, source, measured_at)
        ).lastrowid


def latest_live_crowd(place_key, max_age_min):
    with conn() as c:
        r = c.execute(
            """
            SELECT level, count, source, measured_at
            FROM live_crowd
            WHERE place_key=?
            ORDER BY measured_at DESC
            LIMIT 1
            """,
            (place_key,)
        ).fetchone()

    if not r:
        return None

    try:
        age = (
            datetime.now(timezone.utc)
            - datetime.strptime(
                r["measured_at"],
                "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
        )

    except ValueError:
        return None

    if age > timedelta(minutes=max_age_min):
        return None

    return {
        "level": r["level"],
        "count": r["count"],
        "source": r["source"],
        "measured_at": r["measured_at"],
        "age_minutes": round(age.total_seconds() / 60)
    }

# =========================================================
# ADMIN DASHBOARD QUERIES
# =========================================================

def admin_overview(destination_count=0):
    """Counts used by the administrator dashboard."""

    with conn() as c:
        users = c.execute(
            "SELECT COUNT(*) AS total FROM users"
        ).fetchone()["total"]

        admins = c.execute(
            "SELECT COUNT(*) AS total FROM users WHERE role='admin'"
        ).fetchone()["total"]

        trips = c.execute(
            "SELECT COUNT(*) AS total FROM itineraries"
        ).fetchone()["total"]

        reviews = c.execute(
            "SELECT COUNT(*) AS total FROM reviews"
        ).fetchone()["total"]

    return {
        "total_users": users,
        "total_admins": admins,
        "total_tourists": users - admins,
        "total_destinations": destination_count,
        "total_trips_saved": trips,
        "total_reviews": reviews
    }


def admin_user_list():
    """Return safe user details. Never return password hashes."""

    with conn() as c:
        rows = c.execute(
            """
            SELECT id, name, email, role, created_at
            FROM users
            ORDER BY id DESC
            LIMIT 500
            """
        ).fetchall()

    return [dict(row) for row in rows]
