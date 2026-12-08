"""Losses that remain after the recovery pass: block, model, site and the error text, grouped."""
import json, collections as C
H = "/home/tombruno/s4"
T0 = "2026-12-08T01:40:00Z"
out = {}
for b in ["core", "probes", "factorial", "ablation", "ladder", "repeats", "vendor", "frontier"]:
    try:
        rs = [json.loads(l) for l in open(f"{H}/cache/{b}_runs.jsonl") if l.strip()]
    except FileNotFoundError:
        continue
    bad = [r for r in rs if (r.get("started_utc") or "") >= T0 and r.get("outcome") in ("error", "model_error")]
    g = C.Counter()
    ex = {}
    for r in bad:
        e = str(r.get("error") or r.get("answer") or "")[:160]
        k = f"{r.get('model')} | {r.get('site')} | {r.get('outcome')} | {e[:90]}"
        g[k] += 1
        ex.setdefault(k, r.get("run_name"))
    out[b] = [{"n": n, "key": k, "example": ex[k]} for k, n in g.most_common()]
json.dump(out, open(f"{H}/muse/diag6.json", "w"), indent=1)
print("DIAG6_DONE")
