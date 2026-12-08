"""Build-time seed for the Kanboard sandbox: start PHP's built-in server, create users, projects and tasks through
Kanboard's JSON-RPC API with the default local admin account, then stop and keep the database as the pristine copy
every run starts from. Dates are fixed so ground truth never moves."""
import base64, json, os, shutil, subprocess, sys, time, urllib.request

ROOT = "/opt/sandbox/kanboard"
URL = "http://127.0.0.1:8081/jsonrpc.php"
AUTH = "Basic " + base64.b64encode(b"admin:admin").decode()
rid = 0


def rpc(method, **params):
    global rid
    rid += 1
    req = urllib.request.Request(URL, data=json.dumps({"jsonrpc": "2.0", "method": method, "id": rid, "params": params}).encode(),
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read())
    if "error" in d:
        raise RuntimeError(f"{method}: {d['error']}")
    return d["result"]


srv = subprocess.Popen(["php", "-S", "127.0.0.1:8081", "-t", ROOT], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try:
        urllib.request.urlopen("http://127.0.0.1:8081/", timeout=2); break
    except Exception:
        time.sleep(1)
users = {}
for u, n in [("maria", "Maria Okafor"), ("tomas", "Tomas Lindqvist"), ("aisha", "Aisha Rahman"), ("kenji", "Kenji Sato")]:
    users[u] = rpc("createUser", username=u, password="sandbox-" + u, name=n, email=f"{u}@example.test")
P = {}
for name in ["Website Redesign", "Mobile App", "Finance Close"]:
    P[name] = rpc("createProject", name=name)
    for uid in users.values():
        rpc("addProjectUser", project_id=P[name], user_id=uid, role="project-member")
cols = {name: {c["title"]: int(c["id"]) for c in rpc("getColumns", project_id=pid)} for name, pid in P.items()}
print("columns", cols, flush=True)
T = [
    ("Website Redesign", "Backlog", "Audit image alt text", "maria", "2027-01-20", "Check every product image for a text alternative."),
    ("Website Redesign", "Backlog", "Update privacy policy", None, None, "Legal sent the new wording on 2 December."),
    ("Website Redesign", "Ready", "Write release notes", "tomas", "2027-01-08", "Release 4.2 notes for the blog."),
    ("Website Redesign", "Work in progress", "Rebuild navigation menu", "aisha", "2026-12-18", "Mega menu replaced with a simpler list."),
    ("Website Redesign", "Work in progress", "Compress hero videos", "kenji", None, "Target under 2 MB each."),
    ("Website Redesign", "Done", "Choose new typeface", "maria", "2026-11-30", ""),
    ("Mobile App", "Backlog", "Dark mode for settings", "kenji", None, ""),
    ("Mobile App", "Ready", "Crash on login with VPN", "aisha", "2026-12-15", "Seen on Android 14 only."),
    ("Mobile App", "Work in progress", "Offline cache for maps", "tomas", "2027-02-01", ""),
    ("Mobile App", "Work in progress", "Push notification opt in", "maria", None, ""),
    ("Mobile App", "Work in progress", "Upgrade payment SDK", "kenji", "2026-12-22", ""),
    ("Mobile App", "Done", "App store screenshots", "aisha", "2026-11-25", ""),
    ("Finance Close", "Backlog", "Prepare Q1 budget", None, None, "Draft by department."),
    ("Finance Close", "Ready", "Reconcile November card spend", "tomas", "2026-12-10", ""),
    ("Finance Close", "Work in progress", "Vendor invoice review", "maria", "2026-12-12", ""),
    ("Finance Close", "Done", "Close October books", "kenji", "2026-11-15", ""),
]
for proj, col, title, owner, due, desc in T:
    kw = dict(title=title, project_id=P[proj], column_id=cols[proj][col], description=desc)
    if owner:
        kw["owner_id"] = users[owner]
    if due:
        kw["date_due"] = due + " 17:00"
    rpc("createTask", **kw)
srv.terminate(); srv.wait()
shutil.copy(os.path.join(ROOT, "data", "db.sqlite"), "/opt/sandbox/kanboard.pristine.sqlite")
print("seeded", len(T), "tasks", flush=True)
