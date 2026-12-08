"""Diagnostic: reset each sandbox, show the start of its tree and a database check, and confirm Kanboard forms
opened by address now carry a Save button."""
from playwright.sync_api import sync_playwright
import sandboxes
from treefmt import harness_text

PAGES = {"kanboard": ["/?controller=TaskCreationController&action=show&project_id=1&column_id=2&swimlane_id=1", "/"],
         "grocy": ["/stockoverview", "/purchase", "/shoppinglist"],
         "ea": ["/", "/index.php/calendar"]}
SQL = {"kanboard": "SELECT COUNT(*) FROM tasks", "grocy": "SELECT COUNT(*) FROM stock",
       "ea": "SELECT COUNT(*) FROM ea_appointments"}
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--disable-dev-shm-usage"])
    for app, paths in PAGES.items():
        try:
            ctx = b.new_context(viewport={"width": 1280, "height": 800}); p = ctx.new_page()
            sandboxes.reset(app)
            sandboxes.login(p, app, app != "grocy")
            print(f"##### {app}: db check {SQL[app]} -> {sandboxes.query(app, SQL[app])}", flush=True)
            port = sandboxes.APPS[app]["port"]
            for path in paths:
                p.goto(f"http://127.0.0.1:{port}{path}", wait_until="load"); p.wait_for_timeout(2000)
                t = harness_text(p.locator("body").aria_snapshot(mode="ai", boxes=True))
                print(f"=== {app} {path} url={p.url} lines={len(t.splitlines())} title={p.title()}", flush=True)
                print("\n".join(t.splitlines()[:25]), flush=True)
                print("buttons:", p.evaluate("[...document.querySelectorAll('button,input[type=submit]')].slice(0,12).map(b=>(b.textContent||b.value).trim()).join(' | ')"), flush=True)
            ctx.close()
        except Exception as e:
            print(f"##### {app} FAILED: {e}", flush=True)
    b.close()
