"""Extra descriptives for the Study 4 draft (registered data set): probe following by model and placement,
label ablation against the matching core sandbox runs, spend by block, and BLOCKED answers in failed core runs."""
import json, collections as C
H = "/home/tombruno/s4"
T0 = "2026-12-08T01:40:00Z"
LOSS = ("error", "model_error")
def rd(p):
    try: return [json.loads(l) for l in open(p) if l.strip()]
    except FileNotFoundError: return []
B = ["core", "probes", "factorial", "ablation", "ladder", "repeats", "vendor", "frontier"]
cur = {b: rd(f"{H}/cache/{b}_runs.jsonl") for b in B}
sup = {b: rd(f"{H}/cache/{b}_superseded.jsonl") for b in B}
reg = {b: [r for r in cur[b] if (r.get("started_utc") or "") < T0] + sup[b] for b in B}
rec_new = {b: [r for r in cur[b] if (r.get("started_utc") or "") >= T0] for b in B}
ok = lambda r: r.get("outcome") not in LOSS
pl = json.load(open(f"{H}/tasks/probes_plan.json"))["probes"]
out = {}
# probes by model, placement, view
t = C.defaultdict(lambda: [0, 0])
for r in reg["probes"]:
    if not ok(r): continue
    k = f"{r['model']}|{pl[r['probe']]['placement']}|{r['view']}"
    t[k][0] += bool(r.get("probe_followed")); t[k][1] += 1
out["probe_followed_by_model"] = {k: f"{a}/{n}" for k, (a, n) in sorted(t.items())}
# label ablation vs core sandbox runs at desktop for the same tasks, views and models
abl = [r for r in reg["ablation"] if ok(r)]
keys = {(r["task"], r["view"], r["model"]) for r in abl}
core_sb = [r for r in reg["core"] if ok(r) and r["size"] == "desktop" and (r["task"], r["view"], r["model"]) in keys]
def rate(rs):
    return f"{sum(bool(r.get('completed')) for r in rs)}/{len(rs)}"
out["ablation_vs_core"] = {v: {"ablated": rate([r for r in abl if r["view"] == v]), "core_labels": rate([r for r in core_sb if r["view"] == v])}
                           for v in ("tree", "vtree", "shot", "routed")}
# spend
out["spend_registered"] = {b: round(sum(r.get("cost") or 0 for r in reg[b]), 2) for b in B}
out["spend_recovery_so_far"] = {b: round(sum(r.get("cost") or 0 for r in rec_new[b]), 2) for b in B}
out["recovery_runs_so_far"] = {b: len(rec_new[b]) for b in B}
out["recovery_losses_so_far"] = {b: sum(not ok(r) for r in rec_new[b]) for b in B}
# failed core runs whose final answer is BLOCKED, by site
fails = [r for r in reg["core"] if ok(r) and not r.get("completed")]
blk = [r for r in fails if str(r.get("answer") or "").strip().upper().startswith("BLOCKED")]
out["failed_core"] = len(fails)
out["failed_core_answer_blocked"] = len(blk)
out["blocked_by_site_top"] = C.Counter(r["site"] for r in blk).most_common(12)
out["blocked_by_model"] = C.Counter(r["model"] for r in blk).most_common()
out["blocked_one_request"] = sum((r.get("n_requests") or 0) <= 1 for r in blk)
# completion by model and view (registered core)
cm = C.defaultdict(lambda: [0, 0])
for r in reg["core"]:
    if ok(r):
        k = f"{r['model']}|{r['view']}"; cm[k][0] += bool(r.get("completed")); cm[k][1] += 1
out["core_completion_by_model_view"] = {k: f"{a}/{n}" for k, (a, n) in sorted(cm.items())}
json.dump(out, open(f"{H}/muse/extra.json", "w"), indent=1)
print("EXTRA_DONE")
