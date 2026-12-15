"""Single-page admin console for the separate admin website."""
import json
import os

import db
from ui_layout import e, fmt_time, match_status, money

SITE_URL = os.environ.get("SITE_URL", "http://localhost:8000")
TABS = [
    ("overview", "Overview"),
    ("tournaments", "Tournaments & Matches"),
    ("results", "Results"),
    ("topups", "Top-ups"),
    ("users", "Users"),
    ("settings", "Settings"),
]


def _nav(tab):
    links = "".join(
        f'<a class="tab {"active" if key == tab else ""}" href="/?tab={key}">{label}</a>'
        for key, label in TABS
    )
    return f'<nav class="admin-tabs">{links}</nav>'


def _layout_right():
    return f"""
    <div class="admin-topbar-right">
      <a class="btn btn-sm btn-ghost" href="{e(SITE_URL)}" target="_blank" rel="noopener">Open user site →</a>
      <form method="post" action="/logout" class="inline">
        <button class="btn btn-sm btn-danger" type="submit">Logout</button>
      </form>
    </div>
    """


def _layout(tab, content, ok=None, err=None):
    note = ""
    if ok:
        note += f'<div class="alert ok">{e(ok)}</div>'
    if err:
        note += f'<div class="alert err">{e(err)}</div>'
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Admin • BOOYAH TOURNAMENT</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body class="admin-body">
<header class="admin-topbar">
  <div class="container admin-topbar-in">
    <a class="brand" href="/?tab=overview">🛡️ <span>BOOYAH</span> ADMIN</a>
    {_nav(tab)}
    {_layout_right()}
  </div>
</header>
<main class="container admin-main">
  {note}
{content}
</main>
<footer class="site-footer admin-footer">
  <div class="container footer-in">
    <p class="muted small">Single admin page • controls the live user site database.</p>
    <p class="tiny muted">BOOYAH TOURNAMENT</p>
  </div>
</footer>
</body></html>"""


def admin_login_page(error=""):
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Admin login • BOOYAH TOURNAMENT</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body class="admin-body">
<main class="container" style="padding-top:60px">
  <div class="card auth-card admin-login">
    <h2>🛡️ Admin login</h2>
    <p class="muted">This admin site is separate from the player site and is not linked from it.</p>
    {f'<div class="alert err">{e(error)}</div>' if error else ''}
    <form method="post" action="/login" class="stack">
      <label class="field"><span>Fixed admin password</span>
        <input class="input" type="password" name="password" required autofocus autocomplete="current-password">
      </label>
      <button class="btn btn-primary btn-lg btn-block" type="submit">Access admin page</button>
    </form>
    <p class="tiny muted center" style="margin-top:14px">One admin account • fixed password • one control page</p>
    <p style="margin-top:18px"><a class="small" href="{e(SITE_URL)}">← Back to user site</a></p>
  </div>
</main>
</body></html>"""


def _stats(conn):
    users = db.one(conn, "SELECT COUNT(*) AS c FROM users")["c"]
    banned = db.one(conn, "SELECT COUNT(*) AS c FROM users WHERE is_banned=1")["c"]
    pending = db.one(conn, "SELECT COUNT(*) AS c, COALESCE(SUM(amount),0) AS total FROM topups WHERE status='pending'")
    entries = db.one(conn, "SELECT COUNT(*) AS c FROM entries WHERE status='joined'")["c"]
    matches = db.one(conn, "SELECT COUNT(*) AS c FROM matches")["c"]
    approved = db.one(conn, "SELECT COALESCE(SUM(amount),0) AS total FROM topups WHERE status='approved'")["total"]
    return {
        "users": users, "banned": banned, "pending_n": pending["c"],
        "pending_amount": pending["total"], "entries": entries,
        "matches": matches, "approved": approved,
    }


def _overview(conn):
    s = _stats(conn)
    recent = db.q(
        conn,
        "SELECT tp.*, u.username, u.ign AS owner_ign FROM topups tp JOIN users u ON u.id=tp.user_id "
        "ORDER BY tp.id DESC LIMIT 10",
    )
    rows = "".join(
        "<tr>"
        f"<td>#{tp['id']}</td><td>{e(tp['username'])}</td><td>{money(tp['amount'])}</td>"
        f"<td>{e(tp['method'])}</td><td class='small'>{e(tp['trxid'] or '—')}</td>"
        f"<td>{'Pending' if tp['status']=='pending' else tp['status'].capitalize()}</td>"
        f"<td class='muted small'>{fmt_time(tp['created_at'])}</td>"
        "</tr>"
        for tp in recent
    )
    return f"""
    <div class="section-head"><div><h2>Overview</h2><p class="muted">Live control of every user page and tournament.</p></div></div>
    <div class="grid four">
      <div class="card stat-card"><span>Users</span><b>{s['users']}</b><small>{s['banned']} banned</small></div>
      <div class="card stat-card"><span>Pending top-ups</span><b>{s['pending_n']}</b><small>{money(s['pending_amount'])}</small></div>
      <div class="card stat-card"><span>Joined teams</span><b>{s['entries']}</b><small>across all sectors</small></div>
      <div class="card stat-card"><span>Matches</span><b>{s['matches']}</b><small>scheduled series</small></div>
    </div>
    <div class="grid two">
      <div class="card">
        <h3>Quick links</h3>
        <div class="stack tight">
          <a class="btn btn-sm btn-primary" href="/?tab=tournaments">Create / manage tournaments &amp; matches</a>
          <a class="btn btn-sm btn-ghost" href="/?tab=results">Enter match results</a>
          <a class="btn btn-sm btn-ghost" href="/?tab=topups">Review top-ups ({s['pending_n']} pending)</a>
          <a class="btn btn-sm btn-ghost" href="/?tab=users">Manage users</a>
          <a class="btn btn-sm btn-ghost" href="/?tab=settings">Settings</a>
        </div>
      </div>
      <div class="card">
        <h3>Recent top-up requests</h3>
        <div class="table-wrap">
          <table class="table compact">
            <thead><tr><th>#</th><th>Player</th><th>Amount</th><th>Method</th><th>TrxID</th><th>Status</th><th>Date</th></tr></thead>
            <tbody>{rows or '<tr><td colspan="7" class="muted">No requests yet.</td></tr>'}</tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>Money summary</h3>
      <div class="mini-stats">
        <span><b>{money(s['approved'])}</b> approved total</span>
        <span><b>{money(s['pending_amount'])}</b> pending total</span>
        <span><b>{money(0)}</b> entry fees collected (see results)</span>
      </div>
    </div>
    """


def _tournaments(conn):
    tournaments = db.q(
        conn,
        "SELECT t.*, (SELECT COUNT(*) FROM sectors s WHERE s.tournament_id=t.id) AS sectors, "
        "(SELECT COUNT(*) FROM matches m JOIN sectors s2 ON s2.id=m.sector_id WHERE s2.tournament_id=t.id) AS matches "
        "FROM tournaments t ORDER BY t.id DESC",
    )
    cards = []
    for t in tournaments:
        sectors = db.q(conn, "SELECT * FROM sectors WHERE tournament_id=? ORDER BY id", (t["id"],))
        sector_cards = []
        for s in sectors:
            matches = db.q(conn, "SELECT * FROM matches WHERE sector_id=? ORDER BY start_epoch", (s["id"],))
            joined = db.one(
                conn,
                "SELECT COUNT(*) AS c FROM entries WHERE sector_id=? AND status='joined'",
                (s["id"],),
            )["c"]
            match_rows = "".join(
                f"<tr><td>{e(m['name'])}</td><td>{e(m['map'])}</td>"
                f"<td class='small'>{fmt_time(m['start_epoch'])}</td>"
                f"<td>{'Running' if match_status(m, db.now())=='running' else 'Ended' if match_status(m, db.now())=='ended' else 'Upcoming'}</td>"
                f"<td><a class=\"btn btn-sm btn-ghost\" href=\"/?tab=results&match={m['id']}\">Results</a></td></tr>"
                for m in matches
            ) or '<tr><td colspan="5" class="muted">No matches yet.</td></tr>'
            sector_cards.append(
                f"""
                <div class="card admin-sector-card">
                  <div class="card-head">
                    <span class="tag">{e(s['name'])}</span>
                    <span class="tiny muted">{e(s['type'].upper())} • {s['player_count']} slots • {joined}/{s['capacity']} teams</span>
                  </div>
                  <p class="small muted">Fee: {money(s['fee']) if s['fee'] else 'Free'} • Mode: {e(s['mode'] or '—')}</p>
                  <form method="post" action="/action" class="stack tight">
                    <input type="hidden" name="tab" value="tournaments">
                    <input type="hidden" name="action" value="update_sector">
                    <input type="hidden" name="sector_id" value="{s['id']}">
                    <div class="grid two">
                      <label class="field"><span>Fee (Tk)</span><input class="input input-small" name="fee" type="number" min="0" value="{s['fee']}"></label>
                      <label class="field"><span>Team slots</span><input class="input input-small" name="capacity" type="number" min="1" value="{s['capacity']}"></label>
                    </div>
                    <label class="field"><span>Description</span><input class="input input-small" name="description" value="{e(s['description'])}" maxlength="120"></label>
                    <button class="btn btn-sm btn-ghost" type="submit">Save sector</button>
                  </form>
                  <hr class="divider">
                  <p class="small fw">Matches</p>
                  <div class="table-wrap">
                    <table class="table compact">
                      <thead><tr><th>Match</th><th>Map</th><th>Start</th><th>Status</th><th></th></tr></thead>
                      <tbody>{match_rows}</tbody>
                    </table>
                  </div>
                  <form method="post" action="/action" class="stack tight" style="margin-top:10px">
                    <input type="hidden" name="tab" value="tournaments">
                    <input type="hidden" name="action" value="add_match">
                    <input type="hidden" name="tournament_id" value="{t['id']}">
                    <input type="hidden" name="sector_id" value="{s['id']}">
                    <div class="grid two">
                      <label class="field"><span>Match name</span><input class="input input-small" name="name" maxlength="50" placeholder="Stage 2"></label>
                      <label class="field"><span>Map</span><input class="input input-small" name="map" list="map-options" maxlength="40" placeholder="Bermuda"></label>
                      <label class="field"><span>Start</span><input class="input input-small" type="datetime-local" name="start" required></label>
                      <label class="field"><span>End</span><input class="input input-small" type="datetime-local" name="end" required></label>
                    </div>
                    <div class="grid two">
                      <label class="field"><span>Room ID</span><input class="input input-small" name="room_id" maxlength="40" placeholder="optional"></label>
                      <label class="field"><span>Room password</span><input class="input input-small" name="room_pass" maxlength="40" placeholder="optional"></label>
                    </div>
                    <datalist id="map-options">
                      {"".join(f'<option value="{e(m)}"></option>' for m in ["Bermuda","Purgatory","Kalahari","Novo","Dust 2","Mirage","Nihilakh","Anubis"])}
                    </datalist>
                    <button class="btn btn-sm btn-primary" type="submit">Add match</button>
                  </form>
                </div>
                """
            )
        cards.append(
            f"""
            <div class="card admin-tournament-card">
              <div class="card-head">
                <span class="tag">{'🔥 BR' if t['game']=='br' else '🎯 CS'}</span>
                <span class="tiny muted">#{t['id']} • {t['sectors']} sectors • {t['matches']} matches</span>
              </div>
              <h3>{e(t['name'])}</h3>
              <p class="muted small">{e(t['subtitle'])} • Prize: {e(t['prize'] or '—')}</p>
              <div class="stack">{''.join(sector_cards) or '<p class="muted">No sectors.</p>'}</div>
            </div>
            """
        )
    create_form = f"""
    <div class="card">
      <h3>Create tournament</h3>
      <p class="muted small">BR creates 4 sectors (Solo, Duo, Squad, Free). CS creates 6 sectors (Esports and Headshot × Solo, Duo, Squad).</p>
      <form method="post" action="/action" class="stack">
        <input type="hidden" name="tab" value="tournaments">
        <input type="hidden" name="action" value="create_tournament">
        <div class="grid two">
          <label class="field"><span>Game *</span>
            <select class="input" name="game">
              <option value="br">Free Fire — Battle Royale</option>
              <option value="cs">Counter-Strike — Esports &amp; Headshot</option>
            </select>
          </label>
          <label class="field"><span>Tournament name *</span><input class="input" name="name" required maxlength="60" placeholder="Winter Cup 2026"></label>
          <label class="field"><span>Subtitle</span><input class="input" name="subtitle" maxlength="80" placeholder="Optional"></label>
          <label class="field"><span>Prize pool</span><input class="input" name="prize" maxlength="40" placeholder="Tk 12,000"></label>
        </div>
        <button class="btn btn-primary" type="submit">Create tournament</button>
      </form>
    </div>
    """
    return f"{create_form}<div class='section-head'><h2>Tournaments</h2></div>{''.join(cards) or '<div class=\"card muted\">No tournaments yet.</div>'}"


def _results(conn, match_id=None):
    matches = db.q(
        conn,
        "SELECT m.*, s.name AS sector_name, s.type, t.name AS tournament_name "
        "FROM matches m JOIN sectors s ON s.id=m.sector_id JOIN tournaments t ON t.id=s.tournament_id "
        "ORDER BY m.start_epoch DESC",
    )
    if not matches:
        return '<div class="card muted">No matches yet. Add a match in the Tournaments tab first.</div>'
    if match_id is None:
        match_id = matches[0]["id"]
    selected = db.one(conn, "SELECT * FROM matches WHERE id=?", (match_id,))
    if not selected:
        selected = matches[0]
        match_id = selected["id"]
    sector = db.one(conn, "SELECT * FROM sectors WHERE id=?", (selected["sector_id"],))
    tournament = db.one(conn, "SELECT * FROM tournaments WHERE id=?", (sector["tournament_id"],))
    entries = db.q(
        conn,
        "SELECT e.*, u.ign AS owner_ign, u.username FROM entries e JOIN users u ON u.id=e.user_id "
        "WHERE e.sector_id=? AND e.status='joined' ORDER BY e.joined_at",
        (sector["id"],),
    )
    existing = {r["entry_id"]: r for r in db.q(conn, "SELECT * FROM results WHERE match_id=?", (match_id,))}
    placement_points = {r["placement"]: r["points"] for r in db.q(conn, "SELECT * FROM placement_points ORDER BY placement")}

    options = "".join(
        f'<option value="{m["id"]}" {"selected" if m["id"]==match_id else ""}>{e(m["tournament_name"])} / {e(m["sector_name"])} / {e(m["name"])} — {e(m["map"])}</option>'
        for m in matches
    )
    rows = []
    total = 0
    for en in entries:
        r = existing.get(en["id"])
        placement = r["placement"] if r else ""
        kills = r["kills"] if r else ""
        booyah = r["booyah"] if r else ""
        computed = 0
        if placement not in ("", None) and kills not in ("", None):
            computed = placement_points.get(int(placement), 0) + int(kills)
        total += computed
        players = json.loads(en["players_json"])
        rows.append(
            f"""
            <tr class="result-row">
              <td>
                <b>{e(en['team_name'])}</b><br>
                <span class="tiny muted">{e(en['owner_ign'] or en['username'])} • {len(players)} players</span>
                <div class="tiny players-small">{' • '.join(p.get('ign','') for p in players[:5])}</div>
              </td>
              <td><input class="input input-small" type="number" min="0" max="80" value="{placement}" placeholder="0" name="placement_{en['id']}"></td>
              <td><input class="input input-small" type="number" min="0" value="{kills}" placeholder="0" name="kills_{en['id']}"></td>
              <td><input class="input input-small" type="number" min="0" value="{booyah}" placeholder="0" name="booyah_{en['id']}"></td>
              <td class="pts" data-computed="{computed}">{computed}</td>
            </tr>
            """
        )
    selector = f"""
    <form method="get" action="/" class="stack tight" style="margin-bottom:16px">
      <input type="hidden" name="tab" value="results">
      <div class="grid two">
        <label class="field"><span>Select match *</span><select class="input" name="match">{options}</select></label>
        <div class="field"><span>&nbsp;</span><button class="btn btn-ghost" type="submit">Load match</button></div>
      </div>
    </form>
    """
    info = f"""
    <div class="card">
      <h3>{e(selected['name'])}</h3>
      <p class="muted small">{e(tournament['name'])} • {e(sector['name'])} • {e(selected['map'])}</p>
      <table class="table compact">
        <tbody>
          <tr><th>Start / end</th><td>{fmt_time(selected['start_epoch'])} → {fmt_time(selected['end_epoch'])}</td></tr>
          <tr><th>Room ID / Pass</th><td>{e(selected['room_id']) or '—'} / {e(selected['room_pass']) or '—'}</td></tr>
          <tr><th>Teams joined</th><td><b>{len(entries)}</b> / {sector['capacity']}</td></tr>
          <tr><th>Sector fee</th><td>{money(sector['fee']) if sector['fee'] else 'Free'}</td></tr>
        </tbody>
      </table>
    </div>
    """
    formula = f"""
    <div class="card">
      <h3>Points</h3>
      <p class="muted small">Points = placement points + kills. Booyah is for tie-breaks only.</p>
      <div class="point-mini">
        {"".join(f"<span>{p}th {pts}</span>" for p, pts in sorted(placement_points.items()))}
      </div>
      <p class="tiny muted">Placements above 12th give 0 placement points.</p>
    </div>
    """
    form = f"""
    <div class="card">
      <div class="section-head"><h3>Enter results — {len(entries)} teams</h3><span class="muted small">Draft total: {total} points</span></div>
      {f'<p class="muted">No teams joined this sector yet.</p>' if not entries else ''}
      <form method="post" action="/action">
        <input type="hidden" name="tab" value="results">
        <input type="hidden" name="action" value="save_results">
        <input type="hidden" name="match_id" value="{match_id}">
        <div class="table-wrap">
          <table class="table results-table">
            <thead><tr><th>Team / owner</th><th>Placement (0 = none)</th><th>Kills</th><th>Booyah</th><th>Points</th></tr></thead>
            <tbody>{''.join(rows) or '<tr><td colspan="5" class="muted">No teams.</td></tr>'}</tbody>
          </table>
        </div>
        <div class="row-btns" style="margin-top:14px">
          <button class="btn btn-primary" type="submit">Save results &amp; calculate points</button>
        </div>
      </form>
    </div>
    """
    script = """
    <script>
      (function () {
        var pp = __PLACEMENT_POINTS__;
        document.querySelectorAll('.result-row').forEach(function (row) {
          var p = row.querySelector('input[name^="placement_"]');
          var k = row.querySelector('input[name^="kills_"]');
          if (!p || !k) return;
          function update() {
            var placement = parseInt(p.value, 10) || 0;
            var kills = parseInt(k.value, 10) || 0;
            row.querySelector('.pts').textContent = (pp[placement] || 0) + kills;
          }
          p.addEventListener('input', update);
          k.addEventListener('input', update);
        });
      })();
    </script>"""
    script = script.replace("__PLACEMENT_POINTS__", json.dumps(placement_points))
    return selector + info + f"<div class='grid two'>{formula}</div>" + form + script


def _topups(conn):
    pending = db.q(
        conn,
        "SELECT tp.*, u.username, u.ign AS owner_ign FROM topups tp JOIN users u ON u.id=tp.user_id "
        "WHERE tp.status='pending' ORDER BY tp.id ASC",
    )
    history = db.q(
        conn,
        "SELECT tp.*, u.username, u.ign AS owner_ign FROM topups tp JOIN users u ON u.id=tp.user_id "
        "WHERE tp.status!='pending' ORDER BY tp.id DESC LIMIT 100",
    )

    def rows_for(items):
        out = []
        for tp in items:
            if tp["status"] == "pending":
                actions = (
                    f'<form method="post" action="/action" class="inline"><input type="hidden" name="tab" value="topups">'
                    f'<input type="hidden" name="action" value="approve_topup"><input type="hidden" name="topup_id" value="{tp["id"]}">'
                    f'<button class="btn btn-sm btn-primary" type="submit">Approve &amp; credit</button></form> '
                    f'<form method="post" action="/action" class="inline"><input type="hidden" name="tab" value="topups">'
                    f'<input type="hidden" name="action" value="reject_topup"><input type="hidden" name="topup_id" value="{tp["id"]}">'
                    f'<button class="btn btn-sm btn-danger" type="submit">Reject</button></form>'
                )
            else:
                actions = f'<span class="tiny muted">{e(tp["admin_note"]) if tp["admin_note"] else "—"}</span>'
            out.append(
                "<tr>"
                f"<td>#{tp['id']}</td><td>{e(tp['username'])}<br><span class='tiny muted'>{e(tp['owner_ign'] or '')}</span></td>"
                f"<td><b>{money(tp['amount'])}</b></td><td>{e(tp['method'])}</td>"
                f"<td class='small'>{e(tp['trxid'] or '—')}</td><td class='small'>{e(tp['note']) or '—'}</td>"
                f"<td>{'🕒 Pending' if tp['status']=='pending' else '✅ Approved' if tp['status']=='approved' else '❌ Rejected'}</td>"
                f"<td class='small'>{fmt_time(tp['created_at'])}</td><td>{actions}</td></tr>"
            )
        return "".join(out)

    pending_box = (
        '<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Player</th><th>Amount</th><th>Method</th><th>TrxID</th><th>Note</th><th>Status</th><th>Date</th><th>Action</th></tr></thead><tbody>'
        + (rows_for(pending) or '<tr><td colspan="9" class="muted">No pending requests. 🎉</td></tr>')
        + "</tbody></table></div>"
        if pending
        else '<div class="card muted">No pending requests.</div>'
    )
    return f"""
    <div class="card">
      <h3>Pending requests ({len(pending)})</h3>
      {pending_box}
    </div>
    <div class="section">
      <div class="card">
        <h3>Recent history (last 100)</h3>
        <div class="table-wrap">
          <table class="table compact">
            <thead><tr><th>#</th><th>Player</th><th>Amount</th><th>Method</th><th>TrxID</th><th>Status</th><th>Date</th></tr></thead>
            <tbody>{rows_for(history) or '<tr><td colspan="7" class="muted">No requests.</td></tr>'}</tbody>
          </table>
        </div>
      </div>
    </div>
    """


def _users(conn):
    users = db.q(
        conn,
        "SELECT u.*, (SELECT COUNT(*) FROM entries e WHERE e.user_id=u.id AND e.status='joined') AS teams "
        "FROM users u ORDER BY u.id DESC",
    )
    rows = []
    for u in users:
        action = (
            f'<form method="post" action="/action" class="inline"><input type="hidden" name="tab" value="users">'
            f'<input type="hidden" name="action" value="ban_user"><input type="hidden" name="user_id" value="{u["id"]}">'
            f'<button class="btn btn-sm btn-danger" type="submit">Ban</button></form>'
            if not u["is_banned"]
            else f'<form method="post" action="/action" class="inline"><input type="hidden" name="tab" value="users">'
            f'<input type="hidden" name="action" value="unban_user"><input type="hidden" name="user_id" value="{u["id"]}">'
            f'<button class="btn btn-sm btn-primary" type="submit">Unban</button></form>'
        )
        rows.append(
            "<tr>"
            f"<td>#{u['id']}</td><td><b>{e(u['username'])}</b><br><span class='tiny muted'>{e(u['ign'] or '—')}</span></td>"
            f"<td class='small'>{e(u['name'] or '—')}</td><td class='small'>{e(u['uid'] or '—')}</td>"
            f"<td class='small'>{e(u['phone'] or '—')}</td><td><b>{money(u['balance'])}</b></td>"
            f"<td>{u['teams']}</td><td>{'Banned' if u['is_banned'] else 'Active'}</td><td>{action}</td></tr>"
        )
    return f"""
    <div class="card">
      <h3>Users ({len(users)})</h3>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>ID</th><th>Username / IGN</th><th>Name</th><th>UID</th><th>Phone</th><th>Balance</th><th>Teams</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>{''.join(rows) or '<tr><td colspan="9" class="muted">No users.</td></tr>'}</tbody>
        </table>
      </div>
      <p class="tiny muted" style="margin-top:10px">One account per device is enforced at registration. Logging in from a new device is allowed.</p>
    </div>
    """


def _settings(conn):
    reveal = db.get_setting(conn, "reveal_minutes", "10")
    return f"""
    <div class="grid two">
      <div class="card">
        <h3>Room reveal setting</h3>
        <form method="post" action="/action" class="stack">
          <input type="hidden" name="tab" value="settings">
          <input type="hidden" name="action" value="update_reveal">
          <label class="field"><span>Minutes before match start to publish Room ID &amp; Password</span>
            <input class="input" name="minutes" type="number" min="0" max="120" value="{e(reveal)}" required>
          </label>
          <p class="muted small">Default is 10 minutes, as stated in the rules.</p>
          <button class="btn btn-primary" type="submit">Save setting</button>
        </form>
        <hr>
        <h3>Admin access</h3>
        <p class="muted small">Fixed password login (no username). One admin page only. Password is not shown here or linked from the user site.</p>
        <p class="muted small">User site: <a href="{e(SITE_URL)}" target="_blank" rel="noopener">{e(SITE_URL)}</a></p>
      </div>
      <div class="card">
        <h3>Rules &amp; account rules</h3>
        <ul class="rules-list">
          <li>One player account per device at registration.</li>
          <li>Logging in from a new device is allowed.</li>
          <li>Admin can ban/unban users and approve/reject top-ups.</li>
          <li>All changes apply immediately to the live user site (same database).</li>
        </ul>
      </div>
    </div>
    """


def admin_home(conn, tab="overview", ok=None, err=None, match_id=None):
    if tab not in dict(TABS):
        tab = "overview"
    if tab == "overview":
        content = _overview(conn)
    elif tab == "tournaments":
        content = _tournaments(conn)
    elif tab == "results":
        content = _results(conn, match_id)
    elif tab == "topups":
        content = _topups(conn)
    elif tab == "users":
        content = _users(conn)
    else:
        content = _settings(conn)
    return _layout(tab, content, ok=ok, err=err)