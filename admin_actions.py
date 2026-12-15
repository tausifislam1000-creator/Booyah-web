"""Admin actions for the separate admin website.

Each function returns (tab, ok_message, error_message). The admin route redirects
back to the single admin page with the matching tab.
"""
from datetime import datetime

import db


def handle_action(conn, form):
    action = form.get("action", "")

    if action == "create_tournament":
        game = form.get("game", "").strip()
        name = form.get("name", "").strip()
        subtitle = form.get("subtitle", "").strip()
        prize = form.get("prize", "").strip()
        if game not in ("br", "cs") or len(name) < 3:
            return "tournaments", None, "Enter a valid game and tournament name."
        tid = db.execute(
            conn,
            "INSERT INTO tournaments(game, name, subtitle, prize, created_at) VALUES(?,?,?,?,?)",
            (game, name, subtitle, prize, db.now()),
        )
        if game == "br":
            specs = [
                ("solo", "BR Solo", "", "solo", 1, 50, 20, "Single player elimination."),
                ("duo", "BR Duo", "", "duo", 3, 80, 15, "2 main players + 1 backup."),
                ("squad", "BR Squad", "", "squad", 5, 120, 12, "4 main players + 1 backup."),
                ("free", "BR Free Match", "", "free", 1, 0, 30, "Practice match, no entry fee."),
            ]
        else:
            specs = [
                ("esports_solo", "CS Esports Solo", "esports", "solo", 1, 50, 20, "CS Esports mode • solo."),
                ("esports_duo", "CS Esports Duo", "esports", "duo", 3, 80, 15, "CS Esports mode • 2 main + 1 backup."),
                ("esports_squad", "CS Esports Squad", "esports", "squad", 5, 120, 12, "CS Esports mode • 4 main + 1 backup."),
                ("headshot_solo", "CS Headshot Solo", "headshot", "solo", 1, 50, 20, "Headshot mode • solo."),
                ("headshot_duo", "CS Headshot Duo", "headshot", "duo", 3, 80, 15, "Headshot mode • 2 main + 1 backup."),
                ("headshot_squad", "CS Headshot Squad", "headshot", "squad", 5, 120, 12, "Headshot mode • 4 main + 1 backup."),
            ]
        for code, sname, mode, typ, count, fee, cap, desc in specs:
            db.execute(
                conn,
                "INSERT INTO sectors(tournament_id, code, name, mode, type, player_count, fee, capacity, description) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (tid, code, sname, mode, typ, count, fee, cap, desc),
            )
        return "tournaments", f"Tournament created: {name}. Add matches sector by sector.", None

    if action == "add_match":
        tid = int(form.get("tournament_id", "0") or 0)
        sector_id = int(form.get("sector_id", "0") or 0)
        sector = db.one(
            conn,
            "SELECT * FROM sectors WHERE id = ? AND tournament_id = ?",
            (sector_id, tid),
        )
        if not sector:
            return "tournaments", None, "Choose a valid sector in this tournament."
        try:
            start = datetime.fromisoformat(form.get("start", ""))
            end = datetime.fromisoformat(form.get("end", ""))
            start_epoch = int(start.timestamp())
            end_epoch = int(end.timestamp())
        except ValueError:
            return "tournaments", None, "Invalid date/time format."
        if end_epoch <= start_epoch:
            return "tournaments", None, "End time must be after start time."
        name = form.get("name", "").strip() or f"Match {sector['type']}"
        map_name = form.get("map", "").strip() or "Unknown"
        db.execute(
            conn,
            "INSERT INTO matches(sector_id, name, map, start_epoch, end_epoch, room_id, room_pass, created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (sector_id, name, map_name, start_epoch, end_epoch,
             form.get("room_id", "").strip(), form.get("room_pass", "").strip(), db.now()),
        )
        return "tournaments", "Match created. Add results when it finishes.", None

    if action == "update_sector":
        sid = int(form.get("sector_id", "0") or 0)
        sector = db.one(conn, "SELECT * FROM sectors WHERE id = ?", (sid,))
        if not sector:
            return "tournaments", None, "Sector not found."
        try:
            fee = max(0, int(form.get("fee", "0")))
            capacity = max(1, int(form.get("capacity", "1")))
        except ValueError:
            fee, capacity = sector["fee"], sector["capacity"]
        desc = form.get("description", "").strip()[:120]
        db.execute(
            conn,
            "UPDATE sectors SET fee=?, capacity=?, description=? WHERE id=?",
            (fee, capacity, desc, sid),
        )
        return "tournaments", "Sector updated.", None

    if action == "save_results":
        mid = int(form.get("match_id", "0") or 0)
        match = db.one(conn, "SELECT * FROM matches WHERE id = ?", (mid,))
        if not match:
            return "results", None, "Match not found."
        sector = db.one(conn, "SELECT * FROM sectors WHERE id = ?", (match["sector_id"],))
        entries = db.q(
            conn,
            "SELECT id FROM entries WHERE sector_id = ? AND status = 'joined'",
            (sector["id"],),
        )
        placement_points = {
            r["placement"]: r["points"]
            for r in db.q(conn, "SELECT placement, points FROM placement_points ORDER BY placement")
        }
        saved_any = False
        for en in entries:
            raw_p = form.get(f"placement_{en['id']}", "")
            raw_k = form.get(f"kills_{en['id']}", "")
            raw_b = form.get(f"booyah_{en['id']}", "")
            try:
                placement = int(raw_p) if raw_p not in ("", None) else 0
            except ValueError:
                placement = 0
            try:
                kills = int(raw_k) if raw_k not in ("", None) else 0
            except ValueError:
                kills = 0
            try:
                booyah = int(raw_b) if raw_b not in ("", None) else 0
            except ValueError:
                booyah = 0
            placement = max(0, min(80, placement))
            kills = max(0, kills)
            booyah = max(0, booyah)
            if placement <= 0 and kills <= 0 and booyah <= 0:
                db.execute(conn, "DELETE FROM results WHERE match_id = ? AND entry_id = ?", (mid, en["id"]))
                continue
            points = placement_points.get(placement, 0) + kills
            db.execute(
                conn,
                "INSERT INTO results(match_id, entry_id, placement, kills, booyah, points) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(match_id, entry_id) DO UPDATE SET "
                "placement=excluded.placement, kills=excluded.kills, booyah=excluded.booyah, points=excluded.points",
                (mid, en["id"], placement, kills, booyah, points),
            )
            saved_any = True
        return (
            "results",
            "Results saved and points calculated." if saved_any else "No results entered.",
            None,
        )

    if action in ("approve_topup", "reject_topup"):
        tid = int(form.get("topup_id", "0") or 0)
        topup = db.one(
            conn,
            "SELECT tp.*, u.username FROM topups tp JOIN users u ON u.id = tp.user_id WHERE tp.id = ?",
            (tid,),
        )
        if not topup:
            return "topups", None, "Top-up request not found."
        if topup["status"] != "pending":
            return "topups", None, "This request was already processed."
        if action == "approve_topup":
            db.execute(conn, "UPDATE users SET balance = balance + ? WHERE id = ?", (topup["amount"], topup["user_id"]))
            db.execute(
                conn,
                "UPDATE topups SET status='approved', decided_at=?, admin_note='Approved by admin' WHERE id=?",
                (db.now(), tid),
            )
            return "topups", f"Approved Tk {topup['amount']} for {topup['username']}.", None
        db.execute(
            conn,
            "UPDATE topups SET status='rejected', decided_at=?, admin_note='Rejected by admin' WHERE id=?",
            (db.now(), tid),
        )
        return "topups", None, f"Rejected Tk {topup['amount']} request."

    if action in ("ban_user", "unban_user"):
        uid = int(form.get("user_id", "0") or 0)
        if action == "ban_user":
            db.execute(conn, "UPDATE users SET is_banned=1 WHERE id=?", (uid,))
            return "users", "User banned.", None
        db.execute(conn, "UPDATE users SET is_banned=0 WHERE id=?", (uid,))
        return "users", "User unbanned.", None

    if action == "update_reveal":
        try:
            minutes = max(0, min(120, int(form.get("minutes", "10"))))
        except ValueError:
            minutes = 10
        db.set_setting(conn, "reveal_minutes", str(minutes))
        return "settings", "Room reveal setting saved.", None

    return "overview", None, "Unknown action."