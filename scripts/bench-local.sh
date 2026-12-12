#!/usr/bin/env bash
# Deploys padded Workers of several sizes to YOUR Cloudflare account and times
# requests from this machine right after each deploy (3 s wait, then REQS
# back-to-back requests; the first is the one most likely to hit a machine that
# has not run the new version yet).
#
# Usage:
#   npx wrangler login            # or export CLOUDFLARE_API_TOKEN
#   ./scripts/bench-local.sh      # defaults below; override with env vars
#
# Env:
#   WORKER_NAME   default worker-size-bench (deleted at the end)
#   SIZES         default "0 4 8"   (MiB gzip)
#   LAYOUTS       default "single multi"
#   DATES         default "2026-03-01 2026-11-17"  (compatibility dates)
#   ROUNDS        default 3
#   REQS          default 10 requests per deploy
#
# Output: data/local-<timestamp>.tsv with columns
#   round compat_date mib layout startup_ms upload_gzip req appconnect_s starttransfer_s http_code
# starttransfer - appconnect = TLS done to first byte (DNS, TCP and TLS left out;
# one network round trip to the edge is still inside it).
set -euo pipefail
cd "$(dirname "$0")/.."
WORKER_NAME=${WORKER_NAME:-worker-size-bench}
SIZES=${SIZES:-"0 4 8"}
LAYOUTS=${LAYOUTS:-"single multi"}
DATES=${DATES:-"2026-03-01 2026-11-17"}
ROUNDS=${ROUNDS:-3}
REQS=${REQS:-10}
W=${WRANGLER:-"npx wrangler"}
OUT=data/local-$(date -u +%Y%m%dT%H%M%SZ).tsv
mkdir -p build data

for m in $SIZES; do for l in $LAYOUTS; do
  [ -d build/arm-$m-$l ] || node scripts/gen.mjs "$m" "$l" build/arm-$m-$l
done; done

for round in $(seq 1 "$ROUNDS"); do
 for cd in $DATES; do
  for m in $SIZES; do
   for l in $LAYOUTS; do
    d=build/arm-$m-$l
    cat > "$d/wrangler.json" <<J
{"name":"$WORKER_NAME","main":"index.mjs","compatibility_date":"$cd","no_bundle":true,"find_additional_modules":true,"rules":[{"type":"ESModule","globs":["**/*.mjs"]}],"workers_dev":true}
J
    out=$(cd "$d" && $W deploy -c wrangler.json 2>&1) || true
    st=$(echo "$out" | grep -oE "Worker Startup Time: [0-9]+ ms" | grep -oE "[0-9]+" || true)
    up=$(echo "$out" | grep -oE "gzip: [0-9.]+ [KM]iB" | head -1 | grep -oE "[0-9.]+ [KM]iB" || true)
    url=$(echo "$out" | grep -oE "https://$WORKER_NAME\.[a-z0-9-]+\.workers\.dev" | head -1 || true)
    if [ -z "$url" ]; then echo "deploy failed: round $round $cd $m $l"; echo "$out" | tail -5; continue; fi
    sleep 3
    for k in $(seq 1 "$REQS"); do
      t=$(curl -s -o /dev/null -w "%{time_appconnect} %{time_starttransfer} %{http_code}" "$url/?r=$round-$cd-$m-$l-$k")
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$round" "$cd" "$m" "$l" "${st:-NA}" "$up" "$k" "$t" >> "$OUT"
    done
    echo "round $round $cd ${m}MiB $l startup=${st:-NA}ms upload=$up"
   done
  done
 done
done

(cd build/arm-0-single && $W delete --name "$WORKER_NAME" --force >/dev/null 2>&1) || true
echo "wrote $OUT; worker $WORKER_NAME deleted"
