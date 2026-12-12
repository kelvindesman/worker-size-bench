"""Summarise every file in data/ into the tables used in the README.

Usage: python3 scripts/analyze.py
Reports medians and p75 per size (and per compatibility date / layout / location),
plus a least-squares slope in ms per MiB of gzip upload.
"""

import glob
import json
import os
import random
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))]


def slope(points):
    xs, ys = zip(*points)
    mx, my = st.mean(xs), st.mean(ys)
    return sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x in xs)


def ci(points, draws=4000, seed=1):
    """5th-95th percentile of the slope over request-level bootstrap resamples."""
    rng = random.Random(seed)
    out = []
    for _ in range(draws):
        sample = [rng.choice(points) for _ in points]
        if len({x for x, _ in sample}) > 1:
            out.append(slope(sample))
    out.sort()
    return out[int(0.05 * len(out))], out[int(0.95 * len(out))]


def fmt(points):
    lo, hi = ci(points)
    return f"{slope(points):.0f} ms per MiB (90% interval {lo:.0f} to {hi:.0f}, n={len(points)})"


def sweep(path):
    # round mib startup_ms upload first_s "next_s next_s ..."  (full time to first byte incl. TLS)
    by = {}
    for line in open(path):
        r = line.rstrip("\n").split("\t")
        t = [float(r[4])] + [float(x) for x in r[5].split()]
        d = by.setdefault(int(r[1]), {"st": [], "t": []})
        d["t"] += [x * 1000 for x in t]
        if r[2] != "NA":
            d["st"].append(int(r[2]))
    print(f"\n## {os.path.basename(path)} (full time to first byte from one client, incl. TLS)")
    print("| MiB gzip | reported startup ms (median) | TTFB median ms | p75 | share > 600 ms | n |")
    print("|---|---|---|---|---|---|")
    for m in sorted(by):
        d = by[m]
        s = st.median(d["st"]) if d["st"] else "n/a"
        share = sum(x > 600 for x in d["t"]) / len(d["t"])
        print(f"| {m} | {s} | {st.median(d['t']):.0f} | {p(d['t'], .75):.0f} | {share:.0%} | {len(d['t'])} |")
    print(f"slope, all 6 requests per deploy: {fmt([(m, x) for m, d in by.items() for x in d['t']])}")
    base = st.median(by[0]["t"])
    print("extra time to first byte vs empty Worker (median): "
          + ", ".join(f"{m} MiB +{st.median(by[m]['t']) - base:.0f} ms" for m in sorted(by) if m))
    fr = []
    for line in open(path):
        r = line.rstrip("\n").split("\t")
        fr.append((int(r[1]), float(r[4]) * 1000))
    meds = {m: st.median([x for mm, x in fr if mm == m]) for m in sorted({m for m, _ in fr})}
    print(f"first request after deploy only: slope {fmt(fr)}, medians "
          + ", ".join(f"{m} MiB {v:.0f} ms" for m, v in meds.items()))
    print(f"2 MiB at this slope: first request {2 * slope(fr):.0f} ms")


def local(path):
    g = {}
    first = {}
    for line in open(path):
        rnd, cd, m, layout, s, up, k, t = line.rstrip("\n").split("\t")
        a, f, code = t.split()
        if code != "200":
            continue
        d = g.setdefault((cd, int(m), layout), {"st": [], "srv": []})
        if s != "NA" and k == "1":
            d["st"].append(int(s))
        srv = (float(f) - float(a)) * 1000
        d["srv"].append(srv)
        if k == "1":
            first.setdefault(cd, []).append((int(m), srv))
    print(f"\n## {os.path.basename(path)} (TLS done to first byte, ms; non-200 dropped)")
    print("| compat date | MiB gzip | layout | reported startup ms | TLS to first byte median ms | p75 | n |")
    print("|---|---|---|---|---|---|---|")
    for key in sorted(g):
        d = g[key]
        print(f"| {key[0]} | {key[1]} | {key[2]} | {sorted(d['st']) or 'n/a'} | {st.median(d['srv']):.0f} | {p(d['srv'], .75):.0f} | {len(d['srv'])} |")
    for cd in sorted({k[0] for k in g}):
        pts = [(k[1], x) for k, d in g.items() if k[0] == cd for x in d["srv"]]
        fast = {m: sum(x < 150 for x in v) / len(v) for m, v in
                ((m, [x for k, d in g.items() if k[0] == cd and k[1] == m for x in d["srv"]]) for m in sorted({k[1] for k in g}))}
        print(f"slope {cd}: all requests {fmt(pts)}; first request after deploy "
              f"{fmt(first[cd])}; share under 150 ms by MiB: "
              + ", ".join(f"{m}: {v:.0%}" for m, v in fast.items()))
    diffs = {(cd, m): st.median(g[(cd, m, "multi")]["srv"]) - st.median(g[(cd, m, "single")]["srv"])
             for (cd, m, l) in g if l == "single" and (cd, m, "multi") in g}
    print("multi minus single layout, median ms: " + ", ".join(f"{cd} {m} MiB {v:+.0f}" for (cd, m), v in sorted(diffs.items())))
    padded = [x for k, d in g.items() if k[1] > 0 for x in d["srv"]]
    fast_n = sum(x < 150 for x in padded)
    slow_n = sum(400 <= x <= 1500 for x in padded)
    print(f"requests after deploy at 4 and 8 MiB: under 150 ms {fast_n}, 400 to 1,500 ms {slow_n}, "
          f"other {len(padded) - fast_n - slow_n}, total {len(padded)}")
    shares = {m: [x for k, d in g.items() if k[1] == m for x in d["srv"]] for m in sorted({k[1] for k in g})}
    print("share under 150 ms, both dates: " + ", ".join(f"{m} MiB {sum(x < 150 for x in v) / len(v):.0%}" for m, v in shares.items()))
    allfirst = [p for v in first.values() for p in v]
    meds = {m: st.median([x for mm, x in allfirst if mm == m]) for m in sorted({m for m, _ in allfirst})}
    print(f"first request after deploy, both dates: slope {fmt(allfirst)}, medians "
          + ", ".join(f"{m} MiB {v:,.0f} ms (n={sum(1 for mm, _ in allfirst if mm == m)})" for m, v in meds.items()))
    sl = sorted([slope(first[cd]) for cd in first])
    print(f"2 MiB at these slopes: first request {2 * min(sl):.0f} to {2 * max(sl):.0f} ms (compat run)")


def geo(path):
    rows = [json.loads(line) for line in open(path)]
    by, allm = {}, {}
    dropped = [r for r in rows if r.get("status") != 200 or r.get("firstByte") is None]
    print(f"\n(globalping: dropped {len(dropped)} of {len(rows)} results that were not HTTP 200 or had no timings: "
          + ", ".join(sorted({"%s MiB status %s" % (r["mib"], r.get("status")) for r in dropped})) + ")")
    for r in rows:
        if r.get("status") != 200 or r.get("firstByte") is None:
            continue
        by.setdefault((r["country"], r["city"]), {}).setdefault(r["mib"], []).append(r["firstByte"])
        allm.setdefault(r["mib"], []).append(r["firstByte"])
    sizes = sorted(allm)
    print(f"\n## {os.path.basename(path)} (Globalping firstByte: TLS done to first byte, ms, median over rounds; non-200 dropped)")
    print("| location | " + " | ".join(f"{m} MiB" for m in sizes) + " |")
    print("|---|" + "---|" * len(sizes))
    for loc, d in sorted(by.items()):
        print(f"| {loc[1]}, {loc[0]} | " + " | ".join(f"{st.median(d[m]):.0f}" if m in d else "-" for m in sizes) + " |")
    print("| **all** | " + " | ".join(f"**{st.median(allm[m]):.0f}** (n={len(allm[m])})" for m in sizes) + " |")
    print(f"slope, all probes: {fmt([(m, x) for m, v in allm.items() for x in v])}")
    print(f"empty Worker requests over 700 ms: {sum(x > 700 for x in allm.get(0, []))} of {len(allm.get(0, []))}")
    per_city = {loc: slope([(m, x) for m, v in d.items() for x in v]) for loc, d in by.items()}
    lo, hi = min(per_city, key=per_city.get), max(per_city, key=per_city.get)
    print(f"per-location slopes: {per_city[lo]:.0f} ({lo[1]}) to {per_city[hi]:.0f} ({hi[1]}) ms per MiB, "
          f"{min(sum(len(v) for v in d.values()) for d in by.values())} to "
          f"{max(sum(len(v) for v in d.values()) for d in by.values())} points each")


for f in sorted(glob.glob(os.path.join(ROOT, "data", "*"))):
    name = os.path.basename(f)
    if name.endswith(".jsonl"):
        geo(f)
    elif "sweep" in name and name.endswith(".tsv"):
        sweep(f)
    elif name.endswith(".tsv"):
        local(f)


def summary():
    """Derived figures quoted in the write-up, each computed from the raw data."""
    sw = [(int(r[1]), float(r[4]) * 1000) for r in (l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, "data", "laptop-size-sweep.tsv")))]
    sw_all = []
    st_by = {}
    for l in open(os.path.join(ROOT, "data", "laptop-size-sweep.tsv")):
        r = l.rstrip("\n").split("\t")
        sw_all += [(int(r[1]), float(x) * 1000) for x in [r[4]] + r[5].split()]
        if r[2] != "NA":
            st_by.setdefault(int(r[1]), []).append(int(r[2]))
    cf, ca, stc = {}, {}, {}
    for l in open(os.path.join(ROOT, "data", "laptop-compat-date.tsv")):
        rnd, cd, m, lay, s, up, k, t = l.rstrip("\n").split("\t")
        a, f, code = t.split()
        if code != "200":
            continue
        v = (float(f) - float(a)) * 1000
        ca.setdefault(cd, []).append((int(m), v))
        if k == "1":
            cf.setdefault(cd, []).append((int(m), v))
            if s != "NA":
                stc.setdefault((cd, int(m)), []).append(int(s))
    firsts = [("sweep", sw), *sorted(cf.items())]
    print("\n## Summary of derived figures")
    for name, pts in firsts:
        b, (lo, hi) = slope(pts), ci(pts)
        print(f"first-request slope {name}: {b:.0f} ms per MiB, interval {lo:.0f} to {hi:.0f} "
              f"(minus {b - lo:.0f}, plus {hi - b:.0f})")
    widths = [(slope(p) - ci(p)[0], ci(p)[1] - slope(p)) for _, p in firsts]
    print(f"first-request uncertainty: {min(w for pair in widths for w in pair):.0f} to "
          f"{max(w for pair in widths for w in pair):.0f} ms either way (about 30 to 70 ms either way)")
    fs = [slope(p) for _, p in firsts]
    alls = [slope(sw_all)] + [slope(p) for _, p in sorted(ca.items())]
    print(f"first-request slopes span {min(fs):.0f} to {max(fs):.0f} ms per MiB (about 140 to 200); "
          f"all-request slopes span {min(alls):.0f} to {max(alls):.0f} (about 100)")
    print(f"2 MiB: first request {2 * min(fs):.0f} to {2 * max(fs):.0f} ms (roughly 280 to 400); "
          f"all requests {2 * min(alls):.0f} to {2 * max(alls):.0f} ms (about 200)")
    base = st.median([x for m, x in sw_all if m == 0])
    extra8 = st.median([x for m, x in sw_all if m == 8]) - base
    st8 = st.median(st_by[8])
    print(f"8 MiB reported startup {st8:.0f} ms is {st8 / extra8:.1%} of the extra {extra8:.0f} ms (about 4%)")
    for m in (4, 8):
        old, new = stc[("2026-03-01", m)], stc[("2026-11-17", m)]
        lo_r, hi_r = min(new) / min(old), max(new) / max(old)
        print(f"{m} MiB startup ratio new/old: {lo_r:.1f} to {hi_r:.1f} times "
              f"(range ends {min(new)}/{min(old)} and {max(new)}/{max(old)}; about {lo_r:.0f} to {hi_r:.0f} times)")


summary()
