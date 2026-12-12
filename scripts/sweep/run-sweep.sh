#!/usr/bin/env bash
# The size sweep behind data/laptop-size-sweep.tsv (first experiment).
# 5 interleaved rounds x 0/1/2/4/8 MiB gzip, compatibility date 2026-03-01.
# After each deploy: wait 3 s, time 1 request, then 5 more back to back
# (full time to first byte, TLS included). Records the startup time wrangler reports.
#
# Usage: npx wrangler login; ./scripts/sweep/run-sweep.sh
# Env: WORKER_NAME (default worker-size-bench-sweep), WRANGLER ("npx wrangler")
set -uo pipefail
cd "$(dirname "$0")"
W=${WRANGLER:-"npx wrangler"}
NAME=${WORKER_NAME:-worker-size-bench-sweep}
OUT=../../data/local-sweep-$(date -u +%Y%m%dT%H%M%SZ).tsv
mkdir -p ../../build/sweep
for m in 0 1 2 4 8; do
  [ -f ../../build/sweep/worker-$m.js ] || node gen-sweep.mjs "$m" ../../build/sweep/worker-$m.js
done
for round in 1 2 3 4 5; do
  for m in 0 1 2 4 8; do
    out=$($W deploy ../../build/sweep/worker-$m.js --name "$NAME" --compatibility-date 2026-03-01 --no-bundle 2>&1)
    st=$(echo "$out" | grep -oE "Worker Startup Time: [0-9]+ ms" | grep -oE "[0-9]+")
    url=$(echo "$out" | grep -oE "https://$NAME\.[a-z0-9-]+\.workers\.dev" | head -1)
    up=$(echo "$out" | grep -oE "gzip: [0-9.]+ [KM]iB" | head -1)
    if [ -z "$url" ]; then echo "deploy failed: round $round ${m}MiB"; echo "$out" | tail -5; continue; fi
    sleep 3
    first=$(curl -s -o /dev/null -w "%{time_starttransfer}" "$url/?r=$round-$m-1")
    next=""
    for k in 2 3 4 5 6; do next="$next $(curl -s -o /dev/null -w "%{time_starttransfer}" "$url/?r=$round-$m-$k")"; done
    printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$round" "$m" "${st:-NA}" "$up" "$first" "$next" | tee -a "$OUT"
  done
done
$W delete --name "$NAME" --force >/dev/null 2>&1 || true
echo "wrote $OUT; worker $NAME deleted"
