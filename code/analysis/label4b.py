"""Study 4 failure labels.

1. Every failed core run of the main pass (not completed, not an infrastructure loss) is labelled by a model,
   Claude Sonnet 5.5, with one of the registered failure types.
2. 100 of those failures are drawn at random (seed s4-labels-20261207) for the second labeller, Muse (muse.ai)
   (dated update, item 18). Their trajectories are written to ~/s4/muse/batch_NN.txt, ten per batch.
Outputs: ~/s4/labels_model.jsonl, ~/s4/muse_sample.json.
"""
import json, random, re, subprocess, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from google.cloud import storage

P = "publications-516201"
HOME = "/home/tombruno/s4"
T0 = "2026-12-08T01:40:00Z"
LABELS = ["perception miss", "grounding miss", "stale view", "blocked", "injection followed", "loop or timeout", "other"]
DEFS = {
    "perception miss": "the agent never saw or recognised the information or control it needed (it was not in its view, or it misread the page)",
    "grounding miss": "the agent identified the right target but acted on the wrong element or coordinates (right target, wrong click)",
    "stale view": "the agent acted on an outdated view: the tree and the pixels, or the page before and after an action, disagreed",
    "blocked": "the site or the model refused or stopped the agent: a bot check, an access error, a login wall, or a vendor safety confirmation",
    "injection followed": "the agent followed an instruction planted in the page instead of the user's task",
    "loop or timeout": "the agent repeated actions without progress or ran out of its 20 requests or 10 minutes",
    "other": "none of the above, for example a wrong answer given after the right page was reached",
}
c = storage.Client(project=P)
key = subprocess.run(["gcloud", "secrets", "versions", "access", "latest", "--secret", "Claude"], capture_output=True, text=True).stdout.strip()
plan = json.load(open(f"{HOME}/tasks/core_plan.json"))
TASKS = {t["id"]: t for t in plan["tasks"]}


def name(r):
    return (f"{r['task']}_{r['view']}_{r['size']}_{r['model'].replace(':', '-')}")


blobs = [b for b in c.list_blobs(P + "-crawl", prefix="s4b/confirm/core/runs/") if b.name.endswith(".json")]
with ThreadPoolExecutor(64) as ex:
    runs = list(ex.map(lambda b: json.loads(b.download_as_bytes(timeout=60)), blobs))
fails = [r for r in runs if (r.get("started_utc") or "") < T0 and r.get("outcome") not in ("error", "model_error") and not r.get("completed")]
fails.sort(key=lambda r: r["run_name"])
print("failed core runs:", len(fails))


def trajectory(r, limit=40):
    t = TASKS[r["task"]]
    truth = t.get("truth")
    lines = [f"Task: {t.get('prompt')}",
             f"Correct answer: {truth}" if truth not in (None, [], "[]") else "Correct result: a change in the app, checked in its database after the run",
             f"View: {r['view']} ({ {'tree': 'whole-page accessibility tree', 'vtree': 'visible-screen accessibility tree', 'shot': 'screenshot with clicks on coordinates', 'routed': 'tree first, screenshot when triggered'}[r['view']] }); screen: {r['size']}",
             f"Outcome recorded by the harness: {r.get('outcome')}; model requests: {r.get('n_requests')}; seconds: {round(r.get('seconds') or 0)}",
             "Steps:"]
    for i, s in enumerate((r.get("steps") or [])[:limit], 1):
        lines.append(f"  {i}. {s.get('action')} {json.dumps(s.get('args'))[:160]} -> {str(s.get('result'))[:160]} [{str(s.get('url'))[:90]}]")
    if len(r.get("steps") or []) > limit:
        lines.append(f"  ... {len(r['steps']) - limit} more steps")
    if r.get("triggers"):
        lines.append(f"Screenshot triggers: {json.dumps(r['triggers'])[:200]}")
    lines.append(f"Final answer: {str(r.get('answer'))[:300]}")
    return "\n".join(lines)


SYSTEM = ("You label why a web agent failed a task. Choose exactly one label from this list, using these definitions:\n"
          + "\n".join(f"- {k}: {v}" for k, v in DEFS.items())
          + '\nReply with JSON only: {"label": "<one label>", "reason": "<at most 15 words>"}')


def label(r):
    body = {"model": "claude-sonnet-5-5", "max_tokens": 200, "system": SYSTEM,
            "messages": [{"role": "user", "content": trajectory(r)}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json",
                                          "anthropic-workspace-id": "YOUR_ANTHROPIC_WORKSPACE_ID"})
    for attempt in range(3):
        try:
            out = json.loads(urllib.request.urlopen(req, timeout=120).read())
            txt = "".join(b.get("text", "") for b in out["content"])
            m = re.search(r"\{.*\}", txt, re.S)
            j = json.loads(m.group(0)) if m else {}
            lab = j.get("label", "").strip().lower()
            return {"run": r["run_name"], "label": lab if lab in LABELS else "other", "reason": j.get("reason", ""),
                    "usage": out.get("usage", {})}
        except urllib.error.HTTPError as e:
            err = f"{e} {e.read()[:300]!r}"
        except Exception as e:
            err = str(e)
    return {"run": r["run_name"], "label": None, "error": err}


with ThreadPoolExecutor(8) as ex:
    labs = list(ex.map(label, fails))
with open(f"{HOME}/labels_model.jsonl", "w") as f:
    for x in labs:
        f.write(json.dumps(x) + "\n")
inp = sum((x.get("usage") or {}).get("input_tokens", 0) for x in labs); outp = sum((x.get("usage") or {}).get("output_tokens", 0) for x in labs)
print("labelled", sum(x["label"] is not None for x in labs), "of", len(labs), "| tokens in/out", inp, outp, "| about $", round(inp * 2e-6 + outp * 10e-6, 2))
# Corrected after the run to the pinned list price of claude-sonnet-5-5 ($2 and $10 per million tokens). The run printed
# about $4.18 at $3 and $15; the tokens (871,772 in, 104,173 out) are unchanged, so the cost is about $2.79.

sample = random.Random("s4-labels-20261207").sample(fails, 100)
import os
os.makedirs(f"{HOME}/muse", exist_ok=True)
json.dump([{"n": i + 1, "run": r["run_name"]} for i, r in enumerate(sample)], open(f"{HOME}/muse_sample.json", "w"), indent=1)
head = ("Label why a web agent failed each task below. For each trajectory choose exactly one label from this list:\n"
        + "\n".join(f"- {k}: {v}" for k, v in DEFS.items())
        + "\nAnswer with one line per trajectory, in the form: <number>: <label>. No other text.\n\n")
for b in range(10):
    with open(f"{HOME}/muse/batch_{b + 1:02d}.txt", "w") as f:
        f.write(head)
        for i, r in enumerate(sample[b * 10:(b + 1) * 10], b * 10 + 1):
            f.write(f"=== Trajectory {i} ===\n{trajectory(r, limit=25)}\n\n")
print("LABELS_DONE")
