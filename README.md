# BOOYAH TOURNAMENT

A multi-page Free Fire / CS tournament website with a wallet, manual top-up requests,
team registration, private room details, points leaderboards, and a separate
password-protected admin panel.

Built with Python standard library only (`sqlite3` + `http.server`). No pip install.

## Run it

```bash
cd booyah-tournament
python3 app.py          # player site on :8000
python3 admin_app.py    # admin site on :8001 (separate process)
# or start both with:
./run.sh
```

Open:

- Player site: **http://localhost:8000** (no admin controls here at all)
- Admin site: **http://localhost:8001** (a different website, fixed password)

Admin fixed password: `Adm1n@BOOYAH#2026` — no username. Do not share this URL/password
outside the admin. Reset it by editing `ADMIN_PASSWORD` in `admin_app.py`.

The site starts **empty** — no demo accounts or tournaments. Create a tournament in
the admin site (`http://localhost:8001`), then players can register and join.

From another phone/computer on the same network, find the device IP (for example
`ifconfig | grep inet` or `ip addr`) and open `http://<device-ip>:8000`.

The server binds to `0.0.0.0:8000` by default. Change the port with
`PORT=8080 python3 app.py`.

## Reset the database (empty)

```bash
python3 reset_db.py
# then restart the server
```

Or simply delete `tournament.db` and restart; the app recreates it empty, with no
demo accounts, tournaments, matches or results.

## What is included

### Player site

- **Home**, **Tournaments**, tournament hub, per-sector pages, **Leaderboard**, **Rules**.
- **Register / login / logout**, profile edit (name, IGN, UID, phone, password).
- **Wallet** with balance, top-up request form, request history.
- **Top-up flow**: send money to `01331144063` (bKash/Nagad/Rocket/Upay), submit amount +
  method + TrxID, admin approves/rejects. Only approved money reaches the wallet.
- **Join flow**: team name + player IGN/UID. Duo = 2 main + 1 backup (3 players).
  Squad = 4 main + 1 backup (5 players). Solo = 1 player.
- **CS modes** (Esports and Headshot) require a role for every player:
  Rusher, Supporter, Sniper, Riffle, Assaulter, Manager, Coach, Bomber, Zone Pusher.
  Duplicate roles are allowed across a team.
- **Entry fees** are deducted instantly from the wallet: BR Solo 50, Duo 80, Squad 120,
  Free Match 0; CS Solo 50, Duo 80, Squad 120.
- **Tournament status**: Waiting for players / Running / Ended, with countdowns to each
  match start or the remaining match time.
- **Room ID + Password** per match, revealed 10 minutes before the match (configurable in
  Admin → Settings), with Copy buttons. Locked before the reveal window.
- **Leaderboards** per sector and globally: total points, kills, Booyah, best/last
  placement. Ranking order is points → Booyah → kills → last placement (the requested
  tie-breaker rules).
- **Rules** on the dashboard, every sector page, the tournament hub, and the dedicated
  rules page: Bengali FAQ, placement/kill point table, examples, tie-breakers, the
  110-point Booyah rule, team rules, punishments, and the full in-game rule sheet.

### Admin panel — separate website at `http://localhost:8001`

One page (`/?tab=...`) with fixed-password login and six tabs: Overview,
Tournaments, Results, Top-ups, Users, Settings.

- Overview stats and recent top-up requests.
- Create tournaments. Free Fire creates 4 sectors (Solo, Duo, Squad, Free Match);
  Counter-Strike creates 6 sectors (Esports and Headshot × Solo, Duo, Squad).
- Add matches to any sector: map, name, start/end, Room ID, Room password.
- Edit sector fee, team capacity and description.
- Enter results per match: placement, kills and Booyah per team; points are calculated
  automatically (placement points + kills) and saved.
- See all matches and jump straight to result entry.
- Approve/reject top-up requests (approval credits the wallet).
- Ban/unban users.
- Change room-reveal minutes only (the admin password is fixed in `admin_app.py`).

The admin site is a completely separate website and process. The player site has no
admin routes (`/admin` returns 404) and no admin links; a logged-in player cannot
reach the admin panel, and admin uses a separate session cookie.

## Project layout

```
app.py            HTTP server, routing, auth, wallet, join, top-up (player site only)
admin_app.py      Separate admin site on :8001 with fixed password
admin_actions.py  Shared admin action handlers
admin_ui.py       Single-page admin UI (tabs)
db.py             SQLite schema, demo seed, password hashing
ui_layout.py      Player layout, badges, status logic, room blocks, leaderboard SQL
ui_pages.py       Home, login/register, dashboard, profile, top-up, leaderboard, rules
ui_sector.py      Tournaments list, tournament hub, sector page with join form
rules.py          Bengali/English rules content
static/           CSS and JS (countdowns, copy buttons)
smoke_test.py     End-to-end test (30 checks, runs on an empty database)
tournament.db     SQLite database (created on first run)
```

## Test

With both servers running:

```bash
python3 smoke_test.py
```

The smoke test starts from an empty database, creates its own BR/CS tournaments
through the admin site, then covers admin password-only login and the single admin
page, old admin URLs being gone, zero admin controls on the player site, one account
per device, wallet/top-up approval, CS duo join with roles, admin match creation,
result entry and point calculation, leaderboard display, profile edits, free-sector
joins, and reveal-setting persistence.

## Notes

- Payments are manual by design: there is no payment gateway. The admin verifies each
  top-up request before crediting the wallet.
- All amounts are integer Taka.
- This is a self-hosted demo/store build. For a public deployment, put it behind HTTPS,
  add CSRF protection and rate limiting, and back up `tournament.db`.
- Room details are visible to any logged-in user once the reveal window opens
  (locked before that); restrict further if needed.