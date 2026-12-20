import os
import time
import sqlite3
from flask import Flask, request, jsonify

app = Flask(__name__)import os
import time
import sqlite3
from flask import Flask, request, jsonify

app = Flask(__name__)

DB_PATH = os.environ.get("DB_PATH", "db.sqlite3")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")  # обязательно задать в Render -> Environment


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            first_seen INTEGER,
            last_seen INTEGER,
            banned INTEGER DEFAULT 0,
            banned_until INTEGER,
            ban_reason TEXT
        )"""
    )
    # на случай апгрейда базы, созданной более старой версией приложения
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    if "banned_until" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN banned_until INTEGER")
    if "ban_reason" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN ban_reason TEXT")
    return conn


def is_admin(token):
    return bool(ADMIN_TOKEN) and token == ADMIN_TOKEN


def effective_ban(banned, banned_until, now):
    """Бан считается активным, если banned=1 и (бессрочно, либо срок ещё не истёк)."""
    if not banned:
        return False
    if banned_until is None:
        return True
    return int(banned_until) > now


@app.route("/")
def index():
    return jsonify({"ok": True, "service": "richfrognft-license"})


@app.route("/debug/routes")
def debug_routes():
    return jsonify(sorted(str(rule) for rule in app.url_map.iter_rules()))


@app.route("/ping")
def ping():
    return "pong"


@app.route("/api/checkin", methods=["POST"])
def checkin():
    data = request.get_json(force=True, silent=True) or {}
    uid = str(data.get("user_id", "")).strip()
    if not uid:
        return jsonify({"error": "user_id required"}), 400
    now = int(time.time())
    conn = db()
    row = conn.execute(
        "SELECT banned, banned_until, ban_reason FROM users WHERE user_id=?", (uid,)
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO users (user_id, first_seen, last_seen, banned) VALUES (?,?,?,0)",
            (uid, now, now),
        )
        conn.commit()
        conn.close()
        return jsonify({"banned": False, "reason": None})

    banned, banned_until, ban_reason = row
    active = effective_ban(banned, banned_until, now)
    if banned and not active:
        # срок истёк — автоматически снимаем бан
        conn.execute(
            "UPDATE users SET last_seen=?, banned=0, banned_until=NULL, ban_reason=NULL WHERE user_id=?",
            (now, uid),
        )
    else:
        conn.execute("UPDATE users SET last_seen=? WHERE user_id=?", (now, uid))
    conn.commit()
    conn.close()
    return jsonify({"banned": bool(active), "reason": ban_reason if active else None})


@app.route("/api/users", methods=["GET"])
def list_users():
    if not is_admin(request.args.get("token", "")):
        return jsonify({"error": "forbidden"}), 403
    now = int(time.time())
    conn = db()
    rows = conn.execute(
        "SELECT user_id, first_seen, last_seen, banned, banned_until, ban_reason FROM users ORDER BY last_seen DESC"
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        user_id, first_seen, last_seen, banned, banned_until, ban_reason = r
        active = effective_ban(banned, banned_until, now)
        result.append({
            "user_id": user_id,
            "first_seen": first_seen,
            "last_seen": last_seen,
            "banned": bool(active),
            "banned_until": banned_until,
            "ban_reason": ban_reason if active else None,
        })
    return jsonify(result)


@app.route("/api/ban", methods=["POST"])
def set_ban():
    data = request.get_json(force=True, silent=True) or {}
    if not is_admin(data.get("token", "")):
        return jsonify({"error": "forbidden"}), 403
    uid = str(data.get("user_id", "")).strip()
    if not uid:
        return jsonify({"error": "user_id required"}), 400
    banned = bool(data.get("banned", True))
    conn = db()
    if banned:
        duration_minutes = data.get("duration_minutes")
        banned_until = None
        if duration_minutes is not None:
            try:
                duration_minutes = int(duration_minutes)
                if duration_minutes > 0:
                    banned_until = int(time.time()) + duration_minutes * 60
            except (TypeError, ValueError):
                banned_until = None
        reason = data.get("reason")
        reason = str(reason).strip()[:300] if reason else None
        conn.execute(
            "UPDATE users SET banned=1, banned_until=?, ban_reason=? WHERE user_id=?",
            (banned_until, reason, uid),
        )
    else:
        conn.execute(
            "UPDATE users SET banned=0, banned_until=NULL, ban_reason=NULL WHERE user_id=?",
            (uid,),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))


DB_PATH = os.environ.get("DB_PATH", "db.sqlite3")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")  # обязательно задать в Render -> Environment


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            first_seen INTEGER,
            last_seen INTEGER,
            banned INTEGER DEFAULT 0
        )"""
    )
    return conn


def is_admin(token):
    return bool(ADMIN_TOKEN) and token == ADMIN_TOKEN


@app.route("/")
def index():
    return jsonify({"ok": True, "service": "richfrognft-license"})


@app.route("/debug/routes")
def debug_routes():
    return jsonify(sorted(str(rule) for rule in app.url_map.iter_rules()))


@app.route("/api/checkin", methods=["POST"])
def checkin():
    data = request.get_json(force=True, silent=True) or {}
    uid = str(data.get("user_id", "")).strip()
    if not uid:
        return jsonify({"error": "user_id required"}), 400
    now = int(time.time())
    conn = db()
    row = conn.execute("SELECT banned FROM users WHERE user_id=?", (uid,)).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO users (user_id, first_seen, last_seen, banned) VALUES (?,?,?,0)",
            (uid, now, now),
        )
        banned = False
    else:
        conn.execute("UPDATE users SET last_seen=? WHERE user_id=?", (now, uid))
        banned = bool(row[0])
    conn.commit()
    conn.close()
    return jsonify({"banned": banned})


@app.route("/api/users", methods=["GET"])
def list_users():
    if not is_admin(request.args.get("token", "")):
        return jsonify({"error": "forbidden"}), 403
    conn = db()
    rows = conn.execute(
        "SELECT user_id, first_seen, last_seen, banned FROM users ORDER BY last_seen DESC"
    ).fetchall()
    conn.close()
    return jsonify(
        [
            {"user_id": r[0], "first_seen": r[1], "last_seen": r[2], "banned": bool(r[3])}
            for r in rows
        ]
    )


@app.route("/api/ban", methods=["POST"])
def set_ban():
    data = request.get_json(force=True, silent=True) or {}
    if not is_admin(data.get("token", "")):
        return jsonify({"error": "forbidden"}), 403
    uid = str(data.get("user_id", "")).strip()
    if not uid:
        return jsonify({"error": "user_id required"}), 400
    banned = bool(data.get("banned", True))
    conn = db()
    conn.execute("UPDATE users SET banned=? WHERE user_id=?", (1 if banned else 0, uid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
