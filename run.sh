#!/usr/bin/env bash
# Start BOOYAH TOURNAMENT: player site (8000) + separate admin site (8001).
cd "$(dirname "$0")"
echo "Player site: http://localhost:8000"
echo "Admin site:  http://localhost:8001  (fixed password; see README)"
python3 app.py > server.log 2>&1 &
USER_PID=$!
python3 admin_app.py > admin.log 2>&1 &
ADMIN_PID=$!
trap 'kill $USER_PID $ADMIN_PID 2>/dev/null' EXIT
wait
