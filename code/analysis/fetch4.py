"""Snapshot every Study 4 run record and the preflight records from Cloud Storage into ~/s4/cache, with retries."""
import json, os, time
from concurrent.futures import ThreadPoolExecutor
from google.cloud import storage
from google.api_core.retry import Retry

P = "publications-516201"
HOME = "/home/tombruno/s4"
os.makedirs(f"{HOME}/cache", exist_ok=True)
c = storage.Client(project=P)
RETRY = Retry(initial=1.0, maximum=20.0, multiplier=2.0, deadline=600.0)


def listing(prefix):
    for a in range(5):
        try:
            return [b for b in c.list_blobs(P + "-crawl", prefix=prefix, retry=RETRY, timeout=120)]
        except Exception as e:
            print("listing retry", prefix, e); time.sleep(10 * (a + 1))
    raise SystemExit("listing failed " + prefix)


def get(b):
    for a in range(5):
        try:
            return b.download_as_bytes(timeout=60, retry=RETRY)
        except Exception:
            time.sleep(3 * (a + 1))
    return None


def snap(prefix, out, suffix=".json"):
    blobs = [b for b in listing(prefix) if b.name.endswith(suffix)]
    with ThreadPoolExecutor(48) as ex:
        data = list(ex.map(get, blobs))
    bad = sum(d is None for d in data)
    with open(out, "w") as f:
        for b, d in zip(blobs, data):
            if d is None:
                continue
            if suffix == ".jsonl":
                f.write(d.decode().rstrip("\n") + "\n")
            else:
                f.write(json.dumps(json.loads(d)) + "\n")
    print(prefix, len(blobs), "files", bad, "failed")


for blk in ["core", "probes", "factorial", "ablation", "ladder", "repeats", "vendor", "frontier"]:
    snap(f"s4b/confirm/{blk}/runs/", f"{HOME}/cache/{blk}_runs.jsonl")
    snap(f"s4b/confirm/{blk}/superseded_v4/", f"{HOME}/cache/{blk}_superseded.jsonl")
snap("s4b/confirm/pre/", f"{HOME}/cache/pre.jsonl", ".jsonl")
print("FETCH_DONE")
