#!/usr/bin/env python3
"""End-to-end smoke test for the split BOOYAH sites.

Runs against an EMPTY database: it creates its own tournaments/sectors through the
admin site, then exercises the player site. Player site :8000, admin site :8001.
"""
import http.cookiejar
import json
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

BASE = "http://127.0.0.1:8000"
ADMIN = "http://127.0.0.1:8001"
DB = "/data/data/com.termux/files/home/booyah-tournament/tournament.db"
ADMIN_PASSWORD = "Adm1n@BOOYAH#2026"
PASS = 0
FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}  {extra}")


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def req(self, path, data=None, base=BASE):
        if data is not None:
            data = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(base + path, data=data)
        try:
            resp = self.opener.open(req, timeout=10)
            return resp.getcode(), resp.geturl(), resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as ex:
            return ex.code, ex.geturl(), ex.read().decode("utf-8", "replace")


def balance(html):
    m = re.search(r"wallet-amount\">Tk\s*([\d,]+)", html)
    return int(m.group(1).replace(",", "")) if m else None


def register(c, username, password="test123", ign=None, uid=None):
    return c.req("/register", {
        "username": username,
        "password": password,
        "name": username.title(),
        "ign": ign or (username.upper() + "IGN"),
        "uid": uid or "777000001",
        "phone": "",
    })


def main():
    suffix = datetime.now().strftime("%H%M%S")
    admin = Client()
    user = Client()
    other = Client()

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # --- admin site is separate and password-only ---
    code, url, html = admin.req("/login", {"password": "wrong-password"}, base=ADMIN)
    check("admin rejects wrong password", code == 401, code)

    code, url, html = admin.req("/login", {"password": ADMIN_PASSWORD}, base=ADMIN)
    check("admin login with fixed password", code == 200 and "Overview" in html, url)

    code, url, html = admin.req("/?tab=tournaments", base=ADMIN)
    check("admin single page has tournaments tab", code == 200 and "Create tournament" in html)
    code, url, html = admin.req("/admin/tournaments", base=ADMIN)
    check("old admin URLs do not exist", code == 404, code)

    # --- user site has no admin control ---
    code, url, html = user.req("/admin")
    check("user site /admin is not available", code == 404, code)
    code, url, html = user.req("/")
    check("user footer has no admin link", 'href="/admin"' not in html)

    # --- create tournaments through the admin site (empty DB) ---
    code, url, html = admin.req("/action", {
        "tab": "tournaments", "action": "create_tournament",
        "game": "br", "name": "Smoke BR Tournament",
        "subtitle": "Smoke test", "prize": "Tk 1000",
    }, base=ADMIN)
    check("admin creates BR tournament on single page", code == 200 and "Tournament created" in html, url)
    br_id = conn.execute(
        "SELECT id FROM tournaments WHERE name='Smoke BR Tournament'"
    ).fetchone()["id"]
    br_free = conn.execute(
        "SELECT id FROM sectors WHERE tournament_id=? AND code='free'", (br_id,)
    ).fetchone()["id"]

    code, url, html = admin.req("/action", {
        "tab": "tournaments", "action": "create_tournament",
        "game": "cs", "name": "Smoke CS Tournament",
        "subtitle": "Smoke test", "prize": "Tk 800",
    }, base=ADMIN)
    check("admin creates CS tournament on single page", code == 200 and "Tournament created" in html, url)
    cs_id = conn.execute(
        "SELECT id FROM tournaments WHERE name='Smoke CS Tournament'"
    ).fetchone()["id"]
    cs_duo = conn.execute(
        "SELECT id FROM sectors WHERE tournament_id=? AND code='esports_duo'", (cs_id,)
    ).fetchone()["id"]

    # --- one account per device ---
    first = f"dev{suffix}"
    code, url, html = register(user, first)
    check("first account on device", code == 200 and "Dashboard" in html, url)
    code, url, html = register(user, f"dev2{suffix}")
    check("second account blocked on same device", code == 400 and "already registered" in html, url)
    code, url, html = register(other, f"dev3{suffix}")
    check("new device can register", code == 200 and "Dashboard" in html, url)

    # --- wallet + top-up + admin approval ---
    code, url, html = user.req("/topup", {"amount": "300", "method": "bKash", "trxid": "SMOKE123", "note": "smoke"})
    check("top-up request submitted", code == 200 and "Pending" in html, url)
    topup = conn.execute(
        "SELECT * FROM topups WHERE user_id = (SELECT id FROM users WHERE username=?) ORDER BY id DESC LIMIT 1",
        (first,),
    ).fetchone()
    check("top-up is pending", topup is not None and topup["status"] == "pending")

    code, url, html = admin.req("/action", {
        "tab": "topups", "action": "approve_topup", "topup_id": str(topup["id"]),
    }, base=ADMIN)
    check("admin approves top-up on single page", code == 200 and "Approved" in html, url)
    code, url, html = user.req("/dashboard")
    check("wallet credited after approval", balance(html) == 300, balance(html))

    # --- CS esports duo join with roles ---
    code, url, html = user.req(f"/tournament/{cs_id}/sector/{cs_duo}/join", {
        "team_name": "Smoke Esports Duo",
        "p0_ign": "SmokeMain", "p0_uid": "777100001", "p0_role": "Rusher",
        "p1_ign": "SmokeBackup", "p1_uid": "777100002", "p1_role": "Supporter",
        "p2_ign": "SmokeThird", "p2_uid": "777100003", "p2_role": "Sniper",
    })
    check("CS duo join with 3 players + roles", code == 200 and "Joined CS Esports Duo" in html, url)
    code, url, html = user.req("/dashboard")
    check("entry fee deducted (300-80)", balance(html) == 220, balance(html))
    entry = conn.execute(
        "SELECT * FROM entries WHERE team_name='Smoke Esports Duo' AND status='joined'"
    ).fetchone()
    check("entry saved with 3 players", entry is not None and len(json.loads(entry["players_json"])) == 3)

    # --- admin adds a match and enters results ---
    start = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    end = (datetime.now() + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    code, url, html = admin.req("/action", {
        "tab": "tournaments", "action": "add_match",
        "tournament_id": str(cs_id), "sector_id": str(cs_duo),
        "name": "Smoke Test Match", "map": "Mirage",
        "start": start, "end": end, "room_id": "123456", "room_pass": "smoke123",
    }, base=ADMIN)
    check("admin adds match on single page", code == 200 and "Match created" in html, url)
    match = conn.execute("SELECT * FROM matches WHERE name='Smoke Test Match'").fetchone()
    check("match saved with room details", match is not None and match["room_id"] == "123456")

    entries = conn.execute(
        "SELECT id FROM entries WHERE sector_id=? AND status='joined' ORDER BY id",
        (cs_duo,),
    ).fetchall()
    data = {"tab": "results", "action": "save_results", "match_id": str(match["id"])}
    for en in entries:
        if en["id"] == entry["id"]:
            data[f"placement_{en['id']}"] = "1"
            data[f"kills_{en['id']}"] = "10"
            data[f"booyah_{en['id']}"] = "1"
        else:
            data[f"placement_{en['id']}"] = "3"
            data[f"kills_{en['id']}"] = "2"
            data[f"booyah_{en['id']}"] = "0"
    code, url, html = admin.req("/action", data, base=ADMIN)
    check("admin saves results on single page", code == 200 and "Results saved" in html, url)
    res = conn.execute(
        "SELECT points FROM results WHERE match_id=? AND entry_id=?",
        (match["id"], entry["id"]),
    ).fetchone()
    check("points = placement + kills", res is not None and res["points"] == 22, res["points"] if res else None)

    code, url, html = user.req(f"/tournament/{cs_id}/sector/{cs_duo}")
    check("user leaderboard shows smoke team + points", "Smoke Esports Duo" in html and ">22<" in html)
    check("room password hidden before reveal", "smoke123" not in html)

    # --- user cannot reach admin even with a user session ---
    code, url, html = user.req("/admin/match/1")
    check("user blocked from admin path", code == 404, code)
    code, url, html = user.req("/", base=ADMIN)
    check("user session does not open admin site", code == 200 and "Admin login" in html, url)

    # --- profile + free sector ---
    code, url, html = user.req("/profile", {
        "name": "Smoke User Updated", "ign": "SmokeIgn2", "uid": "777000012",
        "phone": "", "password": "",
    })
    check("profile update works", code == 200 and ("Smoke User Updated" in html or "Profile updated" in html), url)
    code, url, html = user.req(f"/tournament/{br_id}/sector/{br_free}/join", {
        "team_name": "Smoke Free Team", "p0_ign": "SmokeFree", "p0_uid": "777100999",
    })
    check("free sector join works", code == 200 and "Joined BR Free Match" in html, url)

    # --- settings action persists ---
    code, url, html = admin.req("/action", {"tab": "settings", "action": "update_reveal", "minutes": "7"}, base=ADMIN)
    check("admin saves reveal setting", code == 200 and "Room reveal setting saved" in html, url)
    val = conn.execute("SELECT v FROM settings WHERE k='reveal_minutes'").fetchone()[0]
    check("reveal setting persisted", val == "7", val)

    conn.close()
    print(f"\n{PASS} passed, {FAIL} failed")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
