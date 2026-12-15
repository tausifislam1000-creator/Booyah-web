#!/usr/bin/env python3
"""BOOYAH admin website — separate port, fixed password, one control page."""
import mimetypes
import os
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import admin_actions
import admin_ui
import db

ADMIN_PORT = int(os.environ.get("ADMIN_PORT", "8001"))
ADMIN_PASSWORD = "Adm1n@BOOYAH#2026"   # fixed password, no username
ADMIN_ID = 1
SESSION_DAYS = 7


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


def make_session(conn, admin_id=ADMIN_ID):
    token = secrets.token_urlsafe(32)
    db.execute(
        conn,
        "INSERT INTO sessions(token, user_id, admin_id, csrf, created_at, expires_at) VALUES(?,?,?,?,?,?)",
        (token, None, admin_id, secrets.token_urlsafe(24), db.now(), db.now() + SESSION_DAYS * 86400),
    )
    return token


def current_admin(conn, handler):
    token = read_cookie(handler, "admin_sid")
    if not token:
        return None
    row = db.one(conn, "SELECT admin_id, expires_at FROM sessions WHERE token = ?", (token,))
    if not row or not row["admin_id"] or row["admin_id"] != ADMIN_ID or row["expires_at"] < db.now():
        return None
    # The admin site uses a fixed password, so no admins row is required.
    return {"id": ADMIN_ID, "username": "admin"}


def parse_form(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    raw = handler.rfile.read(length).decode("utf-8") if length else ""
    parsed = parse_qs(raw, keep_blank_values=True)
    return {k: v[0] if v else "" for k, v in parsed.items()}


class Handler(BaseHTTPRequestHandler):
    server_version = "BOOYAH-Admin/1.0"

    def send_html(self, body, status=200, cookies=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for c in cookies or []:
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
            location += sep + query
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        for c in cookies or []:
            self.send_header("Set-Cookie", c)
        self.end_headers()

    def send_file(self, path):
        safe_path = os.path.abspath(path)
        if not safe_path.startswith(os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))) or not os.path.isfile(safe_path):
            self.send_html("Not found", 404)
            return
        ctype = mimetypes.guess_type(safe_path)[0] or "application/octet-stream"
        with open(safe_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        sys.stderr.write("[admin] %s - %s\n" % (self.address_string(), fmt % args))

    def do_GET(self):
        try:
            self.route("GET")
        except Exception as exc:
            sys.stderr.write(f"[admin] error: {exc}\n")
            try:
                self.send_html("Admin error. <a href='/'>Back</a>", 500)
            except Exception:
                pass

    def do_POST(self):
        try:
            self.route("POST")
        except Exception as exc:
            sys.stderr.write(f"[admin] error: {exc}\n")
            try:
                self.send_html("Action failed. <a href='/'>Back</a>", 400)
            except Exception:
                pass

    def route(self, method):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        ok_text = qs.get("ok", [None])[0]
        err_text = qs.get("err", [None])[0]
        tab = qs.get("tab", ["overview"])[0]
        match_id = qs.get("match", [None])[0]
        match_id = int(match_id) if match_id and match_id.isdigit() else None

        conn = db.connect()
        try:
            if path.startswith("/static/"):
                self.send_file(os.path.join(os.path.dirname(__file__), "static", path[len("/static/"):]))
                return
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return

            admin = current_admin(conn, self)
            if method == "GET":
                if path in ("/admin", "/admin/"):
                    self.send_redirect("/")
                    return
                if path != "/":
                    self.send_html("<div class='container card' style='margin-top:40px'><h1>404</h1><p>Not found.</p><a class='btn btn-primary' href='/'>Admin page</a></div>", 404)
                    return
                if not admin:
                    self.send_html(admin_ui.admin_login_page(err_text or ""), status=200)
                    return
                self.send_html(admin_ui.admin_home(conn, tab, ok_text, err_text, match_id))
            else:
                self.handle_post(conn, path, admin)
        finally:
            conn.close()

    def handle_post(self, conn, path, admin):
        form = parse_form(self)
        if path == "/login":
            password = form.get("password", "")
            if not secrets.compare_digest(password, ADMIN_PASSWORD):
                self.send_html(admin_ui.admin_login_page("Invalid fixed admin password."), status=401)
                return
            token = make_session(conn, ADMIN_ID)
            self.send_redirect("/?tab=overview", ok="Admin page opened.",
                               cookies=[f"admin_sid={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_DAYS*86400}"])
            return

        if path == "/logout":
            token = read_cookie(self, "admin_sid")
            if token:
                db.execute(conn, "DELETE FROM sessions WHERE token = ?", (token,))
            self.send_redirect("/", err="Logged out.", cookies=["admin_sid=; Path=/; Max-Age=0; HttpOnly"])
            return

        if not admin:
            self.send_redirect("/", err="Admin login required.")
            return

        if path == "/action":
            tab, ok, err = admin_actions.handle_action(conn, form)
            self.send_redirect(f"/?tab={tab}", ok=ok, err=err)
            return

        self.send_html("<div class='container card' style='margin-top:40px'><h1>404</h1><p>Not found.</p><a class='btn btn-primary' href='/'>Admin page</a></div>", 404)


def main():
    db.init_db()
    server = ThreadingHTTPServer(("0.0.0.0", ADMIN_PORT), Handler)
    print("=" * 68)
    print(" BOOYAH ADMIN SITE (separate website)")
    print(f" Admin URL :  http://localhost:{ADMIN_PORT}")
    print(f" User site :  http://localhost:8000")
    print(f" Fixed password: {ADMIN_PASSWORD}")
    print("=" * 68)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping admin site...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()