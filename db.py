"""Database layer for the BOOYAH tournament site.

Standard library only (sqlite3). All money is integer Taka.
Timestamps are integer Unix epochs (UTC).
"""
import hashlib
import os
import secrets
import sqlite3
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "tournament.db")

PBKDF2_ITER = 240_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    name          TEXT    NOT NULL DEFAULT '',
    ign           TEXT    NOT NULL DEFAULT '',
    uid           TEXT    NOT NULL DEFAULT '',
    phone         TEXT    NOT NULL DEFAULT '',
    device_id     TEXT,
    balance       INTEGER NOT NULL DEFAULT 0,
    is_banned     INTEGER NOT NULL DEFAULT 0,
    created_at    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS admins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER,
    admin_id   INTEGER,
    csrf       TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS topups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    method      TEXT    NOT NULL,
    trxid       TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    status      TEXT    NOT NULL DEFAULT 'pending',  -- pending / approved / rejected
    admin_note  TEXT    NOT NULL DEFAULT '',
    created_at  INTEGER NOT NULL,
    decided_at  INTEGER
);

CREATE TABLE IF NOT EXISTS tournaments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    game        TEXT    NOT NULL,             -- br | cs
    name        TEXT    NOT NULL,
    subtitle    TEXT    NOT NULL DEFAULT '',
    prize       TEXT    NOT NULL DEFAULT '',
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sectors (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    tournament_id  INTEGER NOT NULL,
    code           TEXT    NOT NULL,
    name           TEXT    NOT NULL,
    mode           TEXT    NOT NULL DEFAULT '',  -- esports | headshot | ''
    type           TEXT    NOT NULL,              -- solo | duo | squad | free
    player_count   INTEGER NOT NULL,              -- 1 | 3 | 5
    fee            INTEGER NOT NULL DEFAULT 0,
    capacity       INTEGER NOT NULL DEFAULT 20,
    description    TEXT    NOT NULL DEFAULT '',
    UNIQUE(tournament_id, code)
);

CREATE TABLE IF NOT EXISTS matches (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    sector_id        INTEGER NOT NULL,
    name             TEXT    NOT NULL,
    map              TEXT    NOT NULL,
    start_epoch      INTEGER NOT NULL,
    end_epoch        INTEGER NOT NULL,
    room_id          TEXT    NOT NULL DEFAULT '',
    room_pass        TEXT    NOT NULL DEFAULT '',
    status_override  TEXT    NOT NULL DEFAULT '',  -- '' | upcoming | running | ended
    created_at       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS entries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sector_id    INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    team_name    TEXT    NOT NULL,
    players_json TEXT    NOT NULL,
    status       TEXT    NOT NULL DEFAULT 'joined',  -- joined | cancelled
    fee_paid    INTEGER NOT NULL DEFAULT 0,
    joined_at    INTEGER NOT NULL,
    cancelled_at INTEGER
);

CREATE TABLE IF NOT EXISTS results (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id   INTEGER NOT NULL,
    entry_id   INTEGER NOT NULL,
    placement  INTEGER NOT NULL DEFAULT 0,
    kills      INTEGER NOT NULL DEFAULT 0,
    booyah     INTEGER NOT NULL DEFAULT 0,
    points     INTEGER NOT NULL DEFAULT 0,
    note       TEXT    NOT NULL DEFAULT '',
    UNIQUE(match_id, entry_id)
);

CREATE TABLE IF NOT EXISTS settings (
    k TEXT PRIMARY KEY,
    v TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS placement_points (
    placement INTEGER PRIMARY KEY,
    points    INTEGER NOT NULL
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now():
    return int(time.time())


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITER
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITER}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        ).hex()
        return secrets.compare_digest(candidate, digest)
    except Exception:
        return False


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT v FROM settings WHERE k = ?", (key,)).fetchone()
    return row["v"] if row else default


def set_setting(conn, key, value):
    conn.execute(
        "INSERT INTO settings(k, v) VALUES(?, ?) "
        "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
        (key, str(value)),
    )
    conn.commit()


def init_db(with_demo=False):
    conn = connect()
    conn.executescript(SCHEMA)

    # Placement points from the official rule sheet.
    placement = [
        (1, 12), (2, 9), (3, 8), (4, 7), (5, 6), (6, 5),
        (7, 4), (8, 3), (9, 2), (10, 1), (11, 0), (12, 0),
    ]
    for placement_no, points in placement:
        conn.execute(
            "INSERT OR IGNORE INTO placement_points(placement, points) VALUES(?, ?)",
            (placement_no, points),
        )

    if with_demo and get_setting(conn, "admin_password_set") != "1":
        admin_hash = hash_password("admin123")
        conn.execute(
            "INSERT OR IGNORE INTO admins(username, password_hash) VALUES('admin', ?)",
            (admin_hash,),
        )
        set_setting(conn, "admin_password_set", "1")

    # Migration: add device binding for one-account-per-device.
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "device_id" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN device_id TEXT")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_device "
        "ON users(device_id) WHERE device_id IS NOT NULL"
    )

    if with_demo and get_setting(conn, "seeded_demo") != "1":
        seed_demo(conn)
        set_setting(conn, "seeded_demo", "1")

    conn.commit()
    conn.close()


def seed_demo(conn):
    """A small set of demo data so the site is not empty on first run."""
    t = now()

    def user(username, name, ign, uid, balance, password="demo123"):
        cur = conn.execute(
            "INSERT INTO users(username, password_hash, name, ign, uid, balance, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (username, hash_password(password), name, ign, uid, balance, t),
        )
        return cur.lastrowid

    u1 = user("warrior", "Rahim", "RahimFF", "1020304050", 300)
    u2 = user("shadow", "Karim", "ShadowKing", "1020304051", 180)
    u3 = user("ninja", "Fatema", "NinjaBlade", "1020304052", 70)
    u4 = user("cricketer", "Tamal", "Cricket", "1020304053", 80)

    br = conn.execute(
        "INSERT INTO tournaments(game, name, subtitle, prize, created_at)"
        " VALUES('br','BOOYAH BR Elite Series','Free Fire • Battle Royale','Tk 12,000',?)",
        (t,),
    ).lastrowid

    cs = conn.execute(
        "INSERT INTO tournaments(game, name, subtitle, prize, created_at)"
        " VALUES('cs','CS E-Sports Championship','Counter-Strike • Esports & Headshot','Tk 10,000',?)",
        (t,),
    ).lastrowid

    def sector(tid, code, name, mode, typ, count, fee, capacity=20, desc=""):
        return conn.execute(
            "INSERT INTO sectors(tournament_id, code, name, mode, type, player_count,"
            " fee, capacity, description) VALUES(?,?,?,?,?,?,?,?,?)",
            (tid, code, name, mode, typ, count, fee, capacity, desc),
        ).lastrowid

    br_solo = sector(br, "solo", "BR Solo", "", "solo", 1, 50, 20, "Single player elimination.")
    br_duo = sector(br, "duo", "BR Duo", "", "duo", 3, 80, 15, "2 main players + 1 backup.")
    br_squad = sector(br, "squad", "BR Squad", "", "squad", 5, 120, 12, "4 main players + 1 backup.")
    br_free = sector(br, "free", "BR Free Match", "", "free", 1, 0, 30, "Practice match, no entry fee.")

    es_solo = sector(cs, "esports_solo", "CS Esports Solo", "esports", "solo", 1, 50, 20,
                     "CS Esports mode • solo.")
    es_duo = sector(cs, "esports_duo", "CS Esports Duo", "esports", "duo", 3, 80, 15,
                    "CS Esports mode • 2 main + 1 backup.")
    es_squad = sector(cs, "esports_squad", "CS Esports Squad", "esports", "squad", 5, 120, 12,
                      "CS Esports mode • 4 main + 1 backup.")
    hs_solo = sector(cs, "headshot_solo", "CS Headshot Solo", "headshot", "solo", 1, 50, 20,
                     "Headshot mode • solo.")
    hs_duo = sector(cs, "headshot_duo", "CS Headshot Duo", "headshot", "duo", 3, 80, 15,
                    "Headshot mode • 2 main + 1 backup.")
    hs_squad = sector(cs, "headshot_squad", "CS Headshot Squad", "headshot", "squad", 5, 120, 12,
                      "Headshot mode • 4 main + 1 backup.")

    def match(sector_id, name, map_name, start, end, room_id="", room_pass=""):
        return conn.execute(
            "INSERT INTO matches(sector_id, name, map, start_epoch, end_epoch, room_id, room_pass, created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (sector_id, name, map_name, start, end, room_id, room_pass, t),
        ).lastrowid

    # BR Duo: one running match with results + one upcoming match.
    m1 = match(br_duo, "Duo Stage 1", "Bermuda", t - 1800, t + 10800, "778123", "booyah2026")
    m2 = match(br_duo, "Duo Stage 2", "Porgotary", t + 86400, t + 93600)
    # BR Squad: upcoming series.
    match(br_squad, "Squad Stage 1", "Kalahari", t + 7200, t + 10800, "556012", "squad123")
    match(br_squad, "Squad Stage 2", "Novo", t + 172800, t + 180000)
    # CS Esports Squad: one ended match with results.
    m3 = match(es_squad, "Esports Stage 1", "Dust 2", t - 7200, t - 3600, "918233", "csesport")
    m4 = match(es_squad, "Esports Stage 2", "Mirage", t + 43200, t + 50400)
    # Solo / free sectors stay open for the first users.
    match(br_solo, "Solo Stage 1", "Bermuda", t + 3600, t + 7200)
    match(br_free, "Free Practice", "Porgotary", t + 5400, t + 9000)
    # CS solo / duo / headshot sectors each get a scheduled match.
    match(es_solo, "Esports Solo Stage 1", "Dust 2", t + 5400, t + 9000, "101001", "cssolo")
    match(es_duo, "Esports Duo Stage 1", "Mirage", t + 7200, t + 10800, "101002", "csduo")
    match(hs_solo, "Headshot Solo Stage 1", "Nihilakh", t + 9000, t + 12600, "101003", "cssolo1")
    match(hs_duo, "Headshot Duo Stage 1", "Anubis", t + 10800, t + 14400, "101004", "csduo1")
    match(hs_squad, "Headshot Squad Stage 1", "Mirage", t + 12600, t + 16200, "101005", "cssquad")

    def entry(sector_id, user_id, team_name, players, fee):
        return conn.execute(
            "INSERT INTO entries(sector_id, user_id, team_name, players_json, status,"
            " fee_paid, joined_at) VALUES(?,?,?,?,'joined',?,?)",
            (sector_id, user_id, team_name,
             __import__("json").dumps(players), fee, t),
        ).lastrowid

    def result(match_id, entry_id, placement, kills, booyah, points):
        conn.execute(
            "INSERT INTO results(match_id, entry_id, placement, kills, booyah, points)"
            " VALUES(?,?,?,?,?,?)",
            (match_id, entry_id, placement, kills, booyah, points),
        )

    duo_players_1 = [
        {"ign": "RahimFF", "uid": "1020304050", "role": "Rusher", "main": 1},
        {"ign": "ShadowKing", "uid": "1020304051", "role": "Assaulter", "main": 1},
        {"ign": "BackupOne", "uid": "1020304099", "role": "Supporter", "main": 0},
    ]
    e1 = entry(br_duo, u1, "Rahim VS Shadow", duo_players_1, 80)
    duo_players_2 = [
        {"ign": "NinjaBlade", "uid": "1020304052", "role": "Sniper", "main": 1},
        {"ign": "Cricket", "uid": "1020304053", "role": "Riffer", "main": 1},
        {"ign": "BackupTwo", "uid": "1020304098", "role": "Coach", "main": 0},
    ]
    e2 = entry(br_duo, u3, "Ninja Crew", duo_players_2, 80)

    result(m1, e1, 1, 8, 1, 12 + 8)
    result(m1, e2, 5, 3, 0, 6 + 3)

    squad_players = [
        {"ign": "RahimFF", "uid": "1020304050", "role": "Rusher", "main": 1},
        {"ign": "ShadowKing", "uid": "1020304051", "role": "Assaulter", "main": 1},
        {"ign": "NinjaBlade", "uid": "1020304052", "role": "Sniper", "main": 1},
        {"ign": "Cricket", "uid": "1020304053", "role": "Supporter", "main": 1},
        {"ign": "BackupSquad", "uid": "1020304097", "role": "Manager", "main": 0},
    ]
    e3 = entry(br_squad, u1, "Booyah Kings", squad_players, 120)

    es_players = [
        {"ign": "ShadowKing", "uid": "1020304051", "role": "Riffle", "main": 1},
        {"ign": "NinjaBlade", "uid": "1020304052", "role": "Sniper", "main": 1},
        {"ign": "Cricket", "uid": "1020304053", "role": "Supporter", "main": 1},
        {"ign": "EsportsBoss", "uid": "1020304100", "role": "Assaulter", "main": 1},
        {"ign": "BackupEsports", "uid": "1020304101", "role": "Coach", "main": 0},
    ]
    e4 = entry(es_squad, u2, "Shadow Esports", es_players, 120)
    result(m3, e4, 2, 12, 1, 9 + 12)

    conn.commit()


def q(conn, sql, args=()):
    return conn.execute(sql, args).fetchall()


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()


def execute(conn, sql, args=()):
    cur = conn.execute(sql, args)
    conn.commit()
    return cur.lastrowid