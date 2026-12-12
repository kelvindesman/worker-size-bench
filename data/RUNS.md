# Run notes for the files in this folder

All three runs: 12 December 2026 (UTC), one Cloudflare account, wrangler 4.149.0,
Worker on workers.dev. Account plan type was not recorded. Each run redeployed
the same Worker name for every size and round.

| File | Script | Compatibility date | Client | Requests after each deploy |
|---|---|---|---|---|
| `laptop-size-sweep.tsv` | `scripts/sweep/run-sweep.sh` + `gen-sweep.mjs` | 2026-03-01 | one laptop in Jakarta | 3 s wait, then 6 back to back |
| `laptop-compat-date.tsv` | `scripts/bench-local.sh` + `gen.mjs` | 2026-03-01 and 2026-11-17 | same laptop | 3 s wait, then 10 back to back |
| `globalping-world.jsonl` | `scripts/bench-geo.py` + `gen.mjs` | 2026-03-01 | 10 Globalping probes | 3 s wait, then 1 per probe |

New runs write `local-*.tsv`, `local-sweep-*.tsv` and `globalping-*.jsonl`;
`analyze.py` reads every file in this folder. The size-sweep and local files are
told apart by name (`size-sweep` / `sweep` vs other `.tsv`).

Generator output size: at 4 MiB gzip, `gen.mjs` (single file) writes about
16,388,500 bytes uncompressed for 4.03 MiB gzip (two runs: 16,388,466 and
16,388,695; names are random), so 16.4 MB uncompressed, a ratio of about 3.9 to 1.

Known gaps in this data:
- The rows have no timestamps.
- Round 2, 8 MiB, single file, 2026-03-01 in `laptop-compat-date.tsv` is missing:
  that deploy failed with a network error (`fetch failed`).
- In `globalping-world.jsonl`, round 1 at 0 MiB has 8 HTTP 404 results and round 2
  at 4 MiB has one result with no timings. `analyze.py` drops both.
