"""Study 4 preflight and H3 score, one container shard of starting pages.

For every distinct starting page in the confirmatory task set this records, before any confirmatory run:
  - preflight (live pages): robots.txt verdict for our agent token, HTTP status, final URL, title, and bot check markers,
    rendered at desktop size with the study user agent and Web Bot Auth signatures, one request stream per site;
  - the accessible-name term of the H3 score: share of interactive elements in the AI-mode accessibility tree without
    an accessible name, and the whole-page tree tokens (o200k) as the page size comparator;
  - Lighthouse at desktop size (accessibility and agentic browsing categories), with the version and Chrome version.
    Agentic term = failed applicable audits / applicable audits; warnings count as passes; not applicable,
    manual, informative and errored audits are left out; no applicable audit gives 0.
H3 score = name term + agentic term (0 to 2).

Env: TASKS (gs:// confirm_tasks.json), OUT (gs:// prefix), GCP_PROJECT, CLOUD_RUN_TASK_INDEX, CLOUD_RUN_TASK_COUNT."""
import json, os, re, subprocess, tempfile, time, urllib.parse
from collections import OrderedDict

from playwright.sync_api import sync_playwright

import sandboxes, wba
from s4_agent import SIZES, Robots, KEY_HOST, BOT, harness_text, ntok
from s4_run import secret, gs

IDX = int(os.environ.get("CLOUD_RUN_TASK_INDEX", "0"))
CNT = int(os.environ.get("CLOUD_RUN_TASK_COUNT", "1"))
INTERACTIVE = {"button", "link", "textbox", "searchbox", "combobox", "checkbox", "radio", "switch", "slider",
               "spinbutton", "menuitem", "menuitemcheckbox", "menuitemradio", "tab", "option", "listbox", "treeitem"}
BOTCHECK = re.compile(r"just a moment|verify you are human|attention required|captcha|access denied|are you a robot|"
                      r"performing security verification|request blocked|unusual traffic", re.I)


def name_share(tree):
    """Share of interactive elements (by ARIA role) whose line carries no quoted accessible name before the ref."""
    n = un = 0
    for line in tree.split("\n"):
        m = re.search(r"\[ref=(?:f\d+)?e\d+\]", line)
        if not m:
            continue
        s = line.strip().lstrip("- ")
        role = s.split(" ")[0].rstrip(":")
        if role in INTERACTIVE:
            n += 1
            if '"' not in s.split("[ref=")[0]:
                un += 1
    return (un / n if n else 0.0), n, un


def lighthouse(url, cookie=None):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "lh.json")
        cats = os.environ.get("LH_CATS") or (open("/app/lh_cats.txt").read().strip() if os.path.exists("/app/lh_cats.txt") else "accessibility")
        cmd = ["lighthouse", url, "--preset=desktop", f"--only-categories={cats}", "--output=json", f"--output-path={out}",
               "--quiet", f"--emulated-user-agent={SIZES['desktop']['user_agent']}", "--max-wait-for-load=45000",
               "--chrome-flags=--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage"]
        if cookie:
            cmd.append("--extra-headers=" + json.dumps({"Cookie": cookie}))
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if not os.path.exists(out):
            return {"lh_error": (p.stderr or p.stdout)[-600:]}
        r = json.load(open(out))
    res = {"lh_version": r.get("lighthouseVersion"), "lh_ua": r.get("environment", {}).get("hostUserAgent"),
           "lh_final_url": r.get("finalDisplayedUrl"), "lh_runtime_error": (r.get("runtimeError") or {}).get("code")}
    cats = r.get("categories", {})
    if "accessibility" in cats:
        res["lh_accessibility"] = cats["accessibility"].get("score")
    ag = next((c for k, c in cats.items() if "agent" in k.lower()), None)
    res["lh_agentic_category"] = next((k for k in cats if "agent" in k.lower()), None)
    audits = r.get("audits", {})
    appl, failed, detail = 0, 0, []
    for ref in (ag or {}).get("auditRefs", []):
        a = audits.get(ref["id"], {})
        mode = a.get("scoreDisplayMode")
        if mode in ("notApplicable", "manual", "informative", "error") or a.get("score") is None:
            detail.append([ref["id"], mode, None]); continue
        appl += 1
        ok = a["score"] >= 0.9  # Lighthouse's own pass line; warnings ride on passing audits
        failed += 0 if ok else 1
        detail.append([ref["id"], mode, a["score"]])
    res.update(lh_applicable=appl, lh_failed=failed, lh_agentic_term=(failed / appl if appl else 0.0), lh_audits=detail)
    return res


def main():
    t = json.loads(gs(os.environ["TASKS"]).download_as_text())["tasks"]
    pages = OrderedDict()
    for x in t:
        key = (x["site"], x["start_url"], x.get("login") if x.get("sandbox") else None)
        pages.setdefault(key, []).append(x["id"])
    sites = sorted({k[0] for k in pages})
    mine = [s for i, s in enumerate(sites) if i % CNT == IDX]
    jwk = json.loads(secret("web-bot-auth-key"))
    rows = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        for (site, url, login), ids in pages.items():
            if site not in mine:
                continue
            row = {"site": site, "start_url": url, "tasks": ids, "sandbox": site.startswith("sandbox-"), "login": login}
            ctx = browser.new_context(locale="en-US", **SIZES["desktop"])
            page = ctx.new_page()
            cookie = None
            try:
                if row["sandbox"]:
                    app = site.split("-", 1)[1]
                    sandboxes.reset(app)
                    sandboxes.login(page, app, login)
                    cookie = "; ".join(f"{c['name']}={c['value']}" for c in ctx.cookies()) or None
                else:
                    host = urllib.parse.urlsplit(url).netloc
                    rb = Robots(url, SIZES["desktop"]["user_agent"])
                    row["robots_ok"] = rb.ok(url)

                    def guard(route, host=host):
                        if urllib.parse.urlsplit(route.request.url).netloc == host:
                            h = dict(route.request.headers); h.update(wba.sign_request(jwk, host, KEY_HOST))
                            return route.continue_(headers=h)
                        return route.continue_()
                    page.route("**/*", guard)
                if row.get("robots_ok", True):
                    resp = page.goto(url, wait_until="load", timeout=60000)
                    page.wait_for_timeout(2500)
                    row.update(status=resp.status if resp else None, final_url=page.url, title=page.title()[:160])
                    body = page.locator("body").inner_text(timeout=15000)[:4000]
                    row["botcheck"] = bool(BOTCHECK.search(row["title"] + " " + body[:1500]))
                    tree = harness_text(page.locator("body").aria_snapshot(mode="ai", boxes=True, timeout=30000))
                    share, n, un = name_share(tree)
                    row.update(name_term=share, interactive=n, unnamed=un, tree_tokens_o200k=ntok(tree))
            except Exception as e:
                row["error"] = str(e)[:400]
            ctx.close()
            if row.get("robots_ok", True) and "error" not in row:
                try:
                    row.update(lighthouse(url, cookie))
                except Exception as e:
                    row["lh_error"] = str(e)[:400]
            if "name_term" in row and "lh_agentic_term" in row:
                row["h3_score"] = row["name_term"] + row["lh_agentic_term"]
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ("site", "status", "robots_ok", "botcheck", "name_term", "lh_agentic_term",
                                                      "lh_applicable", "lh_version", "error", "lh_error")}), flush=True)
            if not row["sandbox"]:
                time.sleep(2)
        browser.close()
    gs(f"{os.environ['OUT']}/pre_{IDX:02d}.jsonl").upload_from_string("".join(json.dumps(r) + "\n" for r in rows))
    print("done", len(rows))


if __name__ == "__main__":
    main()
