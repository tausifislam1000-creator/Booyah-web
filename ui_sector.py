"""Tournament list, tournament hub, and the per-sector page with join form."""
import db
from ui_layout import (
    badge,
    countdown,
    e,
    fmt_short,
    fmt_time,
    match_status,
    money,
    page_shell,
    player_lines,
    players_json,
    room_block,
    rules_block,
    sector_counts,
    sector_matches,
    sector_status,
    tournament_status,
)
from rules import RULES_HTML

PLAYER_SLOTS = {
    "solo": [(1, "Main")],
    "duo": [(1, "Main 1"), (2, "Main 2"), (3, "Backup")],
    "squad": [(1, "Main 1"), (2, "Main 2"), (3, "Main 3"), (4, "Main 4"), (5, "Backup")],
    "free": [(1, "Main")],
}

ROLES = [
    "Rusher", "Supporter", "Sniper", "Riffle", "Assaulter",
    "Manager", "Coach", "Bomber", "Zone Pusher",
]


def tournament_view(conn, tid):
    t = db.one(conn, "SELECT * FROM tournaments WHERE id = ?", (tid,))
    if not t:
        return None
    sectors = db.q(conn, "SELECT * FROM sectors WHERE tournament_id = ? ORDER BY id", (tid,))
    matches_by_sector = {s["id"]: sector_matches(conn, s["id"]) for s in sectors}
    status = tournament_status(t, sectors, matches_by_sector, db.now())
    return {"tournament": t, "sectors": sectors, "matches_by_sector": matches_by_sector, "status": status}


def _next_match(matches):
    now = db.now()
    upcoming = [m for m in matches if m["start_epoch"] > now]
    if upcoming:
        return min(upcoming, key=lambda m: m["start_epoch"])
    ended = [m for m in matches if m["start_epoch"] <= now]
    return ended[0] if ended else None


def _sector_progress(conn, sector):
    joined = sector_counts(conn, sector["id"])
    return joined, max(0, int(sector["capacity"]) - joined)


def page_tournaments(conn, user):
    tournaments = db.q(
        conn,
        "SELECT * FROM tournaments ORDER BY id DESC",
    )
    cards = []
    for t in tournaments:
        view = tournament_view(conn, t["id"])
        sectors = view["sectors"]
        matches = [m for ms in view["matches_by_sector"].values() for m in ms]
        nxt = _next_match(matches)
        cards.append(
            f"""
            <div class="card tournament-card">
              <div class="card-head">{badge(view['status'])}
                <span class="tag">{'🔥 FREE FIRE' if t['game'] == 'br' else '🎯 COUNTER-STRIKE'}</span>
              </div>
              <h3>{e(t['name'])}</h3>
              <p class="muted">{e(t['subtitle'])}</p>
              <div class="mini-stats">
                <span><b>{len(sectors)}</b> sectors</span>
                <span><b>{len(matches)}</b> matches</span>
                <span><b>{e(t['prize'] or '—')}</b> prize</span>
              </div>
              <p class="small">{'🎯 Next: ' + e(nxt['map']) + ' — ' + e(nxt['name']) + ' • ' + e(nxt['start_epoch'] and fmt_short(nxt['start_epoch'])) if nxt else '<span class="muted">No matches scheduled.</span>'}</p>
              <a class="btn btn-primary btn-block" href="/tournament/{t['id']}">Open tournament</a>
            </div>
            """
        )
    content = f"""
    <section class="section-head">
      <div><h2>Tournaments</h2><p class="muted">Free Fire BR sectors and Counter-Strike e-sports / headshot sectors.</p></div>
      <a class="btn btn-ghost" href="/rules">Read rules</a>
    </section>
    <div class="grid two">{''.join(cards) or '<div class="card muted">No tournaments are scheduled yet.</div>'}</div>
    <div class="section">{rules_block('📜 Rules before you join')}</div>
    """
    return page_shell("Tournaments", content, user, active="tournaments")


def page_tournament(conn, user, tid):
    view = tournament_view(conn, tid)
    if not view:
        return page_shell("Not found", '<div class="card">Tournament not found. <a href="/tournaments">Back</a></div>', user)

    t = view["tournament"]
    sector_cards = []
    for s in view["sectors"]:
        matches = view["matches_by_sector"].get(s["id"], [])
        joined, left = _sector_progress(conn, s)
        nxt = _next_match(matches)
        maps = " → ".join(e(m["map"]) for m in matches[:4]) or "<span class='muted'>No maps yet</span>"
        if len(matches) > 4:
            maps += f" … (+{len(matches) - 4} more)"
        slots_left = f'<b>{left}</b> left' if left > 0 else '<b class="bad-text">Sold out</b>'
        fee = money(s["fee"]) if s["fee"] else "Free"
        cta = f'<a class="btn btn-primary btn-block" href="/tournament/{tid}/sector/{s["id"]}">Open sector</a>'
        if s["type"] == "free" and not s["fee"]:
            cta = f'<a class="btn btn-primary btn-block" href="/tournament/{tid}/sector/{s["id"]}">Join free practice</a>'
        sector_cards.append(
            f"""
            <div class="card sector-card">
              <div class="card-head">
                {badge(sector_status(s, matches, db.now()))}
                {'<span class="badge cs">🎮 E-SPORTS</span>' if s['mode'] == 'esports' else '<span class="badge head">🎯 HEADSHOT</span>' if s['mode'] == 'headshot' else '<span class="badge ff">🔥 BR</span>'}
              </div>
              <h3>{e(s['name'])}</h3>
              <p class="small muted">{s['type'].upper()} • {s['player_count']} player slots • {fee}</p>
              <div class="mini-stats">
                <span><b>{joined}/{s['capacity']}</b> teams</span>
                <span><b>{slots_left}</b></span>
              </div>
              <p class="small">🗺️ {maps}</p>
              {f"<p class='small'>⏳ {e(nxt['name'])} • {e(nxt['map'])} • " + fmt_short(nxt['start_epoch']) + "</p>" if nxt else '<p class="small muted">No match scheduled.</p>'}
              {cta}
            </div>
            """
        )

    content = f"""
    <a class="back-link" href="/tournaments">← All tournaments</a>
    <section class="hero hero-compact">
      <div class="hero-in">
        <div class="hero-copy">
          <div class="card-head">
            <span class="tag">{'🔥 FREE FIRE' if t['game'] == 'br' else '🎯 COUNTER-STRIKE'}</span>
            {badge(view['status'])}
          </div>
          <h1>{e(t['name'])}</h1>
          <p class="lead">{e(t['subtitle'])}</p>
          <div class="hero-meta">
            <span>🏆 Prize: {e(t['prize'] or '—')}</span>
            <span>🗺️ {sum(len(v) for v in view['matches_by_sector'].values())} matches</span>
            <span>👥 {len(view['sectors'])} sectors</span>
          </div>
        </div>
        <div class="hero-panel">
          <div class="hero-note">
            <strong>How points work</strong>
            <p class="muted">Position points + 1 point per elimination. Tie-breakers: Booyah → total kills → last placement.
              First team to 110 points can take a Booyah.</p>
            <a class="btn btn-sm btn-ghost" href="/rules">Full rules</a>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head"><h2>Sectors</h2><span class="muted small">Pick a mode and team size</span></div>
      <div class="grid two">{''.join(sector_cards)}</div>
    </section>

    <div class="section">
      <div class="card">
        <h3>Tournament leaderboards</h3>
        <p class="muted">Each sector has its own ranking based on total points across all its matches.</p>
        <a class="btn btn-sm btn-ghost" href="/leaderboard">View all sectors</a>
      </div>
    </div>
    <div class="section">{rules_block('📜 Full tournament rules (read before joining)')}</div>
    """
    return page_shell(t["name"], content, user, active="tournaments")


def page_sector(conn, user, tid, sid, error=None, ok=None):
    view = tournament_view(conn, tid)
    if not view:
        return page_shell("Not found", '<div class="card">Tournament not found.</div>', user)
    sector = None
    for s in view["sectors"]:
        if s["id"] == sid:
            sector = s
            break
    if not sector:
        return page_shell("Not found", '<div class="card">Sector not found. <a href="/tournaments">Back</a></div>', user)

    t = view["tournament"]
    matches = view["matches_by_sector"].get(sid, [])
    entries = db.q(
        conn,
        "SELECT e.*, u.ign AS owner_ign, u.username FROM entries e JOIN users u ON u.id = e.user_id "
        "WHERE e.sector_id = ? AND e.status = 'joined' ORDER BY e.joined_at ASC",
        (sid,),
    )
    leaders = db_leaderboard(conn, sid)
    joined, left = _sector_progress(conn, sector)
    my_entry = None
    if user:
        my_entry = db.one(
            conn,
            "SELECT * FROM entries WHERE sector_id = ? AND user_id = ? AND status = 'joined'",
            (sid, user["id"]),
        )
    now = db.now()
    reveal = int(db.get_setting(conn, "reveal_minutes", "10") or 10)
    cs_mode = sector["mode"] in ("esports", "headshot")
    fee = int(sector["fee"])

    # ---- join form ----
    slots = PLAYER_SLOTS.get(sector["type"], PLAYER_SLOTS["solo"])
    player_fields = []
    for idx, (slot_no, label) in enumerate(slots):
        role_select = ""
        if cs_mode:
            options = "".join(
                f'<option value="{e(r)}">{e(r)}</option>' for r in ROLES
            )
            role_select = f'<select class="input" name="p{idx}_role" required><option value="">Select role</option>{options}</select>'
        player_fields.append(
            f"""
            <div class="player-box">
              <div class="player-head"><span class="tag">{e(label)}</span><span class="tiny muted">Slot {slot_no}</span></div>
              <div class="grid two">
                <label class="field"><span>In-game name *</span>
                  <input class="input" name="p{idx}_ign" maxlength="30" required placeholder="IGN">
                </label>
                <label class="field"><span>UID *</span>
                  <input class="input" name="p{idx}_uid" inputmode="numeric" maxlength="12" required placeholder="10-digit UID">
                </label>
              </div>
              {role_select}
            </div>
            """
        )

    if my_entry:
        join_block = f"""
        <div class="card success-card">
          <div class="card-head"><span class="badge live">✅ Registered</span><h3>{e(my_entry['team_name'])}</h3></div>
          <p class="muted">You are registered for this sector. Your entry fee was paid when you joined.</p>
          <p class="small">{player_lines(my_entry)}</p>
          <div class="mini-stats"><span><b>{money(my_entry['fee_paid'])}</b> paid</span><span><b>{len(players_json(my_entry))}</b> players</span></div>
          <p class="tiny muted">Need to change team members? Contact admin before the match starts.</p>
        </div>
        """
    elif not user:
        join_block = f"""
        <div class="card">
          <h3>Join this sector</h3>
          <p class="muted">Login or create an account to register your team.</p>
          <div class="row-btns">
            <a class="btn btn-primary" href="/login">Login</a>
            <a class="btn btn-ghost" href="/register">Sign up</a>
          </div>
        </div>
        """
    elif left <= 0:
        join_block = '<div class="card warn-card"><h3>Sold out</h3><p class="muted">All slots for this sector are filled. Contact admin if you believe this is a mistake.</p></div>'
    else:
        join_block = f"""
        <div class="card join-card">
          <div class="card-head">
            <h3>Join {e(sector['name'])}</h3>
            <span class="price-tag">{money(fee) if fee else 'Free'}</span>
          </div>
          <p class="muted small">
            {'Duo: 2 main players + 1 backup player.' if sector['type'] == 'duo' else
             'Squad: 4 main players + 1 backup player.' if sector['type'] == 'squad' else
             'Solo: 1 main player.'}
            {'CS mode: choose a role for every player.' if cs_mode else ''}
          </p>
          {f'<div class="alert err">{e(error)}</div>' if error else ''}
          {f'<div class="alert ok">{e(ok)}</div>' if ok else ''}
          <form method="post" action="/tournament/{tid}/sector/{sid}/join" class="stack">
            <label class="field"><span>Team name *</span>
              <input class="input" name="team_name" maxlength="40" required placeholder="e.g. Booyah Kings">
            </label>
            <div class="players-head"><span>Team players ({len(slots)})</span><span class="tiny muted">Fee: {money(fee) if fee else 'Free'}</span></div>
            {''.join(player_fields)}
            <button class="btn btn-primary btn-lg btn-block" type="submit">
              {'Join free match' if not fee else 'Join • ' + money(fee) + ' (auto-deducted)'}
            </button>
          </form>
          <p class="tiny muted" style="margin-top:8px">By joining you accept the tournament rules. Entry fee is deducted from your wallet immediately.</p>
        </div>
        """

    # ---- matches / maps ----
    match_cards = []
    for m in matches:
        mstatus = match_status(m, now)
        match_cards.append(
            f"""
            <div class="card match-card">
              <div class="card-head">
                <span class="tag">{e(m['name'])}</span>
                {badge(mstatus)}
              </div>
              <h4>🗺️ {e(m['map'])}</h4>
              <p class="small muted">{fmt_time(m['start_epoch'])} → {fmt_time(m['end_epoch'])}</p>
              {room_block(m, now, bool(user), reveal)}
              {f"<div class='match-countdown'><span class='tiny muted'>{'Time left in match' if mstatus == 'running' else 'Match starts in'}</span>{countdown(m['end_epoch'] if mstatus == 'running' else m['start_epoch'], 'Time left', 'Ended')}</div>" if mstatus != 'ended' else ''}
            </div>
            """
        )
    if not match_cards:
        match_cards = ['<div class="card muted">No matches scheduled in this sector yet. Admin will add maps and timings.</div>']

    # ---- joined teams ----
    team_rows = []
    for en in entries:
        team_rows.append(
            "<tr>"
            f"<td><b>{e(en['team_name'])}</b><br><span class='tiny muted'>{e(en['owner_ign'] or en['username'])}</span></td>"
            f"<td class='small'>{player_lines(en)}</td>"
            f"<td>{len(players_json(en))}</td>"
            f"<td class='muted small'>{fmt_time(en['joined_at'])}</td>"
            "</tr>"
        )

    # ---- leaderboard ----
    leader_rows = []
    for i, l in enumerate(leaders[:50], 1):
        cls = ' class="leader-me"' if (my_entry and user and l["entry_id"] == my_entry["id"]) else ""
        leader_rows.append(
            f"<tr{cls}>"
            f"<td><span class='rank'>{i}</span></td>"
            f"<td><b>{e(l['team_name'])}</b><br><span class='tiny muted'>{e(l['owner_ign'] or l['username'])}</span></td>"
            f"<td class='pts'>{l['points']}</td>"
            f"<td>{l['kills']}</td>"
            f"<td>{l['booyah']}</td>"
            f"<td>{e(l['best_place']) if l['best_place'] else '—'}</td>"
            f"<td>{e(l['last_place']) if l['last_place'] else '—'}</td>"
            "</tr>"
        )

    your_position = None
    if my_entry:
        for l in leaders:
            if l["entry_id"] == my_entry["id"]:
                your_position = l["rank"]
                break

    content = f"""
    <a class="back-link" href="/tournament/{tid}">← {e(t['name'])}</a>
    <section class="hero hero-compact sector-hero">
      <div class="hero-in">
        <div class="hero-copy">
          <div class="card-head">
            {'<span class="badge cs">🎮 E-SPORTS MODE</span>' if sector['mode'] == 'esports' else '<span class="badge head">🎯 HEADSHOT MODE</span>' if sector['mode'] == 'headshot' else '<span class="badge ff">🔥 FREE FIRE</span>'}
            {badge(sector_status(sector, matches, now))}
          </div>
          <h1>{e(sector['name'])}</h1>
          <p class="lead">{e(sector['description'] or ('Solo / Duo / Squad tournament sector.'))}</p>
          <div class="hero-meta">
            <span>💳 Entry: {money(fee) if fee else 'Free'}</span>
            <span>👥 {joined}/{sector['capacity']} teams</span>
            <span>🗺️ {len(matches)} match(es)</span>
            {f"<span>🏅 Your rank: #{your_position}</span>" if your_position else ''}
          </div>
        </div>
        <div class="hero-panel">
          <div class="hero-note">
            <strong>Slot status</strong>
            <div class="slot-bar"><span style="width:{min(100, round(100 * joined / max(1, sector['capacity'])))}%"></span></div>
            <p class="small">{joined} of {sector['capacity']} teams joined • {left} left</p>
            <p class="tiny muted">Room details unlock {reveal} minutes before each match.</p>
          </div>
        </div>
      </div>
    </section>

    <div class="grid two sector-grid">
      <div>
        {join_block}
        <div class="card">
          <div class="card-head"><h3>Leaderboard</h3><span class="tiny muted">Points • kills • Booyah</span></div>
          <div class="table-wrap">
            <table class="table leaderboard-table">
              <thead><tr><th>#</th><th>Team</th><th>Pts</th><th>Kills</th><th>Boy</th><th>Best</th><th>Last</th></tr></thead>
              <tbody>{''.join(leader_rows) or '<tr><td colspan="7" class="muted">No results yet. Join and play to earn points.</td></tr>'}</tbody>
            </table>
          </div>
        </div>
      </div>
      <div>
        <div class="card">
          <h3>Match series / maps</h3>
          <p class="muted small">Every map in this sector's series. Points are collected per match.</p>
          {''.join(match_cards)}
        </div>
        <div class="card">
          <h3>Joined teams ({len(entries)})</h3>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>Team / owner</th><th>Players</th><th>#</th><th>Joined</th></tr></thead>
              <tbody>{''.join(team_rows) or '<tr><td colspan="4" class="muted">No teams joined yet. Be the first!</td></tr>'}</tbody>
            </table>
          </div>
        </div>
        <div class="card mini-info">
          <h3>Scoring quick view</h3>
          <ul class="rules-list">
            <li>1st 12 • 2nd 9 • 3rd 8 • 4th 7 • 5th 6 • 6th 5</li>
            <li>7th 4 • 8th 3 • 9th 2 • 10th 1 • 11th 0 • 12th 0</li>
            <li>Each elimination = 1 point.</li>
            <li>Tie-break: Booyah → total kills → last match placement.</li>
            <li>First to 110 points can take a Booyah.</li>
          </ul>
          <a class="btn btn-sm btn-ghost btn-block" href="/rules">Full rules</a>
        </div>
      </div>
    </div>

    <div class="section">{rules_block('📜 Full in-game rules — every player must follow these')}</div>
    """
    return page_shell(f"{sector['name']} • {t['name']}", content, user, active="tournaments", msg=({"kind": "ok", "text": ok} if ok else None))


def db_leaderboard(conn, sector_id):
    from ui_layout import leaderboard

    return leaderboard(conn, sector_id)