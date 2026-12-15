#!/usr/bin/env python3
"""Delete the database and recreate it empty (no demo data)."""
import os

import db

if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)
db.init_db(with_demo=False)
print("Database reset. Empty — no demo accounts or tournaments.")