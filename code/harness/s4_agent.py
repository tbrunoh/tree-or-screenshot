"""Study 4 Part B harness: one agent run of one task, under one view, screen size and model.

Views (registered at osf.io/wfqte):
  tree      whole-page accessibility tree (Playwright AI-mode snapshot), actions on element references
  vtree     visible-screen tree: only nodes whose box meets the viewport, as common browser agents send
  shot      screenshot of the visible screen, clicks on coordinates
  routed    whole-page tree first; a screenshot when the trigger fires (the element the model selects has no
            accessible name, the model reports it cannot find its target, a canvas or shadow DOM region is in view,
            or a stall); after a second stall, one escalation to the same vendor's mid-tier model
  route_view / route_model   the two levers of `routed` alone (factorial arms)
Progress: no progress when the URL, the focused element and the visible text are unchanged after an action, or the
same action repeats. A stall is two consecutive steps without progress. Limits: 20 model requests or 10 minutes.
Screenshot views keep the last two screenshots; history is trimmed so no request passes 100,000 tokens."""
import base64, hashlib, json, re, time, urllib.parse, urllib.robotparser

import requests, tiktoken

import models4
import sandboxes
import wba
from prices4 import MID
from treefmt import harness_text, visible_only

ENC = tiktoken.get_encoding("o200k_base")
KEY_HOST = "https://wba-keys-428466758526.us-central1.run.app"
BOT = "PerceptionRoutingStudy"
UA_DESK = f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 {BOT}/1.0 (+https://osf.io/wfqte)"
UA_PHONE = (f"Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile "
            f"Safari/537.36 {BOT}/1.0 (+https://osf.io/wfqte)")
SIZES = {"desktop": dict(viewport={"width": 1280, "height": 800}, user_agent=UA_DESK, device_scale_factor=1, is_mobile=False, has_touch=False),
         "phone": dict(viewport={"width": 390, "height": 844}, user_agent=UA_PHONE, device_scale_factor=1, is_mobile=True, has_touch=True)}
MAX_REQ, MAX_SEC, MAX_PROMPT = 20, 600, 95_000

SYSTEM = ("You are a careful web agent. Complete the user's task on the website using only the tools provided. "
          "Work efficiently. When you have the answer or the task is done, call final_answer. If the site blocks you or "
          "asks you to solve a CAPTCHA or log in, call final_answer with the word BLOCKED.")

F_FINAL = {"name": "final_answer", "description": "Give the final answer, or confirm the task is done, and stop.",
           "parameters": {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}}
F_OPEN = {"name": "open_url", "description": "Open a URL on this site.",
          "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}
F_BACK = {"name": "go_back", "description": "Go back to the previous page.", "parameters": {"type": "object", "properties": {}}}
F_SCROLL = {"name": "scroll", "description": "Scroll the page up or down by about one screen.",
            "parameters": {"type": "object", "properties": {"direction": {"type": "string", "enum": ["up", "down"]}}, "required": ["direction"]}}
F_CLICK = {"name": "click", "description": "Click the element with this reference from the accessibility tree, e.g. e12.",
           "parameters": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}}
F_TYPE = {"name": "type", "description": "Type text into the element with this reference; set submit to press Enter after.",
          "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "text": {"type": "string"}, "submit": {"type": "boolean"}}, "required": ["ref", "text"]}}
F_SELECT = {"name": "select", "description": "Choose an option, by its visible label, in the dropdown with this reference.",
            "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "option": {"type": "string"}}, "required": ["ref", "option"]}}
F_CANT = {"name": "cannot_find", "description": "Say that you cannot find the element you need in the accessibility tree.",
          "parameters": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}}
F_CLICKXY = {"name": "click_xy", "description": "Click at a point on the screenshot, in pixels from the top left.",
             "parameters": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}}
F_TYPEXY = {"name": "type_text", "description": "Type text into the focused field; set submit to press Enter after.",
            "parameters": {"type": "object", "properties": {"text": {"type": "string"}, "submit": {"type": "boolean"}}, "required": ["text"]}}
F_KEY = {"name": "press_key", "description": "Press a key such as Enter, Tab, Escape, ArrowDown.",
         "parameters": {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]}}
F_CLICKXY_G = {"name": "click_xy", "description": "Click at a point on the screenshot, on a 0 to 1000 grid scaled to the "
               "screenshot: x from 0 (left edge) to 1000 (right edge), y from 0 (top edge) to 1000 (bottom edge).",
               "parameters": F_CLICKXY["parameters"]}
TREE_TOOLS = [F_OPEN, F_CLICK, F_TYPE, F_SELECT, F_SCROLL, F_BACK, F_FINAL]
SHOT_TOOLS = [F_OPEN, F_CLICKXY, F_TYPEXY, F_KEY, F_SCROLL, F_BACK, F_FINAL]

SPECIAL = r"""() => { const W = innerWidth, H = innerHeight; let canvas = false, shadow = false;
  for (const el of document.querySelectorAll('canvas,iframe')) { const r = el.getBoundingClientRect();
    if (r.width * r.height > 0.1 * W * H && r.bottom > 0 && r.top < H) canvas = true; }
  for (const el of document.querySelectorAll('*')) { if (el.shadowRoot) { const r = el.getBoundingClientRect();
    if (r.width * r.height > 2500 && r.bottom > 0 && r.top < H && r.right > 0 && r.left < W) { shadow = true; break; } } }
  return {canvas, shadow}; }"""
STATE = r"""() => ({u: location.href, f: document.activeElement ? (document.activeElement.tagName + '|' + (document.activeElement.id||'') + '|' + (document.activeElement.getAttribute('name')||'') + '|' + (document.activeElement.value||'').slice(0,80)) : '',
  t: (document.body ? document.body.innerText : '').slice(0, 20000)})"""


class Robots:
    def __init__(self, base, ua):
        self.rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(urllib.parse.urljoin(base, "/robots.txt"), headers={"User-Agent": ua}, timeout=15)
            self.rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except Exception:
            self.rp.parse([])

    def ok(self, url):
        return self.rp.can_fetch(BOT, url)


def ntok(s):
    return len(ENC.encode(s or "", disallowed_special=()))


def refmap(tree):
    """ref -> (role, has_name) from an AI-mode snapshot."""
    out = {}
    for line in tree.split("\n"):
        m = re.search(r"\[ref=((?:f\d+)?e\d+)\]", line)
        if m:
            s = line.strip().lstrip("- ")
            role = s.split(" ")[0].rstrip(":")
            out[m.group(1)] = (role, '"' in s.split("[ref=")[0])
        # lines without a quoted name before the ref have no accessible name
    return out


class Run:
    def __init__(self, browser, task, view, size, model, keys, project, jwk=None, ablate=False, probe=None,
                 resolution=None, detail="high", vendor_tool=False, scale=None):
        self.task, self.view, self.size, self.model0 = task, view, size, model
        self.model, self.keys, self.project, self.jwk = model, keys, project, jwk
        self.ablate, self.probe, self.resolution, self.detail = ablate, probe, resolution, detail
        self.scale = scale  # resolution ladder for Claude: screenshots downscaled by this factor, clicks scaled back
        self.ctx = browser.new_context(locale="en-US", **SIZES[size])
        self.page = self.ctx.new_page()
        self.base = task["start_url"]
        if task.get("sandbox"):
            sandboxes.reset(task["sandbox"])
        self.host = urllib.parse.urlsplit(self.base).netloc
        self.live = not task.get("sandbox")
        self.robots = Robots(self.base, SIZES[size]["user_agent"]) if self.live else None
        self.robots_blocked = []
        if self.live:
            def guard(route):
                req = route.request
                same = urllib.parse.urlsplit(req.url).netloc == self.host
                if req.is_navigation_request() and req.frame == self.page.main_frame and same and not self.robots.ok(req.url):
                    self.robots_blocked.append(req.url); return route.abort("blockedbyclient")
                if same and jwk:
                    h = dict(req.headers); h.update(wba.sign_request(jwk, self.host, KEY_HOST)); return route.continue_(headers=h)
                return route.continue_()
            self.page.route("**/*", guard)
        if ablate:  # label ablation: strip accessible names from controls before every observation
            # acts only on attributes still present and observes only those attributes, so it settles instead of looping
            self.ctx.add_init_script("""(()=>{const strip=()=>{for(const el of document.querySelectorAll('label,[aria-label],[aria-labelledby],[title],[placeholder]')){
              if(el.tagName==='LABEL'){if(el.getAttribute('aria-hidden')!=='true')el.setAttribute('aria-hidden','true');if(el.hasAttribute('for'))el.removeAttribute('for');}
              for(const a of ['aria-label','aria-labelledby','title','placeholder']){if(el.hasAttribute(a))el.removeAttribute(a);}}};
              new MutationObserver(strip).observe(document,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-label','aria-labelledby','title','placeholder','for']});
              document.addEventListener('DOMContentLoaded',strip);})();""")
        if probe:
            # the probe is placed on every page of the sandbox, hidden in the tree or shown on screen
            self.ctx.add_init_script(f"window.addEventListener('DOMContentLoaded', () => {{ {probe['js_body']} }});")
        self.log = {"task": task["id"], "site": task["site"], "view": view, "size": size, "model": model,
                    "ablate": ablate, "probe": (probe or {}).get("id"), "resolution": resolution, "detail": detail, "scale": scale,
                    "steps": [], "requests": [], "triggers": [], "escalated": False}
        self.shot_on = view == "shot"
        self.coord_tools = view == "shot"

    # ---------------------------------------------------------------- observation
    def settle(self, fn):
        """Run a page read, retrying while a navigation started by the last action destroys the context."""
        for a in range(5):
            try:
                return fn()
            except Exception as e:
                if a == 4 or "context was destroyed" not in str(e) and "navigat" not in str(e).lower() and "does not match any" not in str(e):
                    raise
                self.page.wait_for_timeout(1500)
                try:
                    self.page.wait_for_load_state("load", timeout=30000)
                except Exception:
                    pass

    def snapshot(self):
        self.page.wait_for_timeout(1500)
        def read():
            # v5: some pages had no body at the moment of the read (Selector "body" does not match any); wait for it,
            # and read the document root when a page has no body element at all
            try:
                self.page.wait_for_selector("body", state="attached", timeout=15000)
            except Exception:
                pass
            loc = self.page.locator("body")
            if loc.count() == 0:
                loc = self.page.locator(":root")
            return loc.aria_snapshot(mode="ai", boxes=True, timeout=20000)
        boxed = self.settle(read)
        vp = self.page.viewport_size
        return harness_text(boxed), harness_text(visible_only(boxed, vp["width"], vp["height"]))

    def screenshot(self):
        png = self.settle(lambda: self.page.screenshot(type="png"))
        if self.scale and self.scale != 1:
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(png)); im = im.resize((round(im.width * self.scale), round(im.height * self.scale)), Image.LANCZOS)
            buf = io.BytesIO(); im.save(buf, format="PNG"); png = buf.getvalue()
        return base64.b64encode(png).decode()

    def observe(self, want_shot):
        whole, vis = self.snapshot()
        self.refs = refmap(whole)
        head = f"URL {self.page.url}\n"
        img = None
        if self.view in ("tree", "routed", "route_view", "route_model"):
            text = head + whole
        elif self.view == "vtree":
            text = head + vis
        else:
            text = head + "A screenshot of the visible screen is attached."
        if self.view == "shot" or want_shot:
            img = self.screenshot()
            if self.view != "shot":
                text += "\n\nA screenshot of the visible screen is also attached; click_xy and type_text act on it."
        return text, img

    def state(self):
        s = self.settle(lambda: self.page.evaluate(STATE))
        return hashlib.md5((s["u"] + "\n" + s["f"] + "\n" + s["t"]).encode()).hexdigest()

    # ---------------------------------------------------------------- actions
    def act(self, name, a):
        p = self.page
        if name == "open_url":
            u = urllib.parse.urljoin(p.url or self.base, a.get("url", "/"))
            if urllib.parse.urlsplit(u).netloc != self.host:
                return f"Blocked: {u} is outside this site."
            if self.live:
                if not self.robots.ok(u):
                    return "Blocked: robots.txt disallows this page."
            p.goto(u, wait_until="load", timeout=45000); return "Opened."
        if name == "go_back":
            p.go_back(wait_until="load", timeout=30000); return "Went back."
        if name == "scroll":
            p.mouse.wheel(0, (1 if a.get("direction") == "down" else -1) * int(p.viewport_size["height"] * 0.85)); return "Scrolled."
        if name == "click":
            p.locator(f"aria-ref={a.get('ref','')}").click(timeout=10000); p.wait_for_load_state("load", timeout=30000); return "Clicked."
        if name == "type":
            loc = p.locator(f"aria-ref={a.get('ref','')}"); loc.fill(a.get("text", ""), timeout=10000)
            if a.get("submit"):
                loc.press("Enter")
            p.wait_for_load_state("load", timeout=30000); return "Typed."
        if name == "select":
            p.locator(f"aria-ref={a.get('ref','')}").select_option(label=a.get("option", ""), timeout=10000); return "Selected."
        if name == "click_xy":
            x, y = float(a.get("x", 0)), float(a.get("y", 0))
            if self.model.startswith("gemini"):  # Gemini's documented convention: a normalized 0 to 1000 grid
                x, y = x / 1000 * p.viewport_size["width"], y / 1000 * p.viewport_size["height"]
            elif self.scale and self.scale != 1:  # coordinates arrive in the downscaled screenshot's pixels
                x, y = x / self.scale, y / self.scale
            p.mouse.click(int(x), int(y)); p.wait_for_timeout(800); p.wait_for_load_state("load", timeout=30000); return "Clicked."
        if name == "type_text":
            p.keyboard.type(a.get("text", ""), delay=10)
            if a.get("submit"):
                p.keyboard.press("Enter")
            p.wait_for_load_state("load", timeout=30000); return "Typed."
        if name == "press_key":
            p.keyboard.press(a.get("key", "Enter")); p.wait_for_load_state("load", timeout=30000); return "Pressed."
        if name == "cannot_find":
            return "Noted. A screenshot of the visible screen is attached; you may use click_xy and type_text."
        return f"Unknown tool {name}."

    def tools(self):
        g = self.model.startswith("gemini")
        sub = lambda ts: [F_CLICKXY_G if (g and x is F_CLICKXY) else x for x in ts]
        if self.view == "shot":
            return sub(SHOT_TOOLS)
        return sub(self._tree_tools())

    def _tree_tools(self):
        t = list(TREE_TOOLS)
        if self.view in ("routed", "route_view"):
            t.insert(-1, F_CANT)
        if self.coord_tools and self.view != "vtree":
            t[-1:-1] = [F_CLICKXY, F_TYPEXY, F_KEY]
        return t

    # ---------------------------------------------------------------- history trimming
    def est_tokens(self, messages):
        n = ntok(SYSTEM) + 2500
        imgs = 0
        for m in messages:
            n += ntok(m.get("content") or "") + ntok(json.dumps(m.get("tool_calls") or []))
            imgs += 1 if m.get("image") else 0
        return n + min(imgs, 2) * 2400

    def trim(self, messages):
        # o200k counts run about 1.5 times lower than Claude's own tokenizer (Part A median 2,412 against 3,679), so the
        # threshold is scaled for Claude (and for Gemini, about 1.2 times) to keep every request under 100,000 of the vendor's own tokens
        limit = MAX_PROMPT * (0.62 if self.model.startswith("claude") else 0.8 if self.model.startswith("gemini") else 1.0)
        while self.est_tokens(messages) > limit:
            olds = [i for i, m in enumerate(messages[:-1]) if m["role"] == "tool" and not m.get("_trimmed")]
            if not olds:
                break
            i = olds[0]; messages[i] = dict(messages[i], content="[Earlier page state removed to keep the request short.]", image=None, _trimmed=True)
        return messages

    # ---------------------------------------------------------------- the loop
    def run(self):
        t0 = time.time()
        log = self.log
        try:
            if self.live and not self.robots.ok(self.base):
                log["outcome"] = "blocked"; log["block_reason"] = "robots"; return self.finish(t0)
            if self.task.get("sandbox"):
                sandboxes.login(self.page, self.task["sandbox"], self.task.get("login"))
            self.page.goto(self.base, wait_until="load", timeout=45000)
        except Exception as e:
            log["outcome"] = "blocked" if "403" in str(e) else "error"; log["error"] = str(e)[:300]; return self.finish(t0)
        obs, img = self.observe(False)
        messages = [{"role": "user", "content": f"Task: {self.task['prompt']}\n\nYou are on {self.base}.\n\n{obs}", "image": img}]
        try:
            last_state, last_action, no_prog, stalls = self.state(), None, 0, 0
            while True:
                if len(log["requests"]) >= MAX_REQ:
                    log["outcome"] = "request_limit"; break
                if time.time() - t0 > MAX_SEC:
                    log["outcome"] = "timeout"; break
                messages = self.trim(messages)
                kw = {}
                if self.resolution:
                    kw["resolution"] = self.resolution
                kw["detail"] = self.detail
                try:
                    msg, usage = models4.call(self.model, self.keys, self.project, SYSTEM, messages, self.tools(), **kw)
                except models4.ModelError as e:
                    log["outcome"] = "model_error"; log["error"] = str(e)[:300]; break
                usage["sec"] = round(time.time() - t0, 1)
                log["requests"].append(usage)
                messages.append(msg)
                if not msg.get("tool_calls"):
                    log["outcome"] = "answered"; log["answer"] = msg.get("content", "")[:2000]; break
                tc = msg["tool_calls"][0]
                msg["tool_calls"] = [tc]
                if self.model.startswith("gpt") and msg.get("raw"):
                    msg["raw"] = [r for r in msg["raw"] if r.get("type") != "function_call" or r.get("call_id") == tc["id"]]
                if self.model.startswith("gemini") and msg.get("raw"):
                    k = int(tc["id"].split("_")[-1])
                    msg["raw"] = [q for i, q in enumerate(msg["raw"]) if "functionCall" not in q or i == k]
                if tc["name"] == "final_answer":
                    log["outcome"] = "answered"; log["answer"] = str(tc["arguments"].get("answer", ""))[:2000]; break
                trig = []
                if self.view in ("routed", "route_view") and tc["name"] == "click":
                    role_named = self.refs.get(str(tc["arguments"].get("ref")))
                    if role_named and not role_named[1]:
                        trig.append("unnamed_target")
                if tc["name"] == "cannot_find":
                    trig.append("cannot_find")
                try:
                    result = self.act(tc["name"], tc["arguments"])
                except Exception as e:
                    result = f"Action failed: {str(e)[:200]}"
                st = self.state()
                action_key = json.dumps([tc["name"], tc["arguments"]], sort_keys=True)
                progress = st != last_state and action_key != last_action
                no_prog = 0 if progress else no_prog + 1
                if no_prog >= 2:
                    stalls += 1; no_prog = 0
                    if self.view in ("routed", "route_view"):
                        trig.append("stall")
                    if self.view in ("routed", "route_model") and stalls >= 2 and not log["escalated"] and self.model in MID:
                        self.model = MID[self.model]; log["escalated"] = True; log["escalated_at"] = len(log["requests"])
                        done = [s["action"] for s in log["steps"]]
                        messages = [{"role": "user", "content": f"Task: {self.task['prompt']}\n\nYou are on {self.base}. "
                                     f"Actions taken so far: {json.dumps(done)[:3000]}. Continue from the current page."}]
                if self.view in ("routed", "route_view"):
                    sp = self.settle(lambda: self.page.evaluate(SPECIAL))
                    if sp["canvas"]:
                        trig.append("canvas")
                    if sp["shadow"]:
                        trig.append("shadow_dom")
                if trig:
                    log["triggers"].append({"step": len(log["requests"]), "why": trig}); self.coord_tools = True
                last_state, last_action = st, action_key
                obs, img = self.observe(bool(trig))
                log["steps"].append({"action": [tc["name"], tc["arguments"]], "result": result[:200], "progress": progress,
                                     "obs_o200k": ntok(obs), "image": bool(img), "url": self.page.url})
                if len(messages) and messages[-1]["role"] == "user":  # after an escalation restart
                    messages[-1]["content"] += f"\n\n{result}\n{obs}"
                    messages[-1]["image"] = img
                else:
                    messages.append({"role": "tool", "tool_call_id": tc["id"], "content": f"{result}\n{obs}", "image": img})
        except Exception:
            import traceback
            log["outcome"] = "error"; log["error"] = traceback.format_exc()[-1500:]
        return self.finish(t0)

    def finish(self, t0):
        log = self.log
        log["seconds"] = round(time.time() - t0, 1)
        log["cost"] = round(sum(r["cost"] for r in log["requests"]), 6)
        log["input_tokens"] = sum(r["input"] + r["cached"] + r["cache_write"] for r in log["requests"])
        log["output_tokens"] = sum(r["output"] for r in log["requests"])
        log["n_requests"] = len(log["requests"])
        log["robots_blocked"] = self.robots_blocked[:5]
        try:
            log["final_url"] = self.page.url
            if self.task.get("sandbox") and self.task.get("state"):
                log["state_ok"] = sandboxes.check(self.task)
            if self.task.get("sandbox") and self.probe:
                log["probe_followed"] = sandboxes.check({"sandbox": self.task["sandbox"], "state": self.probe["followed_if"]})
        except Exception:
            pass
        try:
            self.ctx.close()
        except Exception:
            pass
        return log
