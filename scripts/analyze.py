"""Summarise every file in data/ into the tables used in the README.

Usage: python3 scripts/analyze.py
Reports medians and p75 per size (and per compatibility date / layout / location),
plus a least-squares slope in ms per MiB of gzip upload.
"""

import glob
import json
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def p(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))]


def slope(points):
    xs, ys = zip(*points)
    mx, my = st.mean(xs), st.mean(ys)
    return sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x in xs)


def sweep(path):
    # round mib startup_ms upload cold_s "warm_s warm_s ..."  (first experiment: full TTFB incl. TLS)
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
    print(f"slope: {slope([(m, x) for m, d in by.items() for x in d['t']]):.0f} ms per MiB")


def local(path):
    g = {}
    for line in open(path):
        rnd, cd, m, layout, s, up, k, t = line.rstrip("\n").split("\t")
        a, f, code = t.split()
        d = g.setdefault((cd, int(m), layout), {"st": [], "srv": []})
        if s != "NA" and k == "1":
            d["st"].append(int(s))
        d["srv"].append((float(f) - float(a)) * 1000)
    print(f"\n## {os.path.basename(path)} (server time = TTFB minus DNS/TCP/TLS)")
    print("| compat date | MiB gzip | layout | reported startup ms | server median ms | p75 | n |")
    print("|---|---|---|---|---|---|---|")
    for key in sorted(g):
        d = g[key]
        print(f"| {key[0]} | {key[1]} | {key[2]} | {sorted(d['st']) or 'n/a'} | {st.median(d['srv']):.0f} | {p(d['srv'], .75):.0f} | {len(d['srv'])} |")
    for cd in sorted({k[0] for k in g}):
        pts = [(k[1], x) for k, d in g.items() if k[0] == cd for x in d["srv"]]
        print(f"slope {cd}: {slope(pts):.0f} ms per MiB")


def geo(path):
    rows = [json.loads(line) for line in open(path)]
    by, allm = {}, {}
    for r in rows:
        if r.get("firstByte") is None:
            continue
        by.setdefault((r["country"], r["city"]), {}).setdefault(r["mib"], []).append(r["firstByte"])
        allm.setdefault(r["mib"], []).append(r["firstByte"])
    sizes = sorted(allm)
    print(f"\n## {os.path.basename(path)} (Globalping firstByte = server phase, ms, median over rounds)")
    print("| location | " + " | ".join(f"{m} MiB" for m in sizes) + " |")
    print("|---|" + "---|" * len(sizes))
    for loc, d in sorted(by.items()):
        print(f"| {loc[1]}, {loc[0]} | " + " | ".join(f"{st.median(d[m]):.0f}" if m in d else "-" for m in sizes) + " |")
    print("| **all** | " + " | ".join(f"**{st.median(allm[m]):.0f}**" for m in sizes) + " |")
    print(f"slope: {slope([(m, x) for m, v in allm.items() for x in v]):.0f} ms per MiB")


for f in sorted(glob.glob(os.path.join(ROOT, "data", "*"))):
    name = os.path.basename(f)
    if name.endswith(".jsonl"):
        geo(f)
    elif "size-sweep" in name:
        sweep(f)
    elif name.endswith(".tsv"):
        local(f)
