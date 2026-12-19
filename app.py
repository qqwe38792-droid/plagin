import os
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
