#!/bin/sh
# Start the local server, run the question test, stop the server: tests/questions/local.sh ca worker/src/index.js worker/build/ca.sqlite3 [port]
cd "$(dirname "$0")/../.."
P="${4:-8791}"; LOG="tests/questions/.serve-$1.log"
if curl -s -m 2 -o /dev/null "http://localhost:$P/health"; then echo "port $P is already in use: the test would score another server"; exit 1; fi
node tests/questions/serve.mjs "$2" "$3" "$P" > "$LOG" 2>&1 & S=$!
trap 'kill $S 2>/dev/null' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q "ready on" "$LOG" && break; sleep 1; done
grep -q "ready on" "$LOG" || { echo "the server did not start"; tail -5 "$LOG"; exit 1; }
python tests/questions/run.py "$1" "http://localhost:$P/mcp" --jobs 6
