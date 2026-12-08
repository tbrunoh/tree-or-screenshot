"""Build-time seed for the Grocy sandbox (authentication disabled, production mode, fixed dates)."""
import json, os, shutil, subprocess, sys, time, urllib.request, urllib.error

ROOT = "/opt/sandbox/grocy"
B = "http://127.0.0.1:8082"


def call(method, path, body=None):
    req = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            return json.loads(t) if t.strip() else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} {body}: {e.code} {e.read().decode()[:400]}")


srv = subprocess.Popen(["php", "-S", "127.0.0.1:8082", "-t", f"{ROOT}/public", "/opt/sandbox/build/router.php"], cwd=f"{ROOT}/public")
for _ in range(90):
    try:
        urllib.request.urlopen(B + "/stockoverview", timeout=30); break
    except Exception as e:
        time.sleep(1)
print("grocy up", flush=True)
qus = {q["name"]: int(q["id"]) for q in call("GET", "/api/objects/quantity_units")}
locs = {l["name"]: int(l["id"]) for l in call("GET", "/api/objects/locations")}
print("defaults", qus, locs, flush=True)
for name in ["Fridge", "Pantry", "Freezer"]:
    if name not in locs:
        locs[name] = int(call("POST", "/api/objects/locations", {"name": name})["created_object_id"])
for name, plural in [("Piece", "Pieces"), ("Pack", "Packs"), ("Bottle", "Bottles")]:
    if name not in qus:
        qus[name] = int(call("POST", "/api/objects/quantity_units", {"name": name, "name_plural": plural})["created_object_id"])
P = [("Oat milk", "Fridge", "Bottle", 2), ("Greek yogurt", "Fridge", "Piece", 3), ("Cheddar cheese", "Fridge", "Pack", 1),
     ("Basmati rice", "Pantry", "Pack", 1), ("Black beans", "Pantry", "Piece", 4), ("Olive oil", "Pantry", "Bottle", 1),
     ("Frozen peas", "Freezer", "Pack", 1), ("Vanilla ice cream", "Freezer", "Piece", 0), ("Ground coffee", "Pantry", "Pack", 1)]
pid = {}
for name, loc, qu, minimum in P:
    body = {"name": name, "location_id": locs[loc], "qu_id_purchase": qus[qu], "qu_id_stock": qus[qu],
            "qu_id_consume": qus[qu], "qu_id_price": qus[qu], "min_stock_amount": minimum}
    try:
        pid[name] = int(call("POST", "/api/objects/products", body)["created_object_id"])
    except RuntimeError as e:
        print("retry without consume/price units:", str(e)[:200], flush=True)
        for k in ("qu_id_consume", "qu_id_price"):
            body.pop(k, None)
        body["qu_factor_purchase_to_stock"] = 1
        pid[name] = int(call("POST", "/api/objects/products", body)["created_object_id"])
STOCK = [("Oat milk", 2, "2026-12-20", 2.49), ("Oat milk", 1, "2027-01-05", 2.49), ("Greek yogurt", 4, "2026-12-14", 0.99),
         ("Cheddar cheese", 1, "2027-01-30", 4.25), ("Basmati rice", 2, "2027-09-01", 3.10), ("Black beans", 6, "2028-03-15", 0.89),
         ("Olive oil", 1, "2027-11-30", 8.99), ("Frozen peas", 3, "2027-06-30", 1.75), ("Ground coffee", 2, "2027-04-12", 6.50)]
for name, amt, bbd, price in STOCK:
    call("POST", f"/api/stock/products/{pid[name]}/add", {"amount": amt, "best_before_date": bbd, "price": price})
call("POST", "/api/objects/shopping_list", {"product_id": pid["Vanilla ice cream"], "amount": 1, "shopping_list_id": 1})
srv.terminate(); srv.wait()
shutil.copy(f"{ROOT}/data/grocy.db", "/opt/sandbox/grocy.pristine.db")
print("grocy seeded", len(P), "products,", len(STOCK), "stock entries", flush=True)
