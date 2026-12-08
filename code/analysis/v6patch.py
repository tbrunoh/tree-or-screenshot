"""Harness v6: two more bug fixes found in the recovery pass of 8 December 2026.
1. models4.gtoken: refresh the Google access token from its own expiry time, not a fixed 25-minute cache. On Cloud Run
   the metadata server can hand back a token with little lifetime left, so a 25-minute cache served expired tokens
   (HTTP 401 UNAUTHENTICATED on Gemini runs in long shards).
2. vendor_cu.prune_anthropic: drop thinking blocks from every assistant turn, the latest included. Replacing old
   screenshots changes the conversation prefix, and the API rejects any thinking block bound to the old prefix; its
   error message names removing the block as the fix.
Run from ~/s4. Writes harness/models4.py and harness/vendor_cu.py in place; prints the new source hash."""
import hashlib, glob, re

m = open("harness/models4.py").read()
old = m[m.index("def gtoken():"):m.index("def call_gemini(")]
new = '''def gtoken():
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


'''
assert old.count("_TOK") >= 2
m = m.replace(old, new)
open("harness/models4.py", "w").write(m)

v = open("harness/vendor_cu.py").read()
a = 'if m["role"] == "assistant" and i != last and isinstance(m["content"], list):'
assert v.count(a) == 1, "vendor_cu.py is not the v5 source"
v = v.replace(a, 'if m["role"] == "assistant" and isinstance(m["content"], list):')
v = v.replace("drop thinking from all but the latest turn", "v6: drop thinking from every turn, the latest included")
open("harness/vendor_cu.py", "w").write(v)

compile(m, "models4.py", "exec"); compile(v, "vendor_cu.py", "exec")
h = hashlib.sha256()
for f in sorted(glob.glob("harness/*.py")) + ["harness/Dockerfile"]:
    h.update(open(f, "rb").read())
print("V6_PATCHED", h.hexdigest())
