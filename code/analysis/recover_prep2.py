"""Recovery round 2: archive the recovery-pass records lost to the two harness bugs fixed in v6 (Gemini HTTP 401 from an
expired token; Claude vendor tool HTTP 400 over a thinking block), so the resumable runner reruns them. Site-side
losses (page timeouts, redirect loops) are left as they are. Copies go to s4b/confirm/<block>/superseded_v5/."""
import json
from google.cloud import storage
P = "publications-516201"
T0 = "2026-12-08T01:40:00Z"
b = storage.Client(project=P).bucket(P + "-crawl")
n = 0
for blk in ("core", "factorial", "repeats", "vendor", "frontier"):
    for bl in b.list_blobs(prefix=f"s4b/confirm/{blk}/runs/"):
        if not bl.name.endswith(".json"):
            continue
        r = json.loads(bl.download_as_bytes(timeout=60))
        if (r.get("started_utc") or "") < T0 or r.get("outcome") != "model_error":
            continue
        e = str(r.get("error") or "")
        if "HTTP 401" in e or "Invalid `signature` in `thinking` block" in e:
            b.copy_blob(bl, b, bl.name.replace("/runs/", "/superseded_v5/"))
            bl.delete(); n += 1
print("archived and removed", n, "records lost to the v6 bugs")
