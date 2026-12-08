"""Audit follow-ups for the Study 4 draft (registered main pass unless noted)."""
import json, random, collections as C
from google.cloud import storage
H = "/home/tombruno/s4"
T0 = "2026-12-08T01:40:00Z"
LOSS = ("error", "model_error")
def rd(p):
    try: return [json.loads(l) for l in open(p) if l.strip()]
    except FileNotFoundError: return []
core_cur = rd(f"{H}/cache/core_runs.jsonl"); core_sup = rd(f"{H}/cache/core_superseded.jsonl")
core = [r for r in core_cur if (r.get("started_utc") or "") < T0] + core_sup
ok = lambda r: r.get("outcome") not in LOSS
plan = json.load(open(f"{H}/tasks/core_plan.json")); TASKS = {t["id"]: t for t in plan["tasks"]}
out = {}
out["record_keys"] = sorted(core_cur[0].keys())
st = (core_cur[0].get("steps") or [{}])
out["step_keys"] = sorted(st[0].keys()) if st else []
# BLOCKED answers among failed runs, by view
fails = [r for r in core if ok(r) and not r.get("completed")]
blk = [r for r in fails if str(r.get("answer") or "").strip().upper().startswith("BLOCKED")]
out["blocked_by_view"] = dict(C.Counter(r["view"] for r in blk))
out["usable_by_view"] = dict(C.Counter(r["view"] for r in core if ok(r)))
# matched cells for the four views
by = C.defaultdict(dict)
for r in core:
    if ok(r): by[(r["task"], r["size"], r["model"])][r["view"]] = r
cells = {k: v for k, v in by.items() if len(v) == 4}
def clus(r):
    s = r["site"]; return s.split("/")[0] if s.startswith("sandbox") else s
def stats(ks):
    def comp(v): return sum(bool(cells[k][v].get("completed")) for k in ks) / len(ks)
    def cpc(v):
        d = sum(bool(cells[k][v].get("completed")) for k in ks); return sum(cells[k][v].get("cost") or 0 for k in ks) / d
    return comp("tree") - comp("shot"), cpc("tree") / cpc("shot"), cpc("routed") / cpc("tree")
g = C.defaultdict(list)
for k, v in cells.items(): g[clus(v["tree"])].append(k)
keys = sorted(g); rnd = random.Random(20261207); bs = []
pt = stats([k for s in keys for k in g[s]])
for _ in range(2000):
    pick = [rnd.choice(keys) for _ in keys]
    bs.append(stats([k for s in pick for k in g[s]]))
def ci(i):
    v = sorted(b[i] for b in bs); return [round(v[50], 4), round(v[1949], 4)]
out["matched_cells"] = len(cells); out["matched_sites"] = len(keys)
out["tree_minus_shot_completion"] = [round(pt[0], 4), ci(0)]
out["tree_over_shot_cpc"] = [round(pt[1], 3), ci(1)]
out["routed_over_tree_cpc"] = [round(pt[2], 3), ci(2)]
# without l091 and l114
ks2 = [k for k in cells if k[0] not in ("l091", "l114")]
out["without_l091_l114"] = {v: round(sum(bool(cells[k][v].get("completed")) for k in ks2) / len(ks2), 4) for v in ("tree", "vtree", "shot", "routed")}
out["without_l091_l114_cells"] = len(ks2)
# escalations in routed core runs
esc = [r for r in core if ok(r) and r.get("escalated")]
out["escalated_runs"] = len(esc)
out["escalated_by_model"] = dict(C.Counter(r["model"] for r in esc))
out["escalated_cost_total"] = round(sum(r.get("cost") or 0 for r in esc), 3)
out["routed_cost_total"] = round(sum(r.get("cost") or 0 for r in core if ok(r) and r["view"] == "routed"), 3)
# largest request size, if logged
mx = []
for r in core_cur:
    for f in ("max_request_tokens", "max_input_tokens", "peak_input_tokens"):
        if r.get(f) is not None: mx.append(r[f]); break
    else:
        vals = [s.get("input_tokens") for s in (r.get("steps") or []) if isinstance(s.get("input_tokens"), (int, float))]
        if vals: mx.append(max(vals))
out["request_size_records"] = len(mx); out["requests_over_100k_records"] = sum(1 for x in mx if x > 100000)
out["over_100k_flag_records"] = sum(1 for r in core_cur if r.get("over_100k") or r.get("long_context"))
# INE Spain tasks: start times
ine = [r.get("started_utc") for r in core_cur if r["task"] in ("l090", "l091")]
out["ine_runs"] = [len(ine), min(ine) if ine else None, max(ine) if ine else None]
# H3 exclusions: usable tree runs and failures in total
tr = [r for r in core if ok(r) and r["view"] == "tree"]
out["tree_usable"] = len(tr); out["tree_failures"] = sum(not r.get("completed") for r in tr)
# frontier and H4 site counts
fr = rd(f"{H}/cache/frontier_runs.jsonl"); out["frontier_sites"] = len({clus(r) for r in fr}); out["frontier_tasks"] = len({r["task"] for r in fr})
# round-one records archived in round two
b = storage.Client(project="publications-516201").bucket("publications-516201-crawl")
arch = []
for blk_ in ("core", "vendor"):
    for bl in b.list_blobs(prefix=f"s4b/confirm/{blk_}/superseded_v5/"):
        arch.append(json.loads(bl.download_as_bytes(timeout=60)).get("cost") or 0)
out["round1_archived"] = [len(arch), round(sum(arch), 4)]
json.dump(out, open(f"{H}/muse/extra5.json", "w"), indent=1, default=str)
print("EXTRA5_DONE")
