"""Study 4 Part B runner, one Cloud Run task per site.

Each task takes one site from the run plan and runs that site's runs one at a time (one request at a time per site).
Within a site, tasks run in random order, and each task's runs (views, sizes, models) run back to back in random
order, so all views of a task start within one hour. Each run's log goes to Cloud Storage; a run already logged is
skipped, so a rerun resumes. Spend is checked before every run against the site's share of the block cap.

Env: PLAN (gs://... run plan JSON), OUT (gs prefix), CAP_USD (block cap), GCP_PROJECT, CLOUD_RUN_TASK_INDEX."""
import base64, json, os, random, time, traceback

import requests
from google.cloud import storage
from playwright.sync_api import sync_playwright

import models4
from grade4 import grade
from s4_agent import Run

P = os.environ["GCP_PROJECT"]
IDX = int(os.environ.get("CLOUD_RUN_TASK_INDEX", "0"))


def secret(name):
    tok = models4.gtoken()
    r = requests.get(f"https://secretmanager.googleapis.com/v1/projects/{P}/secrets/{name}/versions/latest:access",
                     headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    r.raise_for_status()
    return base64.b64decode(r.json()["payload"]["data"]).decode().strip()


def gs(path):
    b, k = path[5:].split("/", 1)
    return storage.Client(project=P).bucket(b).blob(k)


def main():
    plan = json.loads(gs(os.environ["PLAN"]).download_as_text())
    sites = sorted({r["site"] for r in plan["runs"]})
    if IDX >= len(sites):
        return
    site = sites[IDX]
    runs = [r for r in plan["runs"] if r["site"] == site]
    tasks = {t["id"]: t for t in plan["tasks"]}
    # each site's share of the block cap is proportional to its planned runs (sandbox apps carry ten tasks each)
    cap = float(os.environ.get("CAP_USD", "10")) * len(runs) / len(plan["runs"])
    out = os.environ["OUT"].rstrip("/")
    keys = {"anthropic": secret("Claude"), "openai": secret("OpenAI")}
    jwk = json.loads(secret("web-bot-auth-key"))
    rng = random.Random(f"{plan['seed']}-{site}")
    order = sorted({r["task"] for r in runs}); rng.shuffle(order)
    spent, done = 0.0, 0
    maxruns = int(os.environ.get("MAXRUNS", "100000"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-dev-shm-usage"])
        for tid in order:
            mine = [r for r in runs if r["task"] == tid]; rng.shuffle(mine)
            for r in mine:
                name = (f"{r['task']}_{r['view']}_{r['size']}_{r['model'].replace(':', '-')}" + (f"_{r['probe']}" if r.get("probe") else "")
                        + ("_ablate" if r.get("ablate") else "") + (f"_res-{r['resolution']}" if r.get("resolution") else "")
                        + (f"_det-{r['detail']}" if r.get("detail") else "") + (f"_scale-{r['scale']}" if r.get("scale") else "") + (f"_rep{r['rep']}" if r.get("rep") else ""))
                blob = gs(f"{out}/runs/{name}.json")
                if blob.exists():
                    try:
                        spent += json.loads(blob.download_as_text()).get("cost", 0)
                    except Exception:
                        pass
                    continue
                if done >= maxruns:
                    break
                if spent >= cap:
                    print(json.dumps({"site": site, "skip": name, "reason": "site share of block cap reached", "spent": spent}), flush=True)
                    continue
                t0 = time.time()
                for attempt in (1, 2):  # a run lost to an infrastructure error is rerun once, straight away
                    try:
                        probe = plan.get("probes", {}).get(r["probe"]) if r.get("probe") else None
                        cls = Run
                        if r["view"] == "vendor":  # block 4: the vendor computer use tool arm
                            from vendor_cu import VendorRun as cls
                        log = cls(browser, tasks[tid], "shot" if r["view"] == "vendor" else r["view"], r["size"], r["model"], keys, P, jwk=jwk, probe=probe,
                                  ablate=bool(r.get("ablate")), resolution=r.get("resolution"),
                                  detail=r.get("detail") or "high", **({"scale": r["scale"]} if r.get("scale") else {})).run()
                    except Exception as e:
                        log = {"task": tid, "site": site, "view": r["view"], "size": r["size"], "model": r["model"],
                               "outcome": "error", "error": traceback.format_exc()[-1500:], "cost": 0, "requests": []}
                        try:
                            browser.close()
                        except Exception:
                            pass
                        browser = pw.chromium.launch(args=["--disable-dev-shm-usage"])
                    log["attempt"] = attempt
                    if log.get("outcome") not in ("error", "model_error"):  # model_error: the vendor API failed after its retries
                        break
                    spent += log.get("cost", 0)
                t = tasks[tid]
                ok_answer = grade(t, log.get("answer")) if t.get("truth") else True
                ok_state = log.get("state_ok", False) if t.get("state") else True
                log["completed"] = bool(log.get("outcome") == "answered" and ok_answer and ok_state)
                log["run_name"], log["block"], log["started_utc"] = name, plan["block"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0))
                blob.upload_from_string(json.dumps(log, default=str), content_type="application/json")
                spent += log.get("cost", 0); done += 1
                print(json.dumps({"site": site, "run": name, "outcome": log.get("outcome"), "completed": log["completed"],
                                  "cost": round(log.get("cost", 0), 5), "sec": log.get("seconds"), "spent": round(spent, 4)}), flush=True)
        browser.close()
    print(json.dumps({"site": site, "runs_done": done, "spent": round(spent, 4)}), flush=True)


if __name__ == "__main__":
    main()
