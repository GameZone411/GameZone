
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
