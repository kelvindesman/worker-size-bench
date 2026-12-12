"""Multi-region probe of requests right after a deploy, using Globalping
(https://globalping.io, free, no key).

For each round and size: redeploy the Worker, wait 3 s, then run one Globalping
HTTP measurement (one request per probe) from the same set of probes
(the first measurement picks 10 probes worldwide; later ones reuse them).

Usage:
    python3 scripts/bench-geo.py            # after `npx wrangler login`
Env: WORKER_NAME (default worker-size-bench-geo), SIZES ("0 4 8"), ROUNDS (3),
     PROBES (10), COMPAT_DATE (2026-03-01), WRANGLER ("npx wrangler").
Output: data/globalping-<timestamp>.jsonl, one line per probe result with
Globalping's timings: dns, tcp, tls, firstByte, download, total (ms).
firstByte runs from TLS done to the first response byte, so it still includes one
network round trip from the probe to Cloudflare's edge.
"""

import json
import os
import re
import subprocess
import time
import urllib.request

API = "https://api.globalping.io/v1/measurements"
UA = {"user-agent": "worker-size-bench/0.1"}
NAME = os.environ.get("WORKER_NAME", "worker-size-bench-geo")
SIZES = [int(x) for x in os.environ.get("SIZES", "0 4 8").split()]
ROUNDS = int(os.environ.get("ROUNDS", "3"))
PROBES = int(os.environ.get("PROBES", "10"))
DATE = os.environ.get("COMPAT_DATE", "2026-03-01")
W = os.environ.get("WRANGLER", "npx wrangler").split()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def post(body):
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"content-type": "application/json", **UA})
    return json.load(urllib.request.urlopen(req))["id"]


def wait(mid):
    while True:
        d = json.load(urllib.request.urlopen(urllib.request.Request(f"{API}/{mid}", headers=UA)))
        if d["status"] != "in-progress":
            return d
        time.sleep(2)


def main():
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    out_path = os.path.join(ROOT, "data", time.strftime("globalping-%Y%m%dT%H%M%SZ.jsonl", time.gmtime()))
    probe_ref = None
    host = None
    with open(out_path, "a") as out:
        for rnd in range(1, ROUNDS + 1):
            for m in SIZES:
                d = os.path.join(ROOT, "build", f"arm-{m}-single")
                if not os.path.isdir(d):
                    subprocess.run(["node", os.path.join(ROOT, "scripts", "gen.mjs"), str(m), "single", d], check=True)
                cfg = {"name": NAME, "main": "index.mjs", "compatibility_date": DATE, "no_bundle": True,
                       "find_additional_modules": True, "rules": [{"type": "ESModule", "globs": ["**/*.mjs"]}],
                       "workers_dev": True}
                with open(os.path.join(d, "wrangler.json"), "w") as f:
                    json.dump(cfg, f)
                dep = subprocess.run(W + ["deploy", "-c", "wrangler.json"], cwd=d, capture_output=True, text=True)
                found = re.search(rf"https://({re.escape(NAME)}\.[a-z0-9-]+\.workers\.dev)", dep.stdout + dep.stderr)
                if not found:
                    print("deploy failed", rnd, m, (dep.stdout + dep.stderr)[-300:])
                    continue
                host = found.group(1)
                time.sleep(3)
                locs = probe_ref or [{"magic": "world", "limit": PROBES}]
                mid = post({"type": "http", "target": host, "locations": locs,
                            "measurementOptions": {"protocol": "HTTPS",
                                                   "request": {"path": f"/?r={rnd}-{m}", "method": "GET"}}})
                probe_ref = probe_ref or mid
                res = wait(mid)
                for p in res["results"]:
                    t = p["result"].get("timings") or {}
                    row = {"round": rnd, "mib": m, "country": p["probe"].get("country"),
                           "city": p["probe"].get("city"), "status": p["result"].get("statusCode"), **t}
                    out.write(json.dumps(row) + "\n")
                    out.flush()
                print("round", rnd, f"{m}MiB", "probes", len(res["results"]))
    if host:
        subprocess.run(W + ["delete", "--name", NAME, "--force"], capture_output=True)
    print("wrote", out_path, "; worker", NAME, "deleted")


if __name__ == "__main__":
    main()
