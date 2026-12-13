
import os
import sqlite3
import time
import uuid
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

DB = os.environ.get("DATABASE_PATH", "gamezone_web.db")


def connect():
    db = sqlite3.connect(DB, timeout=20)
    db.row_factory = sqlite3.Row
    return db


def setup():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS players (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT 'بازیکن',
            coins INTEGER NOT NULL DEFAULT 1000,
            level INTEGER NOT NULL DEFAULT 1,
            plots INTEGER NOT NULL DEFAULT 1,
            last_time REAL NOT NULL
        )
        """)
        db.execute("""
        CREATE TABLE IF NOT EXISTS buildings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            level INTEGER NOT NULL DEFAULT 1
        )
        """)
        db.execute("""
        CREATE INDEX IF NOT EXISTS idx_buildings_player
        ON buildings(player_id)
        """)


def get_player(player_id):
    with connect() as db:
        return db.execute(
            "SELECT * FROM players WHERE id=?",
            (player_id,)
        ).fetchone()


def create_player(player_id, name="بازیکن"):
    with connect() as db:
        db.execute("""
        INSERT OR IGNORE INTO players
        (id, name, coins, level, plots, last_time)
        VALUES (?, ?, 1000, 1, 1, ?)
        """, (player_id, name[:30], time.time()))

        db.execute("""
        INSERT INTO buildings (player_id, kind, level)
        SELECT ?, 'shop', 1
        WHERE NOT EXISTS (
            SELECT 1 FROM buildings WHERE player_id=?
        )
        """, (player_id, player_id))


def calculate_income(player_id):
    with connect() as db:
        rows = db.execute(
            "SELECT kind, level FROM buildings WHERE player_id=?",
            (player_id,)
        ).fetchall()

    rates = {
        "shop": 10,
        "restaurant": 25,
        "factory": 60,
        "hotel": 100
    }

    return sum(
        rates.get(row["kind"], 10) * row["level"]
        for row in rows
    )


def update_income(player_id):
    with connect() as db:
        player = db.execute(
            "SELECT * FROM players WHERE id=?",
            (player_id,)
        ).fetchone()

        if not player:
            return

        now = time.time()
        income = calculate_income(player_id)
        elapsed = max(0, now - player["last_time"])
        earned = int(elapsed * income / 3600)

        db.execute("""
        UPDATE players
        SET coins=coins+?, last_time=?
        WHERE id=?
        """, (earned, now, player_id))


@app.route("/")
def home():
    setup()
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify(status="ok", game="GameZone")


@app.route("/api/start", methods=["POST"])
def start():
    setup()
    data = request.get_json(silent=True) or {}

    player_id = str(data.get("player_id", ""))[:80]
    name = str(data.get("name", "بازیکن"))[:30]

    if not player_id:
        player_id = str(uuid.uuid4())

    create_player(player_id, name)
    update_income(player_id)

    return jsonify(
        success=True,
        player_id=player_id
    )


@app.route("/api/state/<player_id>")
def state(player_id):
    update_income(player_id)
    player = get_player(player_id)

    if not player:
        return jsonify(success=False, message="بازیکن پیدا نشد"), 404

    with connect() as db:
        buildings = db.execute("""
        SELECT kind, level FROM buildings
        WHERE player_id=?
        """, (player_id,)).fetchall()

    income = calculate_income(player_id)

    return jsonify(
        success=True,
        name=player["name"],
        coins=player["coins"],
        level=player["level"],
        plots=player["plots"],
        income=income,
        upgrade_cost=player["level"] * 500,
        expand_cost=player["plots"] * 1000,
        buildings=[
            {"kind": b["kind"], "level": b["level"]}
            for b in buildings
        ]
    )


@app.route("/api/upgrade", methods=["POST"])
def upgrade():
    data = request.get_json(silent=True) or {}
    player_id = str(data.get("player_id", ""))[:80]

    update_income(player_id)
    player = get_player(player_id)

    if not player:
        return jsonify(success=False, message="بازیکن پیدا نشد"), 404

    cost = player["level"] * 500

    if player["coins"] < cost:
        return jsonify(
            success=False,
            message="سکه کافی نیست"
        ), 400

    with connect() as db:
        db.execute("""
        UPDATE players
        SET coins=coins-?, level=level+1
        WHERE id=?
        """, (cost, player_id))

        db.execute("""
        UPDATE buildings SET level=level+1
        WHERE player_id=? AND kind='shop'
        """, (player_id,))

    return jsonify(success=True, message="فروشگاه ارتقا یافت!")


@app.route("/api/expand", methods=["POST"])
def expand():
    data = request.get_json(silent=True) or {}
    player_id = str(data.get("player_id", ""))[:80]

    update_income(player_id)
    player = get_player(player_id)

    if not player:
        return jsonify(success=False, message="بازیکن پیدا نشد"), 404

    cost = player["plots"] * 1000

    if player["coins"] < cost:
        return jsonify(
            success=False,
            message="سکه کافی نیست"
        ), 400

    with connect() as db:
        db.execute("""
        UPDATE players
        SET coins=coins-?, plots=plots+1
        WHERE id=?
        """, (cost, player_id))

    return jsonify(success=True, message="زمین جدید خریداری شد!")


@app.route("/api/build", methods=["POST"])
def build():
    data = request.get_json(silent=True) or {}
    player_id = str(data.get("player_id", ""))[:80]
    kind = str(data.get("kind", ""))

    costs = {
        "shop": 500,
        "restaurant": 1500,
        "factory": 4000,
        "hotel": 8000
    }

    if kind not in costs:
        return jsonify(success=False, message="ساختمان نامعتبر است"), 400

    update_income(player_id)
    player = get_player(player_id)

    if not player:
        return jsonify(success=False, message="بازیکن پیدا نشد"), 404

    with connect() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM buildings WHERE player_id=?",
            (player_id,)
        ).fetchone()[0]

        if count >= player["plots"]:
            return jsonify(
                success=False,
                message="ابتدا زمین جدید بخرید"
            ), 400

        if player["coins"] < costs[kind]:
            return jsonify(
                success=False,
                message="سکه کافی نیست"
            ), 400

        db.execute(
            "UPDATE players SET coins=coins-? WHERE id=?",
            (costs[kind], player_id)
        )

        db.execute("""
        INSERT INTO buildings (player_id, kind, level)
        VALUES (?, ?, 1)
        """, (player_id, kind))

    return jsonify(success=True, message="ساختمان ساخته شد!")


@app.route("/api/leaderboard")
def leaderboard():
    with connect() as db:
        rows = db.execute("""
        SELECT name, coins, level
        FROM players
        ORDER BY coins DESC
        LIMIT 20
        """).fetchall()

    return jsonify([
        {
            "name": row["name"],
            "coins": row["coins"],
            "level": row["level"]
        }
        for row in rows
    ])


setup()


