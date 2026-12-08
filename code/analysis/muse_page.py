"""Builds ~/s4/muse/index.html: one Copy button per Muse batch, plus the 100 model labels for scoring.
Serve with: cd ~/s4/muse && python3 -m http.server 8080 (Cloud Shell web preview)."""
import json, html
H = "/home/tombruno/s4"
sample = json.load(open(f"{H}/muse_sample.json"))
labs = {json.loads(l)["run"]: json.loads(l)["label"] for l in open(f"{H}/labels_model.jsonl")}
rows = [f"{s['n']}\t{s['run']}\t{labs.get(s['run'])}" for s in sample]
parts = ["<!doctype html><meta charset=utf-8><title>muse</title><body style='font:14px sans-serif'>"]
for b in range(1, 11):
    t = open(f"{H}/muse/batch_{b:02d}.txt").read()
    parts.append(f"<button id=b{b} style='font-size:20px;margin:6px' onclick=\"navigator.clipboard.writeText(document.getElementById('t{b}').value).then(()=>this.textContent='copied {b}')\">Copy batch {b}</button>"
                 f"<textarea id=t{b} style='display:none'>{html.escape(t)}</textarea>")
parts.append("<pre id=model>" + html.escape("\n".join(rows)) + "</pre>")
open(f"{H}/muse/index.html", "w").write("".join(parts))
print("PAGE_OK", len(rows))
