"""Shared HTML helpers and layout for the player-facing site."""
import html
import json
from datetime import datetime

import db
from rules import RULES_HTML

STATUS_META = {
    "upcoming": ("🕒", "Waiting for players", "wait"),
    "running": ("🔴", "Running", "live"),
    "ended": ("🏁", "Ended", "ended"),
}


def e(value):
    return html.escape("" if value is None else str(value), quote=True)


def money(amount):
    return f"Tk {int(amount):,}"


def fmt_time(ts):
    return datetime.fromtimestamp(int(ts)).strftime("%d %b %Y, %I:%M %p")


def fmt_short(ts):
    return datetime.fromtimestamp(int(ts)).strftime("%d %b, %I:%M %p")


def match_status(match, now):
    override = (match["status_override"] or "").strip()
    if override in ("upcoming", "running", "ended"):
        return override
    if int(match["end_epoch"]) <= now:
        return "ended"
    if int(match["start_epoch"]) <= now:
        return "running"
    return "upcoming"


def sector_status(sector, matches, now):
    if not matches:
        return "upcoming"
    statuses = [match_status(m, now) for m in matches]
    if "running" in statuses:
        return "running"
    if all(s == "ended" for s in statuses):
        return "ended"
    return "upcoming"


def tournament_status(tournament, sectors, matches_by_sector, now):
    if not sectors:
        return "upcoming"
    statuses = [sector_status(s, matches_by_sector.get(s["id"], []), now) for s in sectors]
    if "running" in statuses:
        return "running"
    if statuses and all(s == "ended" for s in statuses):
        return "ended"
    return "upcoming"


def badge(status, extra=""):
    icon, label, css = STATUS_META.get(status, STATUS_META["upcoming"])
    return f'<span class="badge {css} {extra}">{icon} {e(label)}</span>'


def mode_badge(mode):
    if mode == "esports":
        return '<span class="badge cs">🎮 E-SPORTS</span>'
    if mode == "headshot":
        return '<span class="badge head">🎯 HEADSHOT</span>'
    return '<span class="badge ff">🔥 FREE FIRE</span>'


def type_badge(sector):
    labels = {"solo": "Solo", "duo": "Duo", "squad": "Squad", "free": "Free"}
    return f'<span class="tag">{labels.get(sector["type"], sector["type"])}</span>'


def players_json(entry):
    try:
        return json.loads(entry["players_json"])
    except Exception:
        return []


def player_lines(entry):
    """Compact IGN + UID list with main/backup markers."""
    parts = []
    for p in players_json(entry):
        mark = "" if p.get("main") else " <span class='tag'>backup</span>"
        role = p.get("role") or ""
        role_html = f" <span class='tag'>{e(role)}</span>" if role else ""
        parts.append(
            f"{e(p.get('ign', '?'))} <span class='muted'>({e(p.get('uid', ''))})</span>{role_html}{mark}"
        )
    return "<br>".join(parts) if parts else "—"


def sector_matches(conn, sector_id):
    return db.q(
        conn,
        "SELECT * FROM matches WHERE sector_id = ? ORDER BY start_epoch ASC",
        (sector_id,),
    )


def sector_entries(conn, sector_id, only_active=True):
    sql = "SELECT e.*, u.username, u.ign AS owner_ign, u.balance AS owner_balance FROM entries e JOIN users u ON u.id = e.user_id WHERE e.sector_id = ?"
    if only_active:
        sql += " AND e.status = 'joined'"
    sql += " ORDER BY e.joined_at ASC"
    return db.q(conn, sql, (sector_id,))


def sector_counts(conn, sector_id):
    row = db.one(
        conn,
        "SELECT COUNT(*) AS joined FROM entries WHERE sector_id = ? AND status = 'joined'",
        (sector_id,),
    )
    return row["joined"]


def leaderboard(conn, sector_id):
    """Ranking by total points, then booyah, kills, last placement (tiebreak rules)."""
    rows = db.q(
        conn,
        """
        SELECT e.id AS entry_id, e.team_name, u.username, u.ign AS owner_ign,
               COALESCE(SUM(r.points), 0) AS points,
               COALESCE(SUM(r.kills), 0) AS kills,
               COALESCE(SUM(r.booyah), 0) AS booyah,
               MIN(CASE WHEN r.placement > 0 THEN r.placement END) AS best_place,
               (SELECT r2.placement FROM results r2
                  JOIN matches m2 ON r2.match_id = m2.id
                 WHERE r2.entry_id = e.id AND m2.sector_id = ? AND r2.placement > 0
                 ORDER BY m2.start_epoch DESC LIMIT 1) AS last_place
          FROM entries e
          JOIN users u ON u.id = e.user_id
          LEFT JOIN results r ON r.entry_id = e.id
         WHERE e.sector_id = ? AND e.status = 'joined'
         GROUP BY e.id
         ORDER BY points DESC, booyah DESC, kills DESC, last_place IS NULL, last_place ASC, e.team_name ASC
        """,
        (sector_id, sector_id),
    )
    out = []
    for i, r in enumerate(rows, 1):
        out.append({**dict(r), "rank": i})
    return out


def all_sector_leaders(conn, limit=None):
    rows = db.q(
        conn,
        """
        SELECT s.id AS sector_id, s.name AS sector_name, s.type, s.mode, s.fee,
               t.id AS tournament_id, t.name AS tournament_name, t.game,
               COUNT(DISTINCT e.id) AS joined,
               COALESCE(SUM(r.points), 0) AS league_points,
               (SELECT SUM(r2.points) FROM results r2
                  JOIN matches m3 ON r2.match_id = m3.id
                 WHERE m3.sector_id = s.id) AS sector_points
          FROM sectors s
          JOIN tournaments t ON t.id = s.tournament_id
          LEFT JOIN entries e ON e.sector_id = s.id AND e.status = 'joined'
          LEFT JOIN results r ON r.entry_id = e.id
         GROUP BY s.id
         ORDER BY sector_points DESC, league_points DESC
        """,
    )
    return rows[:limit] if limit else rows


def rules_block(title="📜 Read the tournament rules before joining"):
    return (
        '<details class="rules-box">'
        f"<summary>{e(title)}</summary>"
        f"{RULES_HTML}"
        "</details>"
    )


def room_block(match, now, can_see, reveal_minutes=10):
    """Room ID / password block; revealed reveal_minutes before start."""
    status = match_status(match, now)
    start = int(match["start_epoch"])
    reveal_at = start - reveal_minutes * 60
    if not can_see:
        return (
            '<div class="room locked"><strong>🔒 Room details</strong>'
            "<p class='muted'>Log in as a registered player to see this match's Room ID and Password.</p></div>"
        )
    if status == "ended":
        return (
            '<div class="room ended"><strong>🏁 Match ended</strong>'
            "<p class='muted'>Room details are no longer active.</p></div>"
        )
    if now >= reveal_at:
        rid = (match["room_id"] or "").strip()
        rp = (match["room_pass"] or "").strip()
        if rid or rp:
            return (
                '<div class="room live">'
                "<strong>🔑 Room details — copy &amp; enter</strong>"
                f"<div class='room-row'><span>Room ID</span><b>{e(rid) or '—'}</b>"
                f"<button class='copy' data-copy='{e(rid)}'>Copy</button></div>"
                f"<div class='room-row'><span>Password</span><b>{e(rp) or '—'}</b>"
                f"<button class='copy' data-copy='{e(rp)}'>Copy</button></div>"
                "<p class='tiny muted'>Show these only to your team. Do not share publicly.</p>"
                "</div>"
            )
        return (
            '<div class="room"><strong>🔑 Room details</strong>'
            "<p class='muted'>Admin has not published Room ID/Password for this match yet.</p></div>"
        )
    return (
        '<div class="room soon"><strong>🔒 Room details locked</strong>'
        f"<p class='muted'>Room ID and Password are released {reveal_minutes} minutes before the match start "
        f"({fmt_time(reveal_at)}).</p></div>"
    )


def countdown(end_ts, label="Time left", done_label="Ended"):
    return (
        '<div class="countdown" data-deadline="%d" data-done="%s" data-label="%s">'
        "<span class='cd-unit'><b data-part='days'>0</b><small>days</small></span>"
        "<span class='cd-unit'><b data-part='hrs'>0</b><small>hrs</small></span>"
        "<span class='cd-unit'><b data-part='min'>0</b><small>min</small></span>"
        "<span class='cd-unit'><b data-part='sec'>0</b><small>sec</small></span>"
        "</div>"
        % (int(end_ts), e(done_label), e(label))
    )


def layout(title, content, user=None, active="", msg=None, admin=False):
    note = ""
    if msg:
        kind = e(msg.get("kind", "ok"))
        text = e(msg.get("text", ""))
        note = f'<div class="alert {kind}">{text}</div>'

    if user:
        wallet = f'<span class="wallet-pill">💳 {money(user["balance"])}</span>'
        account = (
            '<div class="account">'
            f'<a href="/dashboard" class="btn btn-sm btn-ghost">Dashboard</a>'
            f'<a href="/profile" class="btn btn-sm btn-ghost">Profile</a>'
            f'<a href="/logout" class="btn btn-sm btn-danger">Logout</a>'
            "</div>"
        )
        nav_extra = ""
    else:
        wallet = ""
        account = (
            '<div class="account">'
            '<a href="/login" class="btn btn-sm btn-ghost">Login</a>'
            '<a href="/register" class="btn btn-sm btn-primary">Sign up</a>'
            "</div>"
        )
        nav_extra = ""

    links = [
        ("/", "Home", "home"),
        ("/tournaments", "Tournaments", "tournaments"),
        ("/leaderboard", "Leaderboard", "leaderboard"),
        ("/rules", "Rules", "rules"),
    ]
    if user:
        links += [("/dashboard", "Dashboard", "dashboard"), ("/profile", "Profile", "profile")]
    nav = "".join(
        f'<a class="nav-link { "active" if active == key else "" }" href="{url}">{label}</a>'
        for url, label, key in links
    )

    return f"""<!doctype html>
<html lang="bn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} • BOOYAH TOURNAMENT</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<header class="topbar">
  <div class="container topbar-in">
    <a class="brand" href="/">🔥 <span>BOOYAH</span> TOURNAMENT</a>
    <nav class="mainnav">{nav}</nav>
    <div class="topbar-right">{wallet}{account}</div>
  </div>
</header>
{note}
<main class="container">
{content}
</main>
<footer class="site-footer">
  <div class="container footer-in">
    <div>
      <strong>BOOYAH TOURNAMENT</strong>
      <p class="muted">Fair Play • Play to Win. All matches are paid unless marked Free.</p>
    </div>
    <div class="footer-links">
      <a href="/rules">Rules</a>
      <a href="/leaderboard">Leaderboard</a>
      <a href="/tournaments">Tournaments</a>
    </div>
    <p class="tiny muted">Demo project • Send tournament entry money to 01331144063 and submit a top-up request.</p>
  </div>
</footer>
<script src="/static/app.js"></script>
</body>
</html>"""


def page_shell(title, content, user=None, active="", msg=None):
    return layout(title, content, user=user, active=active, msg=msg)