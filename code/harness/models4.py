"""Study 4 model adapters with images. One internal message format:
  {"role": "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "arguments"}], "raw": vendor items to replay}
  {"role": "tool", "tool_call_id": str, "content": str, "image": base64 PNG or None}
Every call is stateless: the harness sends the history it chose to keep, so older screenshots can be replaced with a
text note (the registered rule keeps the last two). Keys come from Secret Manager; nothing is logged."""
import json, os, time, threading
import requests

from prices4 import cost

TIMEOUT = 180
IMG_NOTE = "[An earlier screenshot was removed to keep the request short.]"


class ModelError(Exception):
    pass


def _post(url, headers, body, retries=5):
    err = ""
    for a in range(retries):
        try:
            r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}: {r.text[:400]}"
            if r.status_code in (408, 429, 500, 502, 503, 504, 529):
                time.sleep(min(60, int(r.headers.get("retry-after", 0) or 0) or 4 * 2 ** a)); continue
            raise ModelError(err)
        except requests.RequestException as e:
            err = repr(e)[:300]; time.sleep(4 * 2 ** a)
    raise ModelError(err)


def prune_images(messages, keep=2):
    """Keep the last `keep` screenshots; older ones become a text note."""
    idx = [i for i, m in enumerate(messages) if m.get("image")]
    drop = set(idx[:-keep]) if keep else set(idx)
    out = []
    for i, m in enumerate(messages):
        if i in drop:
            m = dict(m); m["image"] = None; m["content"] = (m["content"] + "\n" + IMG_NOTE).strip()
        out.append(m)
    return out


# ---------------------------------------------------------------- Anthropic
def call_anthropic(model, key, system, messages, tools, max_tokens=1500):
    out = []
    for m in messages:
        if m["role"] == "user":
            c = [{"type": "text", "text": m["content"]}]
            if m.get("image"):
                c.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": m["image"]}})
            out.append({"role": "user", "content": c})
        elif m["role"] == "assistant":
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": t["id"], "name": t["name"], "input": t["arguments"]} for t in m.get("tool_calls") or []]
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "..."}]})
        else:
            content = [{"type": "text", "text": m["content"] or "ok"}]
            if m.get("image"):
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": m["image"]}})
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": content}
            if out and out[-1]["role"] == "user" and out[-1]["content"][0].get("type") == "tool_result":
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    if out:
        out[-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}
    body = {"model": model, "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": out, "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]}
    r = _post("https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-workspace-id": os.environ.get("ANTHROPIC_WORKSPACE_ID", "YOUR_ANTHROPIC_WORKSPACE_ID"),
              "content-type": "application/json"}, body)
    text = "".join(b.get("text", "") for b in r["content"] if b["type"] == "text")
    calls = [{"id": b["id"], "name": b["name"], "arguments": b["input"]} for b in r["content"] if b["type"] == "tool_use"]
    u = r["usage"]
    usage = cost(model, u.get("input_tokens", 0), u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0),
                 u.get("cache_creation_input_tokens", 0))
    usage["served_model"] = r.get("model")
    return {"role": "assistant", "content": text, "tool_calls": calls}, usage


# ---------------------------------------------------------------- OpenAI Responses API, stateless with encrypted reasoning
def call_openai(model, key, system, messages, tools, flex=True, detail="high"):
    items = []
    for m in messages:
        if m["role"] == "user":
            c = [{"type": "input_text", "text": m["content"]}]
            if m.get("image"):
                c.append({"type": "input_image", "image_url": "data:image/png;base64," + m["image"], "detail": detail})
            items.append({"role": "user", "content": c})
        elif m["role"] == "assistant":
            items += m.get("raw") or []
        else:
            out = [{"type": "input_text", "text": m["content"] or "ok"}]
            if m.get("image"):
                out.append({"type": "input_image", "image_url": "data:image/png;base64," + m["image"], "detail": detail})
            items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": out})
    body = {"model": model, "instructions": system, "input": items, "store": False,
            "include": ["reasoning.encrypted_content"],
            "tools": [{"type": "function", "name": t["name"], "description": t["description"], "parameters": t["parameters"],
                       "strict": False} for t in tools]}
    if flex:
        body["service_tier"] = "flex"
    r = _post("https://api.openai.com/v1/responses", {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, body)
    text, calls, raw = "", [], []
    for o in r.get("output", []):
        if o.get("type") == "reasoning":
            raw.append({k: o[k] for k in ("type", "id", "summary", "encrypted_content") if k in o})
        elif o.get("type") == "function_call":
            raw.append({"type": "function_call", "call_id": o["call_id"], "name": o["name"], "arguments": o.get("arguments") or "{}"})
            try:
                args = json.loads(o.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_unparsed": o.get("arguments")}
            calls.append({"id": o["call_id"], "name": o["name"], "arguments": args})
        elif o.get("type") == "message":
            t = "".join(c.get("text", "") for c in o.get("content", []) if c.get("type") == "output_text")
            text += t
            raw.append({"role": "assistant", "content": [{"type": "output_text", "text": t}]})
    u = r.get("usage", {})
    cached = (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
    usage = cost(f"{model}:flex" if flex else model, u.get("input_tokens", 0) - cached, cached, u.get("output_tokens", 0))
    usage["served_model"], usage["service_tier"] = r.get("model"), r.get("service_tier")
    return {"role": "assistant", "content": text, "tool_calls": calls, "raw": raw}, usage


# ---------------------------------------------------------------- Gemini on Vertex AI, native API
_TOK = {"t": None, "at": 0}
_L = threading.Lock()


def gtoken():
    with _L:
        import datetime, google.auth, google.auth.transport.requests
        c = _TOK.get("c")
        if c is None:
            c, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            _TOK["c"] = c
        left = (c.expiry - datetime.datetime.utcnow()).total_seconds() if getattr(c, "expiry", None) else -1
        if not c.token or left < 300:
            c.refresh(google.auth.transport.requests.Request())
        _TOK["t"], _TOK["at"] = c.token, time.time()
        return c.token


def call_gemini(model, project, system, messages, tools, resolution="MEDIA_RESOLUTION_ULTRA_HIGH"):
    contents, names = [], {}
    for m in messages:
        if m["role"] == "user":
            ps = [{"text": m["content"]}]
            if m.get("image"):
                ps.append({"inlineData": {"mimeType": "image/png", "data": m["image"]}, "mediaResolution": {"level": resolution}})
            contents.append({"role": "user", "parts": ps})
        elif m["role"] == "assistant":
            contents.append({"role": "model", "parts": m.get("raw") or [{"text": m.get("content") or "..."}]})
            for t in m.get("tool_calls") or []:
                names[t["id"]] = t["name"]
        else:
            # Vertex rejects an image beside a functionResponse in one turn, and bills an image nested inside a
            # functionResponse at a fixed size whatever mediaResolution says (tested 7 December 2026). So the
            # screenshot goes in its own user turn right after the function response, at the registered resolution.
            parts = [{"functionResponse": {"name": names.get(m["tool_call_id"], "tool"), "response": {"content": m["content"] or "ok"}}}]
            contents.append({"role": "user", "parts": parts})
            if m.get("image"):
                contents.append({"role": "user", "parts": [{"text": "Screenshot of the visible screen after the action:"},
                                 {"inlineData": {"mimeType": "image/png", "data": m["image"]}, "mediaResolution": {"level": resolution}}]})
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "tools": [{"functionDeclarations": [{"name": t["name"], "description": t["description"],
                                                 "parametersJsonSchema": t["parameters"]} for t in tools]}]}
    url = f"https://aiplatform.googleapis.com/v1/projects/{project}/locations/global/publishers/google/models/{model}:generateContent"
    r = _post(url, {"Authorization": f"Bearer {gtoken()}", "Content-Type": "application/json"}, body)
    cand = (r.get("candidates") or [{}])[0]
    parts = cand.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    calls = [{"id": f"g{len(messages)}_{i}", "name": p["functionCall"]["name"], "arguments": p["functionCall"].get("args", {})}
             for i, p in enumerate(parts) if "functionCall" in p]
    u = r.get("usageMetadata", {})
    cached = u.get("cachedContentTokenCount", 0) or 0
    outt = (u.get("candidatesTokenCount", 0) or 0) + (u.get("thoughtsTokenCount", 0) or 0)
    usage = cost(model, (u.get("promptTokenCount", 0) or 0) - cached, cached, outt)
    usage["served_model"] = r.get("modelVersion")
    return {"role": "assistant", "content": text, "tool_calls": calls, "raw": parts}, usage


def call(model, keys, project, system, messages, tools, keep_images=2, **kw):
    msgs = prune_images(messages, keep_images)
    if model.startswith("claude"):
        return call_anthropic(model, keys["anthropic"], system, msgs, tools)
    if model.startswith("gpt"):
        return call_openai(model.split(":")[0], keys["openai"], system, msgs, tools, flex=model.endswith(":flex"),
                           detail=kw.get("detail", "high"))
    return call_gemini(model, project, system, msgs, tools, resolution=kw.get("resolution", "MEDIA_RESOLUTION_ULTRA_HIGH"))
