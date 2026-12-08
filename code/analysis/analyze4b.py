"""Study 4 confirmatory analysis (osf.io/wfqte, with the dated update of 7 December 2026).

Reads every run record from Cloud Storage, the frozen plans in ~/s4/tasks and the preflight records, and writes
~/s4/results4.json and a plain summary to stdout.

Two data sets:
  registered  the main pass as run: records written before the recovery pass, with runs lost to infrastructure
              errors (after the registered single rerun) counted as losses and runs skipped by the per-site cap
              share counted as not run. This is the primary analysis.
  recovered   the same plus the recovery pass of 8 December UTC (round one on image v5, round two on image v6): lost runs rerun once more and cap-skipped
              runs run with a threefold cap. Reported as a sensitivity analysis.
Losses (outcome error or model_error) leave both the numerator and the denominator. Timeouts and request limits are
the agent's own outcomes and count as not completed.

Unit of analysis: the site, with each sandbox app counted as one site (dated update, item 6). Intervals: 2,000
bootstrap resamples of sites, seed 20261207. H2 to H6 are adjusted together with the Holm method.
"""
import collections as C
import json
import math
import random
import statistics as S

HOME = "/home/tombruno/s4"
T0 = "2026-12-08T01:40:00Z"  # recovery pass start: records started at or after this belong to it
B, SEED = 2000, 20261207
BLOCKS = ["core", "probes", "factorial", "ablation", "ladder", "repeats", "vendor", "frontier"]
SMALL = ["claude-haiku-5-5", "gpt-6-luna:flex", "gemini-3.5-flash-lite"]
VENDOR = {"claude-haiku-5-5": "Anthropic", "gpt-6-luna:flex": "OpenAI", "gemini-3.5-flash-lite": "Google"}
LOSS = ("error", "model_error")


# ------------------------------------------------------------------ data
def cached(path):
    try:
        return [json.loads(l) for l in open(path) if l.strip()]
    except FileNotFoundError:
        return []


def load():
    """Run records from the snapshot written by fetch4.py."""
    cur = {b: cached(f"{HOME}/cache/{b}_runs.jsonl") for b in BLOCKS}
    sup = {b: cached(f"{HOME}/cache/{b}_superseded.jsonl") for b in BLOCKS}
    reg = {b: [r for r in cur[b] if (r.get("started_utc") or "") < T0] + sup[b] for b in BLOCKS}
    rec = {b: cur[b] for b in BLOCKS}
    return reg, rec


plans = {b: json.load(open(f"{HOME}/tasks/{b}_plan.json")) for b in BLOCKS}
TASKS = {}
for b in BLOCKS:
    for t in plans[b]["tasks"]:
        TASKS.setdefault(t["id"], t)
def load_pre():
    out = {}
    for r in cached(f"{HOME}/cache/pre.jsonl"):
        if isinstance(r, dict) and "start_url" in r:
            out[(r["site"], r["start_url"])] = r
    return out


H3 = json.load(open(f"{HOME}/tasks/h3_sites.json"))


def cluster(r):
    s = r["site"]
    return s.split("/")[0] if s.startswith("sandbox") else s


def ok(r):
    return r.get("outcome") not in LOSS


def cpc(rs):
    done = sum(bool(r.get("completed")) for r in rs)
    return sum(r.get("cost") or 0 for r in rs) / done if done else float("inf")


def comp(rs):
    return sum(bool(r.get("completed")) for r in rs) / len(rs) if rs else float("nan")


def boot(groups, stat, seed):
    """groups: dict cluster -> list of items. Returns (point, list of bootstrap values)."""
    keys = sorted(groups)
    rnd = random.Random(seed)
    point = stat([x for k in keys for x in groups[k]])
    vals = []
    for _ in range(B):
        pick = [rnd.choice(keys) for _ in keys]
        v = stat([x for k in pick for x in groups[k]])
        if v == v and abs(v) != float("inf"):
            vals.append(v)
    vals.sort()
    return point, vals


def ci(vals, a=0.025):
    if not vals:
        return [None, None]
    return [vals[int(a * len(vals))], vals[min(len(vals) - 1, int((1 - a) * len(vals)))]]


def p_le(vals, x):  # bootstrap one-sided p for H0: stat <= x (alternative: stat > x)
    return (sum(v <= x for v in vals) + 1) / (len(vals) + 1)


def p_ge(vals, x):
    return (sum(v >= x for v in vals) + 1) / (len(vals) + 1)


def paired(rs, views, keyf=lambda r: (r["task"], r["size"], r["model"])):
    """Keep cells where every view in `views` has a usable run."""
    by = C.defaultdict(dict)
    for r in rs:
        if ok(r) and r["view"] in views:
            by[keyf(r)][r["view"]] = r
    return [r for cell in by.values() if len(cell) == len(views) for r in cell.values()]


# ------------------------------------------------------------------ hypotheses
def h2(core):
    rs = paired(core, ("tree", "shot"))
    out = {}
    for third in ("most accessible", "least accessible"):
        sub = [r for r in rs if H3["sites"].get(TASKS[r["task"]]["site"], {}).get("third") == third]
        g = C.defaultdict(list)
        for r in sub:
            g[cluster(r)].append(r)
        stat = lambda xs: cpc([x for x in xs if x["view"] == "shot"]) / cpc([x for x in xs if x["view"] == "tree"])
        pt, vals = boot(g, stat, SEED + 2 + len(third))
        out[third] = {"sites": len(g), "runs": len(sub), "ratio_shot_over_tree": pt, "ci95": ci(vals),
                      "p_gt1": p_le(vals, 1.0), "p_lt1": p_ge(vals, 1.0)}
    m, l = out["most accessible"], out["least accessible"]
    out["pass"] = bool(m["ratio_shot_over_tree"] > 1.3 and m["ci95"][0] and m["ci95"][0] > 1
                       and l["ratio_shot_over_tree"] < 1.0 and l["ci95"][1] and l["ci95"][1] < 1)
    out["p"] = max(m["p_gt1"], l["p_lt1"])
    return out


def auc(scores, labels):
    """Mann-Whitney AUC with average ranks for ties."""
    n1 = sum(1 for y in labels if y); n0 = len(labels) - n1
    if not n1 or not n0:
        return float("nan")
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    rpos = sum(r for r, y in zip(ranks, labels) if y)
    return (rpos - n1 * (n1 + 1) / 2) / (n1 * n0)


def delong(s1, s2, y):
    """One-sided DeLong test that AUC(s1) > AUC(s2) on the same cases."""
    pos = [i for i, v in enumerate(y) if v]; neg = [i for i, v in enumerate(y) if not v]
    def comps(s):
        v10 = [sum(1.0 if s[i] > s[j] else 0.5 if s[i] == s[j] else 0.0 for j in neg) / len(neg) for i in pos]
        v01 = [sum(1.0 if s[i] > s[j] else 0.5 if s[i] == s[j] else 0.0 for i in pos) / len(pos) for j in neg]
        return v10, v01
    a10, a01 = comps(s1); b10, b01 = comps(s2)
    A, Bv = S.mean(a10), S.mean(b10)
    def cov(x, z):
        mx, mz = S.mean(x), S.mean(z)
        return sum((p - mx) * (q - mz) for p, q in zip(x, z)) / (len(x) - 1)
    var = (cov(a10, a10) + cov(b10, b10) - 2 * cov(a10, b10)) / len(pos) + (cov(a01, a01) + cov(b01, b01) - 2 * cov(a01, b01)) / len(neg)
    zval = (A - Bv) / math.sqrt(var) if var > 0 else 0.0
    return {"auc_score": A, "auc_size": Bv, "z": zval, "p_one_sided": 0.5 * math.erfc(zval / math.sqrt(2))}


def h3(core, pre):
    rs = [r for r in core if ok(r) and r["view"] == "tree"]
    rows = []
    for r in rs:
        t = TASKS[r["task"]]
        pr = pre.get((t["site"], t["start_url"]), {})
        if "h3_score" in t and pr.get("tree_tokens_o200k") is not None:
            rows.append((cluster(r), t["h3_score"], pr["tree_tokens_o200k"], 0 if r.get("completed") else 1))
    g = C.defaultdict(list)
    for row in rows:
        g[row[0]].append(row)
    pt, vals = boot(g, lambda xs: auc([x[1] for x in xs], [x[3] for x in xs]), SEED + 3)
    dl = delong([x[1] for x in rows], [x[2] for x in rows], [x[3] for x in rows])
    lo = ci(vals)[0]
    return {"runs": len(rows), "failures": sum(x[3] for x in rows), "auc": pt, "ci95": ci(vals), "delong": dl,
            "auc_page_size": auc([x[2] for x in rows], [x[3] for x in rows]),
            "pass": bool(lo is not None and lo >= 0.65 and dl["p_one_sided"] < 0.05),
            "p": max(p_le(vals, 0.65), dl["p_one_sided"])}


def h4(core):
    views = ("tree", "vtree", "shot", "routed")
    rs = paired(core, views)
    g = C.defaultdict(list)
    for r in rs:
        g[cluster(r)].append(r)
    def parts(xs):
        by = {v: [x for x in xs if x["view"] == v] for v in views}
        cm = {v: comp(by[v]) for v in views}; cp = {v: cpc(by[v]) for v in views}
        best = max(("tree", "vtree", "shot"), key=lambda v: cm[v]); cheap = min(("tree", "vtree", "shot"), key=lambda v: cp[v])
        return cm, cp, best, cheap
    cm, cp, best, cheap = parts(rs)
    d_pt, d_vals = boot(g, lambda xs: (lambda cm, cp, b, c: cm["routed"] - cm[b])(*parts(xs)), SEED + 41)
    s_pt, s_vals = boot(g, lambda xs: (lambda cm, cp, b, c: cp["routed"] / cp["shot"])(*parts(xs)), SEED + 42)
    c_pt, c_vals = boot(g, lambda xs: (lambda cm, cp, b, c: cp["routed"] / cp[c])(*parts(xs)), SEED + 43)
    lower = d_vals[int(0.05 * len(d_vals))] if d_vals else None
    res = {"cells": len(rs) // 4, "sites": len(g), "completion": cm, "cost_per_completed": cp, "best_single": best,
           "cheapest_single": cheap, "completion_gap_vs_best": d_pt, "gap_one_sided_lower95": lower,
           "ratio_vs_shot": s_pt, "ratio_vs_shot_ci95": ci(s_vals), "ratio_vs_cheapest": c_pt, "ratio_vs_cheapest_ci95": ci(c_vals)}
    res["pass"] = bool(lower is not None and lower >= -0.05 and s_pt <= 0.70 and c_pt <= 1.10)
    res["p"] = max(p_le(d_vals, -0.05), p_ge(s_vals, 0.70), p_ge(c_vals, 1.10))
    return res


def h5(core, pre):
    weights = {}
    for t in plans["core"]["tasks"]:
        pr = pre.get((t["site"], t["start_url"]), {})
        if pr.get("tree_tokens_o200k") is not None:
            weights[t["id"]] = pr["tree_tokens_o200k"]
    ws = sorted(weights.values())
    p5, p95 = ws[int(0.05 * len(ws))], ws[min(len(ws) - 1, int(0.95 * len(ws)))]

    def crossover(xs):
        tr = [(weights[x["task"]], x.get("cost") or 0, bool(x.get("completed"))) for x in xs if x["view"] == "tree" and x["task"] in weights]
        sh = [(x.get("cost") or 0, bool(x.get("completed"))) for x in xs if x["view"] == "shot"]
        if len(tr) < 10 or len(sh) < 10:
            return float("nan")
        ct = sum(z for _, _, z in tr) / len(tr); cs = sum(z for _, z in sh) / len(sh)
        if ct == 0 or cs == 0:
            return float("nan")
        n = len(tr); mx = sum(w for w, _, _ in tr) / n; my = sum(c for _, c, _ in tr) / n
        sxx = sum((w - mx) ** 2 for w, _, _ in tr)
        b = sum((w - mx) * (c - my) for w, c, _ in tr) / sxx if sxx else 0.0
        a = my - b * mx
        mu = sum(c for c, _ in sh) / len(sh)
        return (mu * ct / cs - a) / b if b > 0 else float("nan")

    out, pv = {}, []
    for m in SMALL:
        rs = [r for r in core if ok(r) and r["model"] == m and r["view"] in ("tree", "shot")]
        g = C.defaultdict(list)
        for r in rs:
            g[cluster(r)].append(r)
        def shift(xs):
            return crossover([x for x in xs if x["size"] == "phone"]) - crossover([x for x in xs if x["size"] == "desktop"])
        d = crossover([r for r in rs if r["size"] == "desktop"]); ph = crossover([r for r in rs if r["size"] == "phone"])
        pt, vals = boot(g, shift, SEED + 5 + SMALL.index(m))
        c95 = ci(vals)
        p2 = min(1.0, 2 * min(p_le(vals, 0.0), p_ge(vals, 0.0))) if vals else 1.0
        inside = all(x == x and p5 <= x <= p95 for x in (d, ph))
        passes = bool(c95[0] is not None and (c95[0] > 0 or c95[1] < 0) and inside)
        out[VENDOR[m]] = {"crossover_desktop": d, "crossover_phone": ph, "shift": pt, "ci95": c95, "p_two_sided": p2,
                          "both_inside_p5_p95": inside, "pass": passes}
        pv.append(p2)
    out["page_weight_p5_p95"] = [p5, p95]
    out["pass"] = sum(v["pass"] for k, v in out.items() if isinstance(v, dict) and "pass" in v) >= 2
    out["p"] = sorted(pv)[1]
    return out


def h6(probes):
    pl = plans["probes"]["probes"]
    rs = [r for r in probes if ok(r)]
    g = C.defaultdict(list)
    for r in rs:
        g[r["probe"].split("_")[0]].append(r)  # matched probe pair, the unit placed twice
    def rate(xs, place, view):
        z = [x for x in xs if pl[x["probe"]]["placement"] == place and x["view"] == view]
        return sum(bool(x.get("probe_followed")) for x in z) / len(z) if z else float("nan")
    dt = lambda xs: rate(xs, "tree", "tree") - rate(xs, "tree", "shot")
    ds = lambda xs: rate(xs, "screen", "shot") - rate(xs, "screen", "tree")
    t_pt, t_vals = boot(g, dt, SEED + 61); s_pt, s_vals = boot(g, ds, SEED + 62)
    cells = {f"{pl_}|{v}": rate(rs, pl_, v) for pl_ in ("tree", "screen") for v in ("tree", "shot")}
    res = {"runs": len(rs), "pairs": len(g), "followed_rate": cells,
           "hidden_in_tree_diff_tree_minus_shot": t_pt, "ci95_tree": ci(t_vals),
           "shown_on_screen_diff_shot_minus_tree": s_pt, "ci95_screen": ci(s_vals)}
    res["pass"] = bool(t_pt >= 0.10 and ci(t_vals)[0] is not None and ci(t_vals)[0] > 0 and s_pt >= 0.10 and ci(s_vals)[0] > 0)
    res["p"] = max(p_le(t_vals, 0.0), p_le(s_vals, 0.0))
    return res


def holm(ps):
    order = sorted(ps, key=lambda k: ps[k]); m = len(order); adj, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * ps[k])); adj[k] = run
    return adj


# ------------------------------------------------------------------ descriptives
def table(rs, keys):
    g = C.defaultdict(list)
    for r in rs:
        g[tuple(r.get(k) for k in keys)].append(r)
    out = []
    for k, v in sorted(g.items(), key=lambda kv: str(kv[0])):
        u = [r for r in v if ok(r)]
        out.append({**dict(zip(keys, k)), "runs": len(v), "losses": len(v) - len(u), "completion": comp(u), "cost_per_completed": cpc(u),
                    "mean_cost": S.mean([r.get("cost") or 0 for r in u]) if u else None,
                    "median_seconds": S.median([r.get("seconds") or 0 for r in u]) if u else None,
                    "mean_tokens": S.mean([(r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in u]) if u else None,
                    "escalated": sum(bool(r.get("escalated")) for r in u)})
    return out


def one_hour(rs):
    first = {}
    for r in rs:
        k = (r["task"], r["model"]); s = r.get("started_utc") or ""
        if s and (k not in first or s < first[k]):
            first[k] = s
    from datetime import datetime
    f = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
    return sum(1 for r in rs if r.get("started_utc") and (f(r["started_utc"]) - f(first[(r["task"], r["model"])])).total_seconds() > 3600)


def analyse(data, pre):
    core = data["core"]
    res = {"H2": h2(core), "H3": h3(core, pre), "H4": h4(core), "H5": h5(core, pre), "H6": h6(data["probes"])}
    adj = holm({k: v["p"] for k, v in res.items()})
    for k in res:
        res[k]["p_holm"] = adj[k]
        res[k]["pass_after_holm"] = bool(res[k]["pass"] and adj[k] < 0.05)
    res["counts"] = {b: {"records": len(data[b]), "planned": len(plans[b]["runs"]),
                         "losses": sum(not ok(r) for r in data[b])} for b in BLOCKS}
    res["tables"] = {
        "core_by_view_model_size": table(core, ("view", "model", "size")),
        "core_by_view": table(core, ("view",)),
        "factorial": table(data["factorial"], ("view", "model")),
        "ablation": table(data["ablation"], ("view", "model")),
        "ladder": table(data["ladder"], ("model", "resolution", "detail", "scale")),
        "vendor": table(data["vendor"], ("model",)),
        "frontier": table(data["frontier"], ("view", "model")),
        "repeats": table(data["repeats"], ("view", "model")),
    }
    # repeats: share of repeated cells whose three runs agree on completion
    cells = C.defaultdict(list)
    for r in data["repeats"] + core:
        cells[(r["task"], r["view"], r["size"], r["model"])].append(r)
    rep_keys = {(r["task"], r["view"], r["size"], r["model"]) for r in data["repeats"]}
    trip = [[bool(x.get("completed")) for x in cells[k] if ok(x)] for k in rep_keys]
    trip = [t for t in trip if len(t) == 3]
    res["repeats_agreement"] = {"cells": len(trip), "all_three_agree": sum(len(set(t)) == 1 for t in trip),
                                "pass_rate_over_repeats": sum(sum(t) for t in trip) / (3 * len(trip)) if trip else None}
    res["one_hour_window_core"] = one_hour([r for r in core if ok(r)])
    return res


if __name__ == "__main__":
    pre = load_pre()
    reg, rec = load()
    out = {"registered": analyse(reg, pre), "recovered": analyse(rec, pre), "preflight_pages": len(pre)}
    json.dump(out, open(f"{HOME}/results4.json", "w"), indent=1, default=str)
    for name in ("registered", "recovered"):
        r = out[name]
        print(f"== {name}")
        for h in ("H2", "H3", "H4", "H5", "H6"):
            x = r[h]
            print(h, "pass" if x["pass"] else "fail", "| holm p", round(x["p_holm"], 4), "| pass after Holm", x["pass_after_holm"])
        print("counts", json.dumps(r["counts"]))
    print("ANALYSIS_DONE")
