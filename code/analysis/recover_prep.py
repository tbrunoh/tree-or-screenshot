"""Archive and remove the run records that ended in an infrastructure error, so the resumable runner reruns them.
Each record is copied to s4b/confirm/<block>/superseded_v4/ before the original is deleted."""
import json
from google.cloud import storage
P = "publications-516201"
b = storage.Client(project=P).bucket(P + "-crawl")
d = json.load(open("/home/tombruno/s4/diag4.json"))
n = 0
for blk, errs in d["errors"].items():
    for e in errs:
        if e["outcome"] not in ("error", "model_error"):
            continue  # timeouts are the agent's own outcome under the registration, not infrastructure losses
        src = b.blob(f"s4b/confirm/{blk}/runs/{e['name']}.json")
        if not src.exists():
            continue
        b.copy_blob(src, b, f"s4b/confirm/{blk}/superseded_v4/{e['name']}.json")
        src.delete(); n += 1
print("archived and removed", n, "error records")
