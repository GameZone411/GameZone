from flask import Flask, render_template, jsonify, request
import sqlite3
import time

app = Flask(__name__)
DB = "gamezone_web.db"

def connect():
    return sqlite3.connect(DB)

def setup():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY,
            coins INTEGER NOT NULL DEFAULT 1000,
            level INTEGER NOT NULL DEFAULT 1,
            last_time REAL NOT NULL
        )
        """)
        db.execute(
            "INSERT OR IGNORE INTO players (id, coins, level, last_time) VALUES (1, 1000, 1, ?)",
            (time.time(),)
        )

def get_player():
    with connect() as db:
        row = db.execute(
            "SELECT coins, level, last_time FROM players WHERE id=1"
        ).fetchone()

        coins, level, last_time = row
        now = time.time()
        income = level * 10
        earned = max(0, int((now - last_time) * income / 3600))
        coins += earned

        db.execute(
            "UPDATE players SET coins=?, last_time=? WHERE id=1",
            (coins, now)
        )
        return coins, level, income

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/api/state")
def state():
    coins, level, income = get_player()
    return jsonify(coins=coins, level=level, income=income,
                   upgrade_cost=level * 500)

@app.route("/api/upgrade", methods=["POST"])
def upgrade():
    coins, level, income = get_player()
    cost = level * 500

    if coins < cost:
        return jsonify(success=False, message="سکه کافی نیست"), 400

    with connect() as db:
        db.execute(
            "UPDATE players SET coins=coins-?, level=level+1 WHERE id=1",
            (cost,)
        )

    return jsonify(success=True)

if __name__ == "__main__":
    setup()
    app.run(host="0.0.0.0", port=5000, debug=False)
