#!/usr/bin/env python3
"""BOOYAH TOURNAMENT — player site + separate password-protected admin panel.

Standard library only: sqlite3 + http.server. Run:  python3 app.py
"""
import html
import json
import mimetypes
import os
import re
import secrets
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import db
import ui_pages
import ui_sector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
ROLES = {
    "Rusher", "Supporter", "Sniper", "Riffle", "Assaulter",
    "Manager", "Coach", "Bomber", "Zone Pusher",
}
METHODS = {"bKash", "Nagad", "Rocket", "Upay"}
SESSION_DAYS = 7


def now():
    return db.now()


def get_user(conn, user_id):
    return db.one(
        conn,
        "SELECT id, username, password_hash, name, ign, uid, phone, balance, is_banned, created_at "
        "FROM users WHERE id = ?",
        (user_id,),
    )


def get_admin(conn, admin_id):
    return db.one(conn, "SELECT id, username FROM admins WHERE id = ?", (admin_id,))


def make_session(conn, user_id=None, admin_id=None):
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires = now() + SESSION_DAYS * 86400
    db.execute(
        conn,
        "INSERT INTO sessions(token, user_id, admin_id, csrf, created_at, expires_at) VALUES(?,?,?,?,?,?)",
        (token, user_id, admin_id, csrf, now(), expires),
    )
    return token


def read_cookie(handler, name):
    raw = handler.headers.get("Cookie")
    if not raw:
        return None
    for part in raw.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            if k == name:
                return v
    return None


def current_user(conn, handler):
    token = read_cookie(handler, "sid")
    if not token:
        return None
    row = db.one(
        conn,
        "SELECT user_id, expires_at FROM sessions WHERE token = ?",
        (token,),
    )
    if not row or not row["user_id"] or row["expires_at"] < now():
        return None
    return get_user(conn, row["user_id"])


def current_admin(conn, handler):
    token = read_cookie(handler, "aid")
    if not token:
        return None
    row = db.one(conn, "SELECT admin_id, expires_at FROM sessions WHERE token = ?", (token,))
    if not row or not row["admin_id"] or row["expires_at"] < now():
        return None
    return get_admin(conn, row["admin_id"])


def parse_form(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    raw = handler.rfile.read(length).decode("utf-8") if length else ""
    parsed = parse_qs(raw, keep_blank_values=True)
    return {k: v[0] if v else "" for k, v in parsed.items()}


class Handler(BaseHTTPRequestHandler):
    server_version = "BOOYAH/1.0"

    # ---------- helpers ----------
    def _ensure_device(self):
        """Give every browser a device id so one device can only create one account."""
        self._cookies = []
        did = read_cookie(self, "did")
        if not did:
            did = secrets.token_hex(16)
            self._cookies.append(f"did={did}; Path=/; Max-Age={365*86400}; SameSite=Lax")
        self._device_id = did

    def _cookie_headers(self, cookies=None):
        return list(self._cookies) + list(cookies or [])

    def send_html(self, body, status=200, cookies=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for c in self._cookie_headers(cookies):
            self.send_header("Set-Cookie", c)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_redirect(self, location, ok=None, err=None, cookies=None):
        sep = "&" if "?" in location else "?"
        query = ""
        if ok:
            query += f"ok={quote(ok)}"
        if err:
            query += f"{'&' if query else ''}err={quote(err)}"
        if query:
            location = location + sep + query
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        for c in self._cookie_headers(cookies):
            self.send_header("Set-Cookie", c)
        self.end_headers()

    def send_file(self, path):
        safe_path = os.path.abspath(path)
        if not safe_path.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(safe_path):
            self.send_html("Not found", 404)
            return
        ctype = mimetypes.guess_type(safe_path)[0] or "application/octet-stream"
        with open(safe_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for c in self._cookie_headers():
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        sys.stderr.write("[booyah] %s - %s\n" % (self.address_string(), fmt % args))

    # ---------- GET ----------
    def do_GET(self):
        try:
            self.route("GET")
        except Exception as exc:  # keep the server alive on bad input
            sys.stderr.write(f"[booyah] error: {exc}\n")
            try:
                self.send_html("Something went wrong. <a href='/'>Go home</a>", 500)
            except Exception:
                pass

    def do_POST(self):
        try:
            self.route("POST")
        except Exception as exc:
            sys.stderr.write(f"[booyah] error: {exc}\n")
            try:
                self.send_html("Action failed. <a href='/'>Go home</a>", 400)
            except Exception:
                pass

    def route(self, method):
        self._ensure_device()
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        ok_text = qs.get("ok", [None])[0]
        err_text = qs.get("err", [None])[0]

        conn = db.connect()
        try:
            if path == "/static/style.css" or path.startswith("/static/"):
                self.send_file(os.path.join(STATIC_DIR, path[len("/static/"):]))
                return
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return

            user = current_user(conn, self)

            if method == "GET":
                self.route_get(conn, path, user, ok_text, err_text)
            else:
                self.route_post(conn, path, user)
        finally:
            conn.close()

    # ---------- GET routes ----------
    def route_get(self, conn, path, user, ok_text, err_text):
        if path == "/":
            self.send_html(ui_pages.page_home(conn, user))
            return
        if path == "/login":
            self.send_html(ui_pages.page_login(conn, err_text or ""))
            return
        if path == "/register":
            self.send_html(ui_pages.page_register(conn, err_text or ""))
            return
        if path == "/logout":
            token = read_cookie(self, "sid")
            if token:
                db.execute(conn, "DELETE FROM sessions WHERE token = ?", (token,))
            self.send_redirect("/", err="Logged out.", cookies=[f"sid=; Path=/; Max-Age=0; HttpOnly"])
            return
        if path == "/dashboard":
            if not user:
                self.send_redirect("/login", err="Please login first.")
                return
            self.send_html(ui_pages.page_dashboard(conn, user))
            return
        if path == "/profile":
            if not user:
                self.send_redirect("/login", err="Please login first.")
                return
            self.send_html(ui_pages.page_profile(conn, user, err_text or ""))
            return
        if path == "/topup":
            if not user:
                self.send_redirect("/login", err="Please login first.")
                return
            self.send_html(ui_pages.page_topup(conn, user, err_text or ""))
            return
        if path == "/tournaments":
            self.send_html(ui_sector.page_tournaments(conn, user))
            return
        if path == "/leaderboard":
            self.send_html(ui_pages.page_leaderboard(conn))
            return
        if path == "/rules":
            self.send_html(ui_pages.page_rules(conn))
            return

        m = re.match(r"^/tournament/(\d+)$", path)
        if m:
            self.send_html(ui_sector.page_tournament(conn, user, int(m.group(1))))
            return
        m = re.match(r"^/tournament/(\d+)/sector/(\d+)$", path)
        if m:
            tid, sid = int(m.group(1)), int(m.group(2))
            self.send_html(ui_sector.page_sector(conn, user, tid, sid, err_text, ok_text))
            return

        self.send_html("<div class='container card' style='margin-top:40px'><h1>404</h1><p>Page not found.</p><a class='btn btn-primary' href='/'>Home</a></div>", 404)

    # ---------- POST routes ----------
    def route_post(self, conn, path, user):
        form = parse_form(self)

        if path == "/register":
            username = form.get("username", "").strip()
            password = form.get("password", "")
            name = form.get("name", "").strip()
            ign = form.get("ign", "").strip()
            uid = form.get("uid", "").strip()
            phone = form.get("phone", "").strip()
            error = None
            if not (3 <= len(username) <= 20) or not re.match(r"^[A-Za-z0-9_.-]+$", username):
                error = "Username must be 3-20 characters (letters, numbers, _ . -)."
            elif len(password) < 5:
                error = "Password must be at least 5 characters."
            elif not ign or len(ign) > 30:
                error = "Enter a valid in-game name (IGN)."
            elif not uid.isdigit() or not (6 <= len(uid) <= 12):
                error = "Enter a valid Free Fire UID (6-12 digits)."
            elif db.one(conn, "SELECT id FROM users WHERE username = ?", (username,)):
                error = "That username is already taken."
            else:
                device_id = getattr(self, "_device_id", None)
                if device_id and db.one(conn, "SELECT id FROM users WHERE device_id = ?", (device_id,)):
                    error = "This device is already registered to another account. Please login instead."
            if error:
                self.send_html(ui_pages.page_register(conn, error, form), status=400)
                return
            device_id = getattr(self, "_device_id", None)
            cur = db.execute(
                conn,
                "INSERT INTO users(username, password_hash, name, ign, uid, phone, device_id, balance, is_banned, created_at) "
                "VALUES(?,?,?,?,?,?,?,0,0,?)",
                (username, db.hash_password(password), name, ign, uid, phone, device_id, now()),
            )
            token = make_session(conn, user_id=cur)
            self.send_redirect("/dashboard", ok="Account created. Add money to join a paid match.",
                               cookies=[f"sid={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS*86400}"])
            return

        if path == "/login":
            username = form.get("username", "").strip()
            password = form.get("password", "")
            row = db.one(conn, "SELECT * FROM users WHERE username = ?", (username,))
            if not row or not db.verify_password(password, row["password_hash"]):
                self.send_html(ui_pages.page_login(conn, "Invalid username or password."), status=401)
                return
            if row["is_banned"]:
                self.send_html(ui_pages.page_login(conn, "This account is banned. Contact admin."), status=403)
                return
            token = make_session(conn, user_id=row["id"])
            self.send_redirect("/dashboard", ok="Welcome back!",
                               cookies=[f"sid={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS*86400}"])
            return

        if path == "/logout":
            token = read_cookie(self, "sid")
            if token:
                db.execute(conn, "DELETE FROM sessions WHERE token = ?", (token,))
            self.send_redirect("/", err="Logged out.", cookies=[f"sid=; Path=/; Max-Age=0; HttpOnly"])
            return

        if path == "/profile":
            if not user:
                self.send_redirect("/login", err="Please login first.")
                return
            name = form.get("name", "").strip()
            ign = form.get("ign", "").strip()
            uid = form.get("uid", "").strip()
            phone = form.get("phone", "").strip()
            password = form.get("password", "")
            error = None
            if len(name) > 40:
                error = "Name is too long."
            if len(ign) > 30:
                error = "IGN is too long."
            if uid and (not uid.isdigit() or not (6 <= len(uid) <= 12)):
                error = "Enter a valid UID (6-12 digits)."
            if password and len(password) < 5:
                error = "Password must be at least 5 characters."
            if error:
                fresh = get_user(conn, user["id"])
                self.send_html(ui_pages.page_profile(conn, fresh, error), status=400)
                return
            if password:
                db.execute(
                    conn,
                    "UPDATE users SET name=?, ign=?, uid=?, phone=?, password_hash=? WHERE id=?",
                    (name, ign, uid, phone, db.hash_password(password), user["id"]),
                )
            else:
                db.execute(
                    conn,
                    "UPDATE users SET name=?, ign=?, uid=?, phone=? WHERE id=?",
                    (name, ign, uid, phone, user["id"]),
                )
            self.send_redirect("/dashboard", ok="Profile updated.")
            return

        if path == "/topup":
            if not user:
                self.send_redirect("/login", err="Please login first.")
                return
            try:
                amount = int(float(form.get("amount", "0")))
            except ValueError:
                amount = 0
            method = form.get("method", "").strip()
            trxid = form.get("trxid", "").strip()
            note = form.get("note", "").strip()
            error = None
            if amount < 1:
                error = "Enter a valid amount (at least Tk 1)."
            elif method not in METHODS:
                error = "Choose a valid payment method."
            elif not trxid:
                error = "Enter the TrxID/reference from your payment."
            if error:
                fresh = get_user(conn, user["id"])
                self.send_html(ui_pages.page_topup(conn, fresh, error), status=400)
                return
            db.execute(
                conn,
                "INSERT INTO topups(user_id, amount, method, trxid, note, status, created_at) VALUES(?,?,?,?,?,'pending',?)",
                (user["id"], amount, method, trxid, note, now()),
            )
            self.send_redirect("/dashboard", ok="Top-up request submitted. Waiting for admin verification.")
            return

        m = re.match(r"^/tournament/(\d+)/sector/(\d+)/join$", path)
        if m:
            tid, sid = int(m.group(1)), int(m.group(2))
            if not user:
                self.send_redirect("/login", err="Please login to join.")
                return
            self.handle_join(conn, user, tid, sid, form)
            return

        self.send_html("<div class='container card' style='margin-top:40px'><h1>404</h1><p>Page not found.</p><a class='btn btn-primary' href='/'>Home</a></div>", 404)

    # ---------- join logic ----------
    def handle_join(self, conn, user, tid, sid, form):
        sector = db.one(
            conn,
            "SELECT s.*, t.id AS tournament_id, t.name AS tournament_name FROM sectors s "
            "JOIN tournaments t ON t.id = s.tournament_id WHERE s.id = ? AND s.tournament_id = ?",
            (sid, tid),
        )
        if not sector:
            self.send_redirect(f"/tournament/{tid}", err="Sector not found.")
            return
        if user["is_banned"]:
            self.send_redirect(f"/tournament/{tid}/sector/{sid}", err="Your account is banned.")
            return
        existing = db.one(
            conn,
            "SELECT id FROM entries WHERE sector_id = ? AND user_id = ? AND status='joined'",
            (sid, user["id"]),
        )
        if existing:
            self.send_redirect(f"/tournament/{tid}/sector/{sid}", err="You have already joined this sector.")
            return
        joined_count = db.one(
            conn,
            "SELECT COUNT(*) AS c FROM entries WHERE sector_id = ? AND status='joined'",
            (sid,),
        )["c"]
        if joined_count >= sector["capacity"]:
            self.send_redirect(f"/tournament/{tid}/sector/{sid}", err="This sector is sold out.")
            return

        team_name = form.get("team_name", "").strip()
        if not team_name or len(team_name) > 40:
            self.send_redirect(f"/tournament/{tid}/sector/{sid}", err="Enter a team name (max 40 characters).")
            return

        expected = int(sector["player_count"])
        players = []
        error = None
        for i in range(expected):
            ign = form.get(f"p{i}_ign", "").strip()
            uid = form.get(f"p{i}_uid", "").strip()
            role = form.get(f"p{i}_role", "").strip()
            if not ign or len(ign) > 30:
                error = f"Player {i+1}: enter a valid in-game name."
                break
            if not uid.isdigit() or not (6 <= len(uid) <= 12):
                error = f"Player {i+1}: enter a valid UID (6-12 digits)."
                break
            if sector["mode"] in ("esports", "headshot"):
                if role not in ROLES:
                    error = f"Player {i+1}: select a valid role."
                    break
            players.append({
                "ign": ign,
                "uid": uid,
                "role": role if sector["mode"] in ("esports", "headshot") else "",
                "main": i < expected - 1 or expected == 1,
            })
        if error:
            self.send_redirect(f"/tournament/{tid}/sector/{sid}", err=error)
            return

        fee = int(sector["fee"])
        if fee > user["balance"]:
            self.send_redirect(
                f"/tournament/{tid}/sector/{sid}",
                err=f"Not enough wallet balance. You need {fee} Tk and have {user['balance']} Tk.",
            )
            return

        entry_id = db.execute(
            conn,
            "INSERT INTO entries(sector_id, user_id, team_name, players_json, status, fee_paid, joined_at) "
            "VALUES(?,?,?,?,'joined',?,?)",
            (sid, user["id"], team_name, json.dumps(players), fee, now()),
        )
        if fee:
            db.execute(conn, "UPDATE users SET balance = balance - ? WHERE id = ?", (fee, user["id"]))
        # refresh session balance display
        self.send_redirect(
            f"/tournament/{tid}/sector/{sid}",
            ok=f"Joined {sector['name']} as {team_name}" + (f" • {fee} Tk deducted" if fee else " • Free entry"),
        )


def main():
    port = int(os.environ.get("PORT", "8000"))
    db.init_db()
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("=" * 68)
    print(" BOOYAH TOURNAMENT is running")
    print(f" Player site :  http://localhost:{port}")
    print(" Admin site :  http://localhost:8001  (separate fixed-password admin page)")
    print(" Fresh install: no demo data — create tournaments in the admin site.")
    print("=" * 68)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()