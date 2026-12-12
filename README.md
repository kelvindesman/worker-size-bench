# worker-size-bench

How much does the size of a Cloudflare Worker cost the person waiting for it?

This repo deploys the same trivial Worker padded to different sizes, and times the
first requests after each deploy (a new version starts cold on every machine). It
records three numbers per run: the startup time `wrangler deploy` reports, the
time to first byte seen by a client, and the server part of that time (DNS, TCP
and TLS removed).

## Result

Across three separate experiments, each extra MiB of gzip upload added
**about 95–110 ms** to the server time of a cold request:

| Experiment | Where from | Slope |
|---|---|---|
| Size sweep, 0–8 MiB, 5 rounds | one client in Jakarta, full TTFB | 94 ms per MiB |
| Compatibility-date test, 0/4/8 MiB, 3 rounds | same client, server time only | 109 ms per MiB (2026-03-01), 108 ms per MiB (2026-11-17) |
| World probe, 0/4/8 MiB, 3 rounds | 10 Globalping probes on 3 continents, server phase only | 105 ms per MiB |

Server phase by location (Globalping `firstByte`, ms, median of 3 rounds):

| Location | 0 MiB | 4 MiB | 8 MiB |
|---|---|---|---|
| Falkenstein, DE | 77 | 382 | 815 |
| Nuremberg, DE | 60 | 398 | 760 |
| Helsinki, FI | 48 | 402 | 726 |
| Lauterbourg, FR | 70 | 432 | 1146 |
| Roubaix, FR | 54 | 404 | 765 |
| Tokyo, JP | 61 | 688 | 826 |
| Singapore, SG | 46 | 418 | 1371 |
| Buffalo, US | 55 | 258 | 1208 |
| Los Angeles, US | 60 | 600 | 882 |
| **All probes** | **60** | **402** | **826** |

### The reported startup time does not show this cost

| MiB gzip | `Worker Startup Time` reported by wrangler | Extra time to first byte vs. an empty Worker |
|---|---|---|
| 1 | 3 ms | +123 ms |
| 2 | 6 ms | +208 ms |
| 4 | 15 ms | +387 ms |
| 8 | 30 ms | +805 ms |

(Size sweep, compatibility date 2026-03-01, 30 requests per size.)

The reported number measures script startup on Cloudflare's side. The cold
request also pays for getting the script onto the machine that serves it, and
that part grows with size.

### The new module registry does not remove the cost

workerd [#7799](https://github.com/cloudflare/workerd/pull/7799) makes a new
module registry the default for compatibility dates on or after 2026-11-17, and
closed [#2372](https://github.com/cloudflare/workerd/issues/2372) (TTFB grows with
unused modules). In this test the server time per MiB did not change between the
two dates (109 vs 108 ms per MiB). Splitting the same code into 16 modules
instead of one file made no consistent difference either.

What did change is the reported startup time. At 2026-11-17 it was 186–351 ms at
4 MiB and 421–940 ms at 8 MiB, against 14–36 ms at 2026-03-01. Cloudflare's
[limits page](https://developers.cloudflare.com/workers/platform/limits/) sets a
1 second startup limit. If you are near the top of that range, test a deploy
before moving your compatibility date.

## What this test is and is not

- The padding is generated functions defined at the top level and never called,
  which is roughly how bundlers wrap modules. Real code that runs work at import
  time will cost more, not less.
- The Worker gets no traffic apart from the probes, and every measurement starts
  right after a deploy. A Worker with steady traffic stays warm on more machines,
  so it pays this cost on a smaller share of requests. Low-traffic Workers, and
  any Worker in the minutes after a deploy, pay it most.
- Sample sizes are small: 20–30 requests per cell on the laptop runs, 3 rounds of
  10 probes for the world run. The slope is consistent across all three, but
  single cells are noisy.
- Sizes are gzip upload sizes as wrangler reports them. Cloudflare's limit is
  64 MiB uncompressed; there is no compressed limit any more.

## Run it yourself

Needs Node 20+, Python 3, curl and a Cloudflare account (the free plan works for
sizes under its limit).

```bash
npx wrangler login
./scripts/bench-local.sh          # timings from your machine, ~20 min
python3 scripts/bench-geo.py      # timings from 10 Globalping probes, ~10 min
python3 scripts/analyze.py        # tables for everything in data/
```

Both scripts deploy a Worker named `worker-size-bench` (or `-geo`) to your
workers.dev subdomain and delete it at the end. Settings are environment
variables; see the top of each script. Pull requests with results from other
regions or account types are welcome: add the raw file under `data/`.

## Files

- `scripts/gen.mjs`: writes a Worker padded to a target gzip size, as one file or 16 modules
- `scripts/bench-local.sh`: deploy and time loop from your machine
- `scripts/bench-geo.py`: deploy and time loop from Globalping probes
- `scripts/analyze.py`: prints the tables above from `data/`
- `data/`: the raw results behind this README

### Data columns

- `laptop-size-sweep.tsv`: round, MiB, reported startup ms, upload size, first request TTFB (s), five following request TTFBs (s)
- `laptop-compat-date.tsv`: round, compatibility date, MiB, layout, reported startup ms, upload size, request number, TLS done (s), first byte (s), HTTP status
- `globalping-world.jsonl`: round, MiB, probe country and city, HTTP status, and Globalping timings in ms

## License

MIT
