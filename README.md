# worker-size-bench

How much does the size of a Cloudflare Worker cost the requests that reach it
right after a deploy?

This repo deploys the same trivial Worker padded to different sizes and times the
requests that follow each deploy. It records the startup time `wrangler deploy`
reports, the time to first byte a client sees, and the time from TLS completion to
first byte (DNS, TCP and TLS left out; one network round trip to the edge is still
inside it).

## Result (12 December 2026, one account, wrangler 4.149)

| Experiment | First request after a deploy | All requests after a deploy |
|---|---|---|
| Size sweep, 0–8 MiB, one client in Jakarta, full time to first byte | 141 ms per MiB (109–176, n=25) | 94 ms per MiB (77–110, n=150) |
| TLS to first byte, compatibility date 2026-03-01 | 199 ms per MiB (143–270, n=17) | 109 ms per MiB (91–127, n=170) |
| TLS to first byte, compatibility date 2026-11-17 | 159 ms per MiB (103–223, n=18) | 108 ms per MiB (91–125, n=180) |
| 10 Globalping probes (Europe, Asia, US), one request each | n/a | 103 ms per MiB (84–122, n=81) |

Brackets: 90% bootstrap intervals over individual requests (`analyze.py`). "All
requests" = the 6 (sweep) or 10 back-to-back requests after each deploy. Run
details and known gaps: [`data/RUNS.md`](data/RUNS.md).

Sizes are gzip upload sizes as wrangler reports them. Most later requests after a
deploy fall into two groups, around 80 ms or 400–1,500 ms, so the "all requests"
slope averages two kinds of request. Share of requests under 150 ms in the second
experiment: 97% at 0 MiB, 30% at 4 MiB, 24% at 8 MiB.

World probes, TLS to first byte (Globalping `firstByte`, ms, median of 3 rounds;
HTTP 404 and empty results excluded):

| Location | 0 MiB | 4 MiB | 8 MiB |
|---|---|---|---|
| Falkenstein, DE | 77 | 382 | 815 |
| Nuremberg, DE (2 probes) | 60 | 398 | 760 |
| Helsinki, FI | 374 (n=2) | 402 | 726 |
| Lauterbourg, FR | 86 (n=2) | 432 | 1146 |
| Roubaix, FR | 54 | 404 | 765 |
| Tokyo, JP | 87 (n=2) | 688 | 826 |
| Singapore, SG | 446 (n=2) | 418 | 1371 |
| Buffalo, US | 64 (n=2) | 258 | 1208 |
| Los Angeles, US | 56 (n=2) | 600 | 882 |
| **All probes** | **66** (n=22) | **402** (n=29) | **826** (n=30) |

In round 1, 8 of 10 probes got HTTP 404 from the empty Worker 3 s after its deploy,
so several 0 MiB cells have only 2 values. Per-location slopes range from 69 ms
per MiB (Helsinki) to 148 (Buffalo), on 8 to 15 requests each. Three of the 22
empty-Worker requests
took over 700 ms: delays right after a deploy are not only about size.

### The reported startup time does not show this cost

| MiB gzip | `Worker Startup Time` reported by wrangler | Extra time to first byte vs. an empty Worker |
|---|---|---|
| 1 | 3 ms | +123 ms |
| 2 | 6 ms | +208 ms |
| 4 | 15 ms | +387 ms |
| 8 | 30 ms | +805 ms |

(Size sweep, compatibility date 2026-03-01, medians of 30 requests per size.)
This data does not show where the extra time goes. Cloudflare's
[shard and conquer](https://blog.cloudflare.com/eliminating-cold-starts-2-shard-and-conquer/)
post describes a cold start as fetching, compiling and running the script, with
larger scripts making fetch and compile slower. That is a plausible reading; the
phases were not measured here.

### Compatibility date 2026-11-17 (new module registry)

workerd [#7799](https://github.com/cloudflare/workerd/pull/7799) makes a new module
registry the default from compatibility date 2026-11-17. A maintainer closed
[#2372](https://github.com/cloudflare/workerd/issues/2372) (time to first byte grows
with uploaded modules that are never imported) with "Fixed in #7799".

This benchmark tests a different case: the padding is imported and evaluated.
For that case the slope over all requests was the same at both dates (109 vs 108
ms per MiB). The never-imported case of #2372 is not tested here.

The reported startup time was much higher at the new date: 186–351 ms at 4 MiB
(vs 14–25 ms) and 421–940 ms at 8 MiB (vs 25–36 ms), six deploys per size (five at
8 MiB on the old date). Cloudflare's
[limits page](https://developers.cloudflare.com/workers/platform/limits/) sets a
1 second startup limit. None of these deploys crossed it. If your Worker is large,
upload a test version and check its startup time before moving the date.

One file vs 16 statically imported modules gave similar slopes; single cells
differed in both directions, from 255 ms slower to 122 ms faster.

## What this test is and is not

- Padding is generated functions defined at the top level and never called. At
  4 MiB gzip it is 16.4 MB uncompressed (about 3.9 to 1). Real code may load lazily
  and cost less, or run work at import time and cost more.
- "Cold" is inferred from timing right after a deploy (after a 3 s wait), not
  observed. The scripts do not check which version or machine served a response.
- The Worker gets no traffic apart from the probes. Cloudflare routes requests for
  busy Workers toward machines that already run them, so busy Workers pay this
  less often.
- Samples are small: 3–6 deploys per cell. Probes covered Europe, Asia and the US
  only; their network type was not checked.
- One account, one day, plan type not recorded. Each run redeployed the same
  Worker name. Cloudflare's limit is 64 MiB uncompressed; there is no
  compressed limit.

## Run it yourself

Needs Node 20+, Python 3, curl and a Cloudflare account.

```bash
npx wrangler login
./scripts/sweep/run-sweep.sh      # size sweep 0-8 MiB from your machine, ~15 min
./scripts/bench-local.sh          # compatibility dates x layouts from your machine, ~20 min
python3 scripts/bench-geo.py      # 10 Globalping probes, ~10 min
python3 scripts/analyze.py        # tables for everything in data/
```

Each script deploys a Worker named `worker-size-bench` (or `-sweep` / `-geo`) to your
workers.dev subdomain and deletes it at the end. Settings are environment
variables; see the top of each script. Pull requests with results from other
regions, plans, or the never-imported-module case are welcome: add the raw file
under `data/`.

## Files

- `scripts/gen.mjs`: writes a Worker padded to a target gzip size, as one file or 16 modules
- `scripts/sweep/`: generator and loop for the size sweep (first experiment)
- `scripts/bench-local.sh`: deploy and time loop from your machine
- `scripts/bench-geo.py`: deploy and time loop from Globalping probes
- `scripts/analyze.py`: prints the tables above from `data/`
- `data/`: the raw results behind this README, with `RUNS.md` run notes

### Data columns

- `laptop-size-sweep.tsv`: round, MiB, reported startup ms, upload size, first request time to first byte (s), the next five requests (s)
- `laptop-compat-date.tsv`: round, compatibility date, MiB, layout, reported startup ms, upload size, request number, TLS done (s), first byte (s), HTTP status
- `globalping-world.jsonl`: round, MiB, probe country and city, HTTP status, and Globalping timings in ms

## License

MIT
