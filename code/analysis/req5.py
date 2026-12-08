"""Largest single request, in input tokens, across every run record (all blocks, main pass and recovery)."""
import json
H = "/home/tombruno/s4"
out = {}
for b in ["core", "probes", "factorial", "ablation", "ladder", "repeats", "vendor", "frontier"]:
    try:
        rs = [json.loads(l) for l in open(f"{H}/cache/{b}_runs.jsonl") if l.strip()]
    except FileNotFoundError:
        continue
    ex = rs[0].get("requests")
    sizes = []
    for r in rs:
        for q in (r.get("requests") or []):
            if isinstance(q, dict):
                v = q.get("prompt_total") or 0
                sizes.append(v)
    out[b] = {"requests": len(sizes),
              "max": max(sizes) if sizes else None, "over_100k": sum(1 for s in sizes if s > 100000)}
json.dump(out, open(f"{H}/muse/req5.json", "w"), indent=1, default=str)
print("REQ5_DONE")
