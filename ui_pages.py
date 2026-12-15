"""Player-facing pages: home, auth, dashboard, profile, top-up, leaderboard, rules."""
import json

import db
from ui_layout import (
    badge,
    countdown,
    e,
    fmt_short,
    layout,
    money,
    page_shell,
    player_lines,
    rules_block,
    players_json,
    sector_counts,
    sector_matches,
    sector_status,
    tournament_status,
)
from rules import RULES_HTML

ROLES = [
    "Rusher", "Supporter", "Sniper", "Riffle", "Assaulter",
    "Manager", "Coach", "Bomber", "Zone Pusher",
]


def _flash_ok(text):
    return {"kind": "ok", "text": text}


def _flash_err(text):
    return {"kind": "err", "text": text}


def page_home(conn, user):
    tournaments = db.q(
        conn,
        """
        SELECT t.*,
               (SELECT COUNT(*) FROM sectors s WHERE s.tournament_id = t.id) AS sector_count,
               (SELECT COALESCE(SUM(s.fee), 0) FROM sectors s WHERE s.tournament_id = t.id) AS fees
          FROM tournaments t
         ORDER BY t.id DESC
        """,
    )
    cards = []
    for t in tournaments[:3]:
        sectors = db.q(conn, "SELECT * FROM sectors WHERE tournament_id = ?", (t["id"],))
        matches = []
        for s in sectors:
            matches.extend(sector_matches(conn, s["id"]))
        status = tournament_status(t, sectors, {s["id"]: sector_matches(conn, s["id"]) for s in sectors}, db.now())
        upcoming = [m for m in matches if m["start_epoch"] > db.now()]
        next_match = min(upcoming, key=lambda m: m["start_epoch"]) if upcoming else None
        cards.append(
            f"""
            <div class="card tournament-card">
              <div class="card-head">
                {badge(status)}
                <span class="tag">{'🔥 BR' if t['game'] == 'br' else '🎯 CS'}</span>
              </div>
              <h3>{e(t['name'])}</h3>
              <p class="muted">{e(t['subtitle'])}</p>
              <div class="mini-stats">
                <span><b>{len(sectors)}</b> sectors</span>
                <span><b>{len(matches)}</b> matches</span>
                <span><b>{e(t['prize'] or '—')}</b> prize</span>
              </div>
              {'<p class="next-map">🎯 Next: ' + e(next_match['map']) + ' • ' + e(next_match['name']) + '</p>' if next_match else '<p class="muted">No match scheduled yet.</p>'}
              <a class="btn btn-primary btn-block" href="/tournament/{t['id']}">Browse tournament</a>
            </div>
            """
        )

    content = f"""
    <section class="hero">
      <div class="hero-in">
        <div class="hero-copy">
          <span class="pill">🔥 Paid Free Fire &amp; CS tournaments</span>
          <h1>BOOYAH! <span class="grad">TOURNAMENT</span></h1>
          <p class="lead">Join solo, duo or squads. Compete on position + kills points.
            Pay from your wallet, get your team's Room ID 10 minutes before the match,
            and climb the leaderboard.</p>
          <div class="hero-cta">
            <a class="btn btn-primary btn-lg" href="/tournaments">Browse tournaments</a>
            <a class="btn btn-ghost btn-lg" href="/rules">Read rules</a>
          </div>
          <div class="hero-meta">
            <span>💳 Wallet top-up</span><span>🔑 Room ID + password</span><span>🏆 Points leaderboard</span>
          </div>
        </div>
        <div class="hero-panel">
          <div class="panel-glow"></div>
          <div class="hero-stat"><span>12</span><small>placement tiers</small></div>
          <div class="hero-stat"><span>1 kill = 1 pt</span><small>kill points</small></div>
          <div class="hero-stat"><span>110 pts</span><small>first Booyah wins</small></div>
          <div class="hero-note">
            <strong>Need Tk to join?</strong>
            <p class="muted">Send money to <b>01331144063</b> (bKash / Nagad / Rocket / Upay)
            then submit a top-up request. Admin verifies and credits your wallet.</p>
            <a class="btn btn-sm btn-primary" href="/topup">Add money</a>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>Live tournaments</h2>
        <a class="btn btn-sm btn-ghost" href="/tournaments">All tournaments →</a>
      </div>
      <div class="grid three">{''.join(cards) or '<div class="card muted">No tournaments yet.</div>'}</div>
    </section>

    <section class="section">
      <div class="section-head"><h2>How it works</h2></div>
      <div class="grid four">
        <div class="card step"><span class="step-num">1</span><h3>Create account</h3><p class="muted">Sign up with your username, IGN and Free Fire UID.</p></div>
        <div class="card step"><span class="step-num">2</span><h3>Add money</h3><p class="muted">Send to 01331144063 and request a top-up. Admin approves it.</p></div>
        <div class="card step"><span class="step-num">3</span><h3>Join a sector</h3><p class="muted">Add team name + player IGN/UID (and role for CS modes). Entry fee is deducted instantly.</p></div>
        <div class="card step"><span class="step-num">4</span><h3>Play &amp; climb</h3><p class="muted">Use the room details 10 minutes before start. Points decide the ranking.</p></div>
      </div>
    </section>

    <section class="section">
      <div class="section-head"><h2>Why BOOYAH?</h2></div>
      <div class="grid three">
        <div class="card"><h3>💰 Wallet first</h3><p class="muted">Entry fees come straight from your balance. No manual payment inside the site — top-up requests are verified by admin.</p></div>
        <div class="card"><h3>🔑 Private rooms</h3><p class="muted">Room ID and password stay hidden until 10 minutes before each match, then they are one tap away with copy buttons.</p></div>
        <div class="card"><h3>🏆 Fair points</h3><p class="muted">Placement points + kills, tie-breakers by Booyah, total kills and last placement. First to 110 points can take a Booyah.</p></div>
      </div>
    </section>

    <section class="section">
      <div class="card rules-teaser">
        <div>
          <h3>📜 Rules before you play</h3>
          <p class="muted">Every BR and CS e-sports page includes the full rule sheet: FAQ, point table,
            tie-breakers, team rules, punishments and the official declaration.</p>
        </div>
        <a class="btn btn-primary" href="/rules">Read the rules</a>
      </div>
    </section>

    <div class="footer-note">
      <p>BOOYAH! TOURNAMENT – FAIR PLAY, PLAY TO WIN! 🔥</p>
    </div>
    """
    return page_shell("Home", content, user)


def page_login(conn, error=""):
    content = f"""
    <div class="auth-wrap">
      <div class="card auth-card">
        <h2>Welcome back</h2>
        <p class="muted">Login to join tournaments, manage your wallet and see room details.</p>
        {f'<div class="alert err">{e(error)}</div>' if error else ''}
        <form method="post" action="/login" class="stack">
          <label class="field"><span>Username</span>
            <input class="input" name="username" autocomplete="username" required autofocus>
          </label>
          <label class="field"><span>Password</span>
            <input class="input" type="password" name="password" autocomplete="current-password" required>
          </label>
          <button class="btn btn-primary btn-lg btn-block" type="submit">Login</button>
        </form>
        <p class="center small muted" style="margin-top:16px">No account? <a href="/register">Create one</a></p>
      </div>
    </div>
    """
    return page_shell("Login", content, None)


def page_register(conn, error="", form=None):
    form = form or {}
    content = f"""
    <div class="auth-wrap">
      <div class="card auth-card">
        <h2>Create account</h2>
        <p class="muted">Start with a free wallet. Add money when you want to join a paid match.</p>
        {f'<div class="alert err">{e(error)}</div>' if error else ''}
        <form method="post" action="/register" class="stack">
          <div class="grid two">
            <label class="field"><span>Username *</span>
              <input class="input" name="username" value="{e(form.get('username',''))}" required minlength="3" maxlength="20">
            </label>
            <label class="field"><span>Password *</span>
              <input class="input" type="password" name="password" required minlength="5">
            </label>
            <label class="field"><span>Full name</span>
              <input class="input" name="name" value="{e(form.get('name',''))}" maxlength="40">
            </label>
            <label class="field"><span>In-game name (IGN) *</span>
              <input class="input" name="ign" value="{e(form.get('ign',''))}" required maxlength="30">
            </label>
            <label class="field"><span>Free Fire UID *</span>
              <input class="input" name="uid" value="{e(form.get('uid',''))}" required inputmode="numeric" maxlength="12">
            </label>
            <label class="field"><span>Phone (optional)</span>
              <input class="input" name="phone" value="{e(form.get('phone',''))}" maxlength="20">
            </label>
          </div>
          <button class="btn btn-primary btn-lg btn-block" type="submit">Sign up</button>
        </form>
        <p class="center small muted" style="margin-top:16px">Already have an account? <a href="/login">Login</a></p>
      </div>
    </div>
    """
    return page_shell("Sign up", content, None)


def page_dashboard(conn, user):
    entries = db.q(
        conn,
        """
        SELECT en.*, s.id AS sector_id, s.name AS sector_name, s.type, s.mode, s.fee,
               t.id AS tournament_id, t.name AS tournament_name, t.game,
               (SELECT GROUP_CONCAT(ign, ' | ') FROM (
                    SELECT json_extract(value, '$.ign') AS ign FROM json_each(en.players_json)
               )) AS player_igns
          FROM entries en
          JOIN sectors s ON s.id = en.sector_id
          JOIN tournaments t ON t.id = s.tournament_id
         WHERE en.user_id = ? AND en.status = 'joined'
         ORDER BY en.joined_at DESC
        """,
        (user["id"],),
    )
    topups = db.q(
        conn,
        "SELECT * FROM topups WHERE user_id = ? ORDER BY id DESC LIMIT 20",
        (user["id"],),
    )
    pending = db.one(
        conn,
        "SELECT COUNT(*) AS c FROM topups WHERE user_id = ? AND status = 'pending'",
        (user["id"],),
    )["c"]
    spent = db.one(
        conn,
        "SELECT COALESCE(SUM(fee_paid), 0) AS total FROM entries WHERE user_id = ? AND status = 'joined'",
        (user["id"],),
    )["total"]

    sector_cache = {}

    def entry_badge(en):
        sid = en["sector_id"]
        if sid not in sector_cache:
            s = db.one(conn, "SELECT * FROM sectors WHERE id = ?", (sid,))
            sector_cache[sid] = (s, sector_matches(conn, sid)) if s else (None, [])
        s, ms = sector_cache[sid]
        if not s:
            return '<span class="tag">Joined</span>'
        return badge(sector_status(s, ms, db.now()))

    entry_cards = []
    for en in entries:
        entry_cards.append(
            f"""
            <div class="card entry-card">
              <div class="card-head">
                <span class="tag">{'🔥 BR' if en['game'] == 'br' else '🎯 CS'}</span>
                {entry_badge(en)}
              </div>
              <h3>{e(en['team_name'])}</h3>
              <p class="muted small">{e(en['tournament_name'])} • {e(en['sector_name'])}</p>
              <p class="small">{e(en['player_igns'] or '—')}</p>
              <div class="mini-stats"><span><b>{money(en['fee'])}</b> fee</span><span><b>{len(players_json(en))}</b> players</span></div>
              <a class="btn btn-sm btn-ghost" href="/tournament/{en['tournament_id']}/sector/{en['sector_id']}">Open sector</a>
            </div>
            """
        )

    topup_rows = []
    for tp in topups:
        status_label = {"pending": "🕒 Pending", "approved": "✅ Approved", "rejected": "❌ Rejected"}.get(tp["status"], tp["status"])
        topup_rows.append(
            "<tr>"
            f"<td>#{tp['id']}</td><td>{money(tp['amount'])}</td><td>{e(tp['method'])}</td>"
            f"<td class='small'>{e(tp['trxid'] or '—')}</td>"
            f"<td>{status_label}</td><td class='muted small'>{fmt_created(tp['created_at'])}</td>"
            "</tr>"
        )

    content = f"""
    <section class="section-head">
      <div><h2>Dashboard</h2><p class="muted">Welcome back, {e(user['name'] or user['username'])}.</p></div>
      <a class="btn btn-primary" href="/topup">+ Add money</a>
    </section>

    <div class="grid three">
      <div class="card wallet-card">
        <span class="muted small">Wallet balance</span>
        <div class="wallet-amount">{money(user['balance'])}</div>
        <p class="tiny muted">Entry fees are deducted automatically when you join.</p>
        <div class="row-btns">
          <a class="btn btn-sm btn-primary" href="/topup">Top up</a>
          <a class="btn btn-sm btn-ghost" href="/profile">Profile</a>
        </div>
      </div>
      <div class="card">
        <h3>My teams</h3>
        <div class="stat-grid">
          <div><b>{len(entries)}</b><span class="muted small">joined sectors</span></div>
          <div><b>{money(spent)}</b><span class="muted small">total fees paid</span></div>
          <div><b>{pending}</b><span class="muted small">pending top-ups</span></div>
        </div>
      </div>
      <div class="card">
        <h3>Quick actions</h3>
        <div class="stack tight">
          <a class="btn btn-sm btn-ghost" href="/tournaments">Browse tournaments</a>
          <a class="btn btn-sm btn-ghost" href="/leaderboard">View leaderboard</a>
          <a class="btn btn-sm btn-ghost" href="/rules">Read rules</a>
        </div>
      </div>
    </div>

    <section class="section">
      <div class="section-head"><h2>My joined teams</h2></div>
      {''.join(entry_cards) or '<div class="card muted">You have not joined any tournament yet. <a href="/tournaments">Browse tournaments</a>.</div>'}
    </section>

    <section class="section">
      <div class="section-head"><h2>Top-up history</h2></div>
      <div class="card table-wrap">
        <table class="table">
          <thead><tr><th>#</th><th>Amount</th><th>Method</th><th>TrxID</th><th>Status</th><th>Date</th></tr></thead>
          <tbody>{''.join(topup_rows) or '<tr><td colspan="6" class="muted">No top-up requests yet.</td></tr>'}</tbody>
        </table>
      </div>
    </section>

    <div class="section">{rules_block("📜 Quick rules (full rules on the Rules page)")}</div>
    """
    return page_shell("Dashboard", content, user, active="dashboard")


def page_profile(conn, user, error=""):
    content = f"""
    <div class="section-head"><div><h2>Profile</h2><p class="muted">Update your IGN, UID and contact details.</p></div></div>
    <div class="grid two">
      <div class="card">
        {f'<div class="alert err">{e(error)}</div>' if error else ''}
        <form method="post" action="/profile" class="stack">
          <div class="grid two">
            <label class="field"><span>Username</span><input class="input" value="{e(user['username'])}" disabled></label>
            <label class="field"><span>Full name</span>
              <input class="input" name="name" value="{e(user['name'])}" maxlength="40">
            </label>
            <label class="field"><span>In-game name (IGN)</span>
              <input class="input" name="ign" value="{e(user['ign'])}" maxlength="30">
            </label>
            <label class="field"><span>Free Fire UID</span>
              <input class="input" name="uid" value="{e(user['uid'])}" maxlength="12" inputmode="numeric">
            </label>
            <label class="field"><span>Phone</span>
              <input class="input" name="phone" value="{e(user['phone'])}" maxlength="20">
            </label>
            <label class="field"><span>New password (leave blank to keep)</span>
              <input class="input" type="password" name="password" minlength="5" autocomplete="new-password">
            </label>
          </div>
          <button class="btn btn-primary" type="submit">Save changes</button>
        </form>
        <p class="tiny muted" style="margin-top:12px">Changing your IGN/UID updates your profile. Existing teams keep the player details submitted at join time.</p>
      </div>
      <div class="card">
        <h3>Account info</h3>
        <table class="table compact">
          <tbody>
            <tr><th>User ID</th><td>#{user['id']}</td></tr>
            <tr><th>Member since</th><td>{fmt_created(user['created_at'])}</td></tr>
            <tr><th>Wallet</th><td><b>{money(user['balance'])}</b></td></tr>
            <tr><th>Status</th><td>{'Banned' if user['is_banned'] else 'Active'}</td></tr>
          </tbody>
        </table>
        <a class="btn btn-sm btn-ghost btn-block" href="/dashboard" style="margin-top:12px">Back to dashboard</a>
      </div>
    </div>
    """
    return page_shell("Profile", content, user, active="profile")


def page_topup(conn, user, error=""):
    history = db.q(
        conn,
        "SELECT * FROM topups WHERE user_id = ? ORDER BY id DESC LIMIT 50",
        (user["id"],),
    )
    rows = []
    for tp in history:
        status_label = {"pending": "🕒 Pending", "approved": "✅ Approved", "rejected": "❌ Rejected"}.get(tp["status"], tp["status"])
        rows.append(
            "<tr>"
            f"<td>#{tp['id']}</td><td>{money(tp['amount'])}</td><td>{e(tp['method'])}</td>"
            f"<td class='small'>{e(tp['trxid'] or '—')}</td><td>{status_label}</td>"
            f"<td class='muted small'>{fmt_created(tp['created_at'])}</td>"
            "</tr>"
        )
    content = f"""
    <div class="section-head"><div><h2>Add money</h2><p class="muted">Send money, then submit a request. Admin verifies before crediting.</p></div></div>
    <div class="grid two">
      <div class="card">
        <h3>📱 Send money to</h3>
        <div class="big-number">01331144063</div>
        <p class="muted">You can send via <b>bKash, Nagad, Rocket or Upay</b>. Send exactly the amount you want added to your wallet.</p>
        <ol class="rules-list">
          <li>Open bKash / Nagad / Rocket / Upay and send money to <b>01331144063</b>.</li>
          <li>Note the transaction (TrxID) or reference number.</li>
          <li>Submit the request below with amount, method and TrxID.</li>
          <li>Wait for admin approval. Your wallet is credited only after approval.</li>
        </ol>
        {f'<div class="alert err">{e(error)}</div>' if error else ''}
        <form method="post" action="/topup" class="stack">
          <div class="grid two">
            <label class="field"><span>Amount (Tk) *</span>
              <input class="input" name="amount" type="number" min="1" step="1" required placeholder="50">
            </label>
            <label class="field"><span>Method *</span>
              <select class="input" name="method">
                <option>bKash</option><option>Nagad</option><option>Rocket</option><option>Upay</option>
              </select>
            </label>
            <label class="field"><span>TrxID / reference *</span>
              <input class="input" name="trxid" maxlength="60" required placeholder="e.g. 8f3k2j9a">
            </label>
            <label class="field"><span>Note (optional)</span>
              <input class="input" name="note" maxlength="120" placeholder="Anything for admin">
            </label>
          </div>
          <button class="btn btn-primary btn-lg" type="submit">Submit top-up request</button>
        </form>
      </div>
      <div class="card">
        <h3>Request history</h3>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>#</th><th>Amount</th><th>Method</th><th>TrxID</th><th>Status</th><th>Date</th></tr></thead>
            <tbody>{''.join(rows) or '<tr><td colspan="6" class="muted">No requests yet.</td></tr>'}</tbody>
          </table>
        </div>
        <p class="tiny muted" style="margin-top:12px">Requests are not money yet. Only approved requests are added to your wallet.</p>
      </div>
    </div>
    """
    return page_shell("Add money", content, user, active="dashboard")


def page_leaderboard(conn):
    rows = db.q(
        conn,
        """
        SELECT s.id AS sector_id, s.name AS sector_name, s.type, s.mode,
               t.id AS tournament_id, t.name AS tournament_name, t.game,
               (SELECT COUNT(*) FROM entries e WHERE e.sector_id = s.id AND e.status = 'joined') AS joined,
               (SELECT COALESCE(SUM(r.points), 0) FROM results r
                  JOIN entries e2 ON e2.id = r.entry_id
                  JOIN matches m3 ON m3.id = r.match_id
                 WHERE m3.sector_id = s.id AND e2.status = 'joined') AS points
          FROM sectors s JOIN tournaments t ON t.id = s.tournament_id
         ORDER BY points DESC, s.name ASC
        """,
    )
    cards = []
    for r in rows[:60]:
        cards.append(
            f"""<div class="card leader-card">
              <div class="card-head">
                <span class="tag">{'🔥 BR' if r['game'] == 'br' else '🎯 CS'}</span>
                <span class="muted small">{e(r['sector_name'])}</span>
              </div>
              <h3>{e(r['tournament_name'])}</h3>
              <div class="mini-stats"><span><b>{r['points']}</b> pts</span><span><b>{r['joined']}</b> teams</span></div>
              <a class="btn btn-sm btn-ghost btn-block" href="/tournament/{r['tournament_id']}/sector/{r['sector_id']}">Open sector</a>
            </div>"""
        )
    content = f"""
    <section class="section-head"><div><h2>Leaderboard</h2><p class="muted">All sectors ranked by total points earned from results.</p></div></section>
    <div class="grid three">{''.join(cards) or '<div class="card muted">No results yet.</div>'}</div>
    <div class="section">{rules_block("📜 Rules and scoring")}</div>
    """
    return page_shell("Leaderboard", content, None, active="leaderboard")


def page_rules(conn):
    content = f"""
    <div class="section-head"><div><h2>Tournament rules</h2><p class="muted">Read before joining. These rules apply to every BR and CS e-sports sector.</p></div></div>
    {RULES_HTML}
    """
    return page_shell("Rules", content, None, active="rules")


def fmt_created(ts):
    from ui_layout import fmt_time

    return fmt_time(ts)