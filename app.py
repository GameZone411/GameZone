
import os
import sqlite3
import time
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

DB = os.environ.get("DATABASE_PATH", "gamezone_web.db")

BUILDINGS = {
    "shop": {"name": "فروشگاه", "cost": 500, "income": 10},
    "cafe": {"name": "کافه", "cost": 1500, "income": 35},
    "market": {"name": "مرکز خرید", "cost": 5000, "income": 120},
    "hotel": {"name": "هتل", "cost": 15000, "income": 400},
    "tower": {"name": "برج تجاری", "cost": 50000, "income": 1500}
}


def connect():
    db = sqlite3.connect(DB, timeout=20)
    db.row_factory = sqlite3.Row
    return db


def setup():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY,
            coins INTEGER NOT NULL DEFAULT 1000,
            level INTEGER NOT NULL DEFAULT 1,
            last_time REAL NOT NULL,
            land INTEGER NOT NULL DEFAULT 2
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS buildings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL,
            building_type TEXT NOT NULL,
            level INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            description TEXT,
            created_at REAL NOT NULL
        )
        """)

        columns = [
            row["name"] for row in
            db.execute("PRAGMA table_info(players)").fetchall()
        ]

        if "land" not in columns:
            db.execute(
                "ALTER TABLE players ADD COLUMN land INTEGER DEFAULT 2"
            )

        db.execute("""
        INSERT OR IGNORE INTO players
        (id, coins, level, last_time, land)
        VALUES (1, 1000, 1, ?, 2)
        """, (time.time(),))

        count = db.execute(
            "SELECT COUNT(*) AS n FROM buildings WHERE player_id=1"
        ).fetchone()["n"]

        if count == 0:
            db.execute("""
            INSERT INTO buildings
            (player_id, building_type, level, created_at)
            VALUES (1, 'shop', 1, ?)
            """, (time.time(),))


def get_income(db, player_id):
    rows = db.execute("""
        SELECT building_type, level
        FROM buildings WHERE player_id=?
    """, (player_id,)).fetchall()

    total = 0
    for row in rows:
        item = BUILDINGS.get(row["building_type"])
        if item:
            total += item["income"] * row["level"]

    return total


def update_progress(db, player_id):
    player = db.execute(
        "SELECT * FROM players WHERE id=?", (player_id,)
    ).fetchone()

    if not player:
        return

    now = time.time()
    income = get_income(db, player_id)
    elapsed = max(0, now - player["last_time"])
    earned = int(elapsed * income / 3600)

    if earned > 0:
        db.execute("""
            UPDATE players
            SET coins=coins+?, last_time=?
            WHERE id=?
        """, (earned, now, player_id))
    else:
        db.execute(
            "UPDATE players SET last_time=? WHERE id=?",
            (now, player_id)
        )


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify(status="ok", game="GameZone")


@app.route("/api/state")
def state():
    player_id = 1

    with connect() as db:
        update_progress(db, player_id)

        player = db.execute(
            "SELECT * FROM players WHERE id=?", (player_id,)
        ).fetchone()

        income = get_income(db, player_id)

        buildings = db.execute("""
            SELECT building_type, level
            FROM buildings WHERE player_id=?
        """, (player_id,)).fetchall()

        building_list = []
        for b in buildings:
            item = BUILDINGS[b["building_type"]]
            building_list.append({
                "type": b["building_type"],
                "name": item["name"],
                "level": b["level"],
                "income": item["income"] * b["level"]
            })

        cost = player["level"] * 500

        return jsonify(
            coins=player["coins"],
            level=player["level"],
            income=income,
            upgrade_cost=cost,
            land=player["land"],
            buildings=building_list
        )


@app.route("/api/upgrade", methods=["POST"])
def upgrade():
    player_id = 1

    with connect() as db:
        update_progress(db, player_id)

        player = db.execute(
            "SELECT * FROM players WHERE id=?", (player_id,)
        ).fetchone()

        cost = player["level"] * 500

        if player["coins"] < cost:
            return jsonify(
                success=False,
                message="سکه کافی نیست"
            ), 400

        db.execute("""
            UPDATE players
            SET coins=coins-?, level=level+1
            WHERE id=?
        """, (cost, player_id))

        db.execute("""
            UPDATE buildings
            SET level=level+1
            WHERE player_id=? AND building_type='shop'
        """, (player_id,))

        db.execute("""
            INSERT INTO transactions
            (player_id, amount, description, created_at)
            VALUES (?, ?, ?, ?)
        """, (player_id, -cost, "ارتقای فروشگاه", time.time()))

    return jsonify(success=True, message="ارتقا انجام شد")


@app.route("/api/build", methods=["POST"])
def build():
    player_id = 1
    data = request.get_json(silent=True) or {}
    building_type = data.get("type", "")

    if building_type not in BUILDINGS:
        return jsonify(success=False, message="ساختمان نامعتبر است"), 400

    item = BUILDINGS[building_type]

    with connect() as db:
        update_progress(db, player_id)

        player = db.execute(
            "SELECT * FROM players WHERE id=?", (player_id,)
        ).fetchone()

        count = db.execute(
            "SELECT COUNT(*) AS n FROM buildings WHERE player_id=?",
            (player_id,)
        ).fetchone()["n"]

        if count >= player["land"]:
            return jsonify(
                success=False,
                message="زمین کافی نداری؛ ابتدا زمین بخر"
            ), 400

        if player["coins"] < item["cost"]:
            return jsonify(
                success=False,
                message="سکه کافی نیست"
            ), 400

        db.execute(
            "UPDATE players SET coins=coins-? WHERE id=?",
            (item["cost"], player_id)
        )

        db.execute("""
            INSERT INTO buildings
            (player_id, building_type, level, created_at)
            VALUES (?, ?, 1, ?)
        """, (player_id, building_type, time.time()))

        db.execute("""
            INSERT INTO transactions
            (player_id, amount, description, created_at)
            VALUES (?, ?, ?, ?)
        """, (player_id, -item["cost"], "ساخت " + item["name"], time.time()))

    return jsonify(success=True, message="ساختمان ساخته شد")


@app.route("/api/expand", methods=["POST"])
def expand():
    player_id = 1

    with connect() as db:
        update_progress(db, player_id)

        player = db.execute(
            "SELECT * FROM players WHERE id=?", (player_id,)
        ).fetchone()

        cost = player["land"] * 2000

        if player["coins"] < cost:
            return jsonify(
                success=False,
                message="سکه کافی نیست"
            ), 400

        db.execute("""
            UPDATE players
            SET coins=coins-?, land=land+1
            WHERE id=?
        """, (cost, player_id))

    return jsonify(success=True, message="زمین جدید خریداری شد")


@app.route("/api/leaderboard")
def leaderboard():
    with connect() as db:
        rows = db.execute("""
            SELECT id, coins, level
            FROM players
            ORDER BY coins DESC
            LIMIT 20
        """).fetchall()

        return jsonify([
            {
                "player": "بازیکن " + str(row["id"]),
                "coins": row["coins"],
                "level": row["level"]
            }
            for row in rows
        ])


setup()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)



