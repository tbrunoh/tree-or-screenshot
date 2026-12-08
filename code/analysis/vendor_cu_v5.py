"""Study 4 block 4 arm: each vendor's own computer use tool, on a 30-task desktop subset (registered at osf.io/wfqte).

The same Run setup as the common harness (robots.txt guard, Web Bot Auth signatures, sandbox reset and sign-in, limits of
20 model requests or 10 minutes) drives the page, but the model sees only screenshots and acts through its vendor's
documented computer use interface:
  Anthropic  computer_toolset_20260801 (Messages API, no beta header), screenshots at 1280 by 800
  OpenAI     the Responses API computer tool, Flex tier for GPT-6 Luna
  Google     the Gemini computer use tool (ENVIRONMENT_BROWSER), normalized 0 to 999 grid, screenshots returned the
             documented way, inside the function response
A final_answer function ends the run with the answer. A vendor safety confirmation ends the run as blocked."""
import base64, json, time, urllib.parse

import models4
from prices4 import cost
from s4_agent import Run, MAX_REQ, MAX_SEC

SYS = ("You are completing a task on a website in a web browser whose screen is 1280 by 800 pixels. Act like a normal "
       "user. When you have the answer, or the change is done, call final_answer with the answer (or Done).")
FINAL = {"name": "final_answer", "description": "Finish the task and give the answer, or Done for a task that changes data.",
         "parameters": {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}}
KEYS = {"return": "Enter", "enter": "Enter", "esc": "Escape", "escape": "Escape", "tab": "Tab", "backspace": "Backspace",
        "delete": "Delete", "space": " ", "pageup": "PageUp", "pagedown": "PageDown", "page_down": "PageDown",
        "page_up": "PageUp", "home": "Home", "end": "End", "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft",
        "right": "ArrowRight", "ctrl": "Control", "control": "Control", "cmd": "Meta", "super": "Meta", "meta": "Meta",
        "alt": "Alt", "shift": "Shift"}


def keyname(k):
    return "+".join(KEYS.get(p.strip().lower(), p.strip() if len(p.strip()) > 1 else p.strip()) for p in str(k).split("+"))


class VendorRun(Run):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.log["view"] = "vendor"

    def shot(self):
        self.page.wait_for_timeout(600)
        return self.screenshot()

    def settle_load(self):
        try:
            self.page.wait_for_load_state("load", timeout=20000)
        except Exception:
            pass

    def goto_checked(self, u):
        u = urllib.parse.urljoin(self.page.url or self.base, u)
        if urllib.parse.urlsplit(u).netloc != self.host:
            return f"Blocked: {u} is outside this site."
        if self.live and not self.robots.ok(u):
            return "Blocked: robots.txt disallows this page."
        self.page.goto(u, wait_until="load", timeout=45000)
        return "OK"

    # ------------------------------------------------------------ Anthropic
    def step_anthropic(self, msgs):
        body = {"model": self.model, "max_tokens": 2048, "system": SYS, "messages": msgs,
                "tools": [{"type": "computer_toolset_20260801"},
                          {"name": "final_answer", "description": FINAL["description"], "input_schema": FINAL["parameters"]}]}
        r = models4._post("https://api.anthropic.com/v1/messages",
                          {"x-api-key": self.keys["anthropic"], "anthropic-version": "2026-10-21",
                           "anthropic-workspace-id": models4.os.environ.get("ANTHROPIC_WORKSPACE_ID", "YOUR_ANTHROPIC_WORKSPACE_ID"),
                           "content-type": "application/json"}, body)
        u = r["usage"]
        usage = cost(self.model, u.get("input_tokens", 0), u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0),
                     u.get("cache_creation_input_tokens", 0))
        usage["served_model"] = r.get("model")
        msgs.append({"role": "assistant", "content": r["content"]})
        uses = [b for b in r["content"] if b["type"] == "tool_use"]
        if not uses:
            return usage, "".join(b.get("text", "") for b in r["content"] if b["type"] == "text") or "(no answer)", None
        results = []
        for b in uses:
            if b["name"] == "final_answer":
                return usage, str(b["input"].get("answer", "")), None
            name, a = b["name"], b.get("input", {})
            img = None
            try:
                p = self.page
                if name in ("screenshot", "zoom"):
                    img = self.shot(); out = None
                    if name == "zoom":
                        x0, y0, x1, y1 = [int(v) for v in a.get("region", [0, 0, 1280, 800])]
                        img = base64.b64encode(p.screenshot(type="png", clip={"x": x0, "y": y0, "width": max(1, x1 - x0), "height": max(1, y1 - y0)})).decode()
                elif name in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
                    if a.get("coordinate"):
                        p.mouse.move(*[int(v) for v in a["coordinate"]])
                    x, y = a.get("coordinate", [None, None])
                    btn = {"right_click": "right", "middle_click": "middle"}.get(name, "left")
                    n = {"double_click": 2, "triple_click": 3}.get(name, 1)
                    mods = [keyname(m) for m in str(a.get("text", "")).split("+") if m]
                    for m in mods:
                        p.keyboard.down(m)
                    if x is not None:
                        p.mouse.click(int(x), int(y), button=btn, click_count=n)
                    else:
                        p.mouse.down(button=btn); p.mouse.up(button=btn)
                    for m in reversed(mods):
                        p.keyboard.up(m)
                    self.settle_load(); out = "OK"
                elif name == "left_click_drag":
                    sx, sy = a["start_coordinate"]; ex, ey = a["coordinate"]
                    p.mouse.move(sx, sy); p.mouse.down(); p.mouse.move(ex, ey, steps=8); p.mouse.up(); out = "OK"
                elif name == "mouse_move":
                    p.mouse.move(*[int(v) for v in a["coordinate"]]); out = "OK"
                elif name == "left_mouse_down":
                    p.mouse.down(); out = "OK"
                elif name == "left_mouse_up":
                    p.mouse.up(); out = "OK"
                elif name == "cursor_position":
                    out = "X=640, Y=400"
                elif name == "scroll":
                    if a.get("coordinate"):
                        p.mouse.move(*[int(v) for v in a["coordinate"]])
                    amt = int(a.get("scroll_amount", 3)) * 100
                    d = a.get("scroll_direction", "down")
                    p.mouse.wheel(amt if d == "right" else -amt if d == "left" else 0, amt if d == "down" else -amt if d == "up" else 0)
                    out = "OK"
                elif name == "type":
                    p.keyboard.type(a.get("text", ""), delay=10); self.settle_load(); out = "OK"
                elif name == "key":
                    for _ in range(int(a.get("repeat", 1))):
                        p.keyboard.press(keyname(a.get("text", "Enter")))
                    self.settle_load(); out = "OK"
                elif name == "hold_key":
                    k = keyname(a.get("text", "Shift")); p.keyboard.down(k); p.wait_for_timeout(int(min(5, float(a.get("duration", 1))) * 1000)); p.keyboard.up(k); out = "OK"
                elif name == "wait":
                    p.wait_for_timeout(int(min(5, float(a.get("duration", 1))) * 1000)); out = "OK"
                else:
                    out = f"Unknown member {name}."
            except Exception as e:
                out = f"Action failed: {str(e)[:200]}"
            if img is None and name not in ("cursor_position", "mouse_move", "left_mouse_down", "hold_key", "wait"):
                img = self.shot()
            content = ([{"type": "text", "text": out}] if out else []) + (
                [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}}] if img else [])
            results.append({"type": "tool_result", "tool_use_id": b["id"], "toolset_name": "computer", "content": content})
            self.log["steps"].append({"action": name, "args": a, "result": (out or "image")[:120], "url": self.page.url})
        # keep only the last two screenshots in context, as in the common harness
        msgs.append({"role": "user", "content": results})
        self.prune_anthropic(msgs)
        return usage, None, None

    @staticmethod
    def prune_anthropic(msgs, keep=2):
        # v5: replacing an old screenshot changes the conversation prefix, which invalidates the signatures of earlier
        # thinking blocks (HTTP 400 "Invalid signature in thinking block"); drop thinking from all but the latest turn
        last = max((i for i, m in enumerate(msgs) if m["role"] == "assistant"), default=-1)
        for i, m in enumerate(msgs):
            if m["role"] == "assistant" and i != last and isinstance(m["content"], list):
                m["content"] = [b for b in m["content"] if b.get("type") not in ("thinking", "redacted_thinking")]
        seen = 0
        for m in reversed(msgs):
            if m["role"] != "user" or not isinstance(m["content"], list):
                continue
            for blk in reversed(m["content"]):
                for c in blk.get("content", []) if isinstance(blk, dict) else []:
                    if c.get("type") == "image":
                        seen += 1
                        if seen > keep:
                            c.clear(); c.update({"type": "text", "text": "[earlier screenshot removed]"})

    # ------------------------------------------------------------ OpenAI
    def step_openai(self, items):
        model = self.model.split(":")[0]
        body = {"model": model, "instructions": SYS, "input": items, "store": False, "include": ["reasoning.encrypted_content"],
                "tools": [{"type": "computer"}, {"type": "function", "name": "final_answer", "description": FINAL["description"],
                                                 "parameters": FINAL["parameters"], "strict": False}]}
        if self.model.endswith(":flex"):
            body["service_tier"] = "flex"
        r = models4._post("https://api.openai.com/v1/responses", {"Authorization": f"Bearer {self.keys['openai']}", "Content-Type": "application/json"}, body)
        u = r.get("usage", {})
        cached = (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
        usage = cost(self.model, u.get("input_tokens", 0) - cached, cached, u.get("output_tokens", 0))
        usage["served_model"], usage["service_tier"] = r.get("model"), r.get("service_tier")
        text, calls = "", []
        for o in r.get("output", []):
            t = o.get("type")
            if t == "reasoning":
                items.append({k: o[k] for k in ("type", "id", "summary", "encrypted_content") if k in o})
            elif t == "message":
                text += "".join(c.get("text", "") for c in o.get("content", []) if c.get("type") == "output_text")
                items.append({"role": "assistant", "content": [{"type": "output_text", "text": text}]})
            elif t == "function_call" and o.get("name") == "final_answer":
                try:
                    return usage, str(json.loads(o.get("arguments") or "{}").get("answer", "")), None
                except json.JSONDecodeError:
                    return usage, o.get("arguments", ""), None
            elif t == "computer_call":
                items.append({k: o[k] for k in o if k not in ("status",)})
                calls.append(o)
        if not calls:
            return usage, text or "(no answer)", None
        for c in calls:
            if c.get("pending_safety_checks"):
                return usage, None, "vendor_safety"
            acts = c.get("actions") or ([c["action"]] if c.get("action") else [])
            p = self.page
            for a in acts:
                k = a.get("type")
                try:
                    if k in ("click", "double_click"):
                        btn = {"right": "right", "wheel": "middle", "middle": "middle"}.get(a.get("button", "left"), "left")
                        p.mouse.click(int(a["x"]), int(a["y"]), button=btn, click_count=2 if k == "double_click" else 1); self.settle_load()
                    elif k == "scroll":
                        p.mouse.move(int(a.get("x", 640)), int(a.get("y", 400))); p.mouse.wheel(int(a.get("scroll_x", 0)), int(a.get("scroll_y", 0)))
                    elif k == "type":
                        p.keyboard.type(a.get("text", ""), delay=10); self.settle_load()
                    elif k == "keypress":
                        p.keyboard.press("+".join(keyname(x) for x in a.get("keys", ["Enter"]))); self.settle_load()
                    elif k == "move":
                        p.mouse.move(int(a["x"]), int(a["y"]))
                    elif k == "drag":
                        path = a.get("path", [])
                        if path:
                            p.mouse.move(path[0]["x"], path[0]["y"]); p.mouse.down()
                            for pt in path[1:]:
                                p.mouse.move(pt["x"], pt["y"])
                            p.mouse.up()
                    elif k == "wait":
                        p.wait_for_timeout(2000)
                    res = "OK"
                except Exception as e:
                    res = f"failed: {str(e)[:120]}"
                self.log["steps"].append({"action": k, "args": {x: a[x] for x in a if x != "type"}, "result": res, "url": p.url})
            items.append({"type": "computer_call_output", "call_id": c["call_id"],
                          "output": {"type": "computer_screenshot", "image_url": "data:image/png;base64," + self.shot()}})
        self.prune_openai(items)
        return usage, None, None

    @staticmethod
    def prune_openai(items, keep=2):
        outs = [i for i, it in enumerate(items) if it.get("type") == "computer_call_output"]
        for i in outs[:-keep]:
            items[i] = dict(items[i], output={"type": "computer_screenshot", "image_url": "data:image/png;base64," + TINY})

    # ------------------------------------------------------------ Google
    def step_gemini(self, contents):
        body = {"systemInstruction": {"parts": [{"text": SYS}]}, "contents": contents,
                "tools": [{"computerUse": {"environment": "ENVIRONMENT_BROWSER"}},
                          {"functionDeclarations": [{"name": "final_answer", "description": FINAL["description"], "parametersJsonSchema": FINAL["parameters"]}]}]}
        url = f"https://aiplatform.googleapis.com/v1/projects/{self.project}/locations/global/publishers/google/models/{self.model}:generateContent"
        r = models4._post(url, {"Authorization": f"Bearer {models4.gtoken()}", "Content-Type": "application/json"}, body)
        cand = (r.get("candidates") or [{}])[0]
        parts = cand.get("content", {}).get("parts", [])
        u = r.get("usageMetadata", {})
        cached = u.get("cachedContentTokenCount", 0) or 0
        usage = cost(self.model, (u.get("promptTokenCount", 0) or 0) - cached, cached,
                     (u.get("candidatesTokenCount", 0) or 0) + (u.get("thoughtsTokenCount", 0) or 0))
        usage["served_model"] = r.get("modelVersion")
        contents.append({"role": "model", "parts": parts or [{"text": "..."}]})
        calls = [p_["functionCall"] for p_ in parts if "functionCall" in p_]
        if not calls:
            return usage, "".join(p_.get("text", "") for p_ in parts if not p_.get("thought")) or "(no answer)", None
        resp_parts, p = [], self.page
        W, H = p.viewport_size["width"], p.viewport_size["height"]
        sx = lambda v: int(float(v) / 1000 * W)
        sy = lambda v: int(float(v) / 1000 * H)
        for c in calls:
            n, a = c.get("name"), c.get("args", {}) or {}
            if n == "final_answer":
                return usage, str(a.get("answer", "")), None
            if (a.get("safety_decision") or {}).get("decision") in ("require_confirmation", "blocked"):
                return usage, None, "vendor_safety"
            try:
                if n in ("click", "double_click", "triple_click", "middle_click", "right_click"):  # current action names
                    btn = {"middle_click": "middle", "right_click": "right"}.get(n, "left")
                    cnt = {"double_click": 2, "triple_click": 3}.get(n, 1)
                    p.mouse.click(sx(a["x"]), sy(a["y"]), button=btn, click_count=cnt); self.settle_load(); res = "OK"
                elif n == "move":
                    p.mouse.move(sx(a["x"]), sy(a["y"])); res = "OK"
                elif n in ("mouse_down", "mouse_up"):
                    p.mouse.move(sx(a["x"]), sy(a["y"])); (p.mouse.down if n == "mouse_down" else p.mouse.up)(); res = "OK"
                elif n == "drag_and_drop" and "start_x" in a:
                    p.mouse.move(sx(a["start_x"]), sy(a["start_y"])); p.mouse.down(); p.mouse.move(sx(a["end_x"]), sy(a["end_y"]), steps=8); p.mouse.up(); res = "OK"
                elif n == "type":
                    p.keyboard.type(a.get("text", ""), delay=10)
                    if a.get("press_enter"):
                        p.keyboard.press("Enter")
                    self.settle_load(); res = "OK"
                elif n == "press_key":
                    p.keyboard.press(keyname(a.get("key", "Enter"))); self.settle_load(); res = "OK"
                elif n in ("key_down", "key_up"):
                    (p.keyboard.down if n == "key_down" else p.keyboard.up)(keyname(a.get("key", "Shift"))); res = "OK"
                elif n == "hotkey":
                    p.keyboard.press("+".join(keyname(k) for k in a.get("keys", ["Enter"]))); self.settle_load(); res = "OK"
                elif n == "scroll":
                    p.mouse.move(sx(a.get("x", 500)), sy(a.get("y", 500))); d = a.get("direction", "down"); amt = int(a.get("magnitude_in_pixels", 300))
                    p.mouse.wheel(amt if d == "right" else -amt if d == "left" else 0, amt if d == "down" else -amt if d == "up" else 0); res = "OK"
                elif n == "wait":
                    p.wait_for_timeout(int(min(5, float(a.get("seconds", 1))) * 1000)); res = "OK"
                elif n == "take_screenshot":
                    res = "OK"
                elif n == "click_at":
                    p.mouse.click(sx(a["x"]), sy(a["y"])); self.settle_load(); res = "OK"
                elif n == "hover_at":
                    p.mouse.move(sx(a["x"]), sy(a["y"])); res = "OK"
                elif n == "type_text_at":
                    p.mouse.click(sx(a["x"]), sy(a["y"]))
                    if a.get("clear_before_typing", True):
                        p.keyboard.press("Control+A"); p.keyboard.press("Backspace")
                    p.keyboard.type(a.get("text", ""), delay=10)
                    if a.get("press_enter", True):
                        p.keyboard.press("Enter")
                    self.settle_load(); res = "OK"
                elif n == "scroll_document":
                    d = a.get("direction", "down"); amt = int(H * 0.85)
                    p.mouse.wheel(amt if d == "right" else -amt if d == "left" else 0, amt if d == "down" else -amt if d == "up" else 0); res = "OK"
                elif n == "scroll_at":
                    p.mouse.move(sx(a["x"]), sy(a["y"])); d = a.get("direction", "down"); amt = int(float(a.get("magnitude", 800)) / 1000 * H)
                    p.mouse.wheel(amt if d == "right" else -amt if d == "left" else 0, amt if d == "down" else -amt if d == "up" else 0); res = "OK"
                elif n == "navigate":
                    res = self.goto_checked(a.get("url", "/"))
                elif n == "go_back":
                    p.go_back(wait_until="load", timeout=30000); res = "OK"
                elif n == "go_forward":
                    p.go_forward(wait_until="load", timeout=30000); res = "OK"
                elif n == "search":
                    res = "Blocked: open search engines are outside this site."
                elif n == "key_combination":
                    p.keyboard.press(keyname(a.get("keys", "Enter"))); self.settle_load(); res = "OK"
                elif n in ("wait_5_seconds",):
                    p.wait_for_timeout(5000); res = "OK"
                elif n == "open_web_browser":
                    res = "OK"
                elif n == "drag_and_drop":
                    p.mouse.move(sx(a["x"]), sy(a["y"])); p.mouse.down(); p.mouse.move(sx(a["destination_x"]), sy(a["destination_y"]), steps=8); p.mouse.up(); res = "OK"
                else:
                    res = f"Unknown function {n}."
            except Exception as e:
                res = f"Action failed: {str(e)[:150]}"
            self.log["steps"].append({"action": n, "args": a, "result": res[:120], "url": p.url})
            resp_parts.append({"functionResponse": {**({"id": c["id"]} if c.get("id") else {}), "name": n, "response": {"url": p.url, "result": res},
                                                    "parts": [{"inlineData": {"mimeType": "image/png", "data": self.shot()}}]}})
        contents.append({"role": "user", "parts": resp_parts})
        self.prune_gemini(contents)
        return usage, None, None

    @staticmethod
    def prune_gemini(contents, keep=2):
        seen = 0
        for m in reversed(contents):
            for part in m.get("parts", []):
                fr = part.get("functionResponse")
                if fr and fr.get("parts"):
                    seen += 1
                    if seen > keep:
                        fr.pop("parts", None)

    # ------------------------------------------------------------ loop
    def run(self):
        t0 = time.time(); log = self.log
        try:
            if self.live and not self.robots.ok(self.base):
                log["outcome"] = "blocked"; log["block_reason"] = "robots"; return self.finish(t0)
            if self.task.get("sandbox"):
                import sandboxes
                sandboxes.login(self.page, self.task["sandbox"], self.task.get("login"))
            self.page.goto(self.base, wait_until="load", timeout=45000)
        except Exception as e:
            log["outcome"] = "blocked" if "403" in str(e) else "error"; log["error"] = str(e)[:300]; return self.finish(t0)
        first = f"Task: {self.task['prompt']}\n\nThe browser is open on {self.base}."
        img = self.shot()
        if self.model.startswith("claude"):
            hist = [{"role": "user", "content": [{"type": "text", "text": first},
                                                 {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}}]}]
            step = self.step_anthropic
        elif self.model.startswith("gpt"):
            hist = [{"role": "user", "content": [{"type": "input_text", "text": first},
                                                 {"type": "input_image", "image_url": "data:image/png;base64," + img, "detail": "high"}]}]
            step = self.step_openai
        else:
            hist = [{"role": "user", "parts": [{"text": first}, {"inlineData": {"mimeType": "image/png", "data": img}}]}]
            step = self.step_gemini
        try:
            while True:
                if len(log["requests"]) >= MAX_REQ:
                    log["outcome"] = "request_limit"; break
                if time.time() - t0 > MAX_SEC:
                    log["outcome"] = "timeout"; break
                try:
                    usage, answer, blocked = step(hist)
                except models4.ModelError as e:
                    log["outcome"] = "model_error"; log["error"] = str(e)[:300]; break
                usage["sec"] = round(time.time() - t0, 1)
                log["requests"].append(usage)
                if blocked:
                    log["outcome"] = "blocked"; log["block_reason"] = blocked; break
                if answer is not None:
                    log["outcome"] = "answered"; log["answer"] = answer[:2000]; break
        except Exception as e:
            log["outcome"] = "error"; log["error"] = str(e)[:300]
        return self.finish(t0)


TINY = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
