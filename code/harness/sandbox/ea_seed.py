"""Build-time seed for the Easy!Appointments sandbox: MariaDB on a local socket, console install (administrator /
administrator, plus the app's own sample records), then services, providers and customers through the REST API."""
import base64, json, os, re, shutil, subprocess, time, urllib.request, urllib.error

ROOT = "/opt/sandbox/ea"
B = "http://127.0.0.1:8083"


def sh(cmd, **kw):
    print("+", cmd, flush=True)
    return subprocess.run(cmd, shell=True, check=True, text=True, capture_output=True, **kw).stdout


def mysqld_start():
    subprocess.Popen(["mysqld_safe", "--user=mysql", "--skip-networking=0", "--bind-address=127.0.0.1"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if subprocess.run("mysqladmin ping --silent", shell=True).returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError("mysqld did not start")


os.makedirs("/run/mysqld", exist_ok=True); sh("chown mysql:mysql /run/mysqld")
mysqld_start()
sh("""mysql -e "CREATE DATABASE IF NOT EXISTS easyappointments; CREATE USER IF NOT EXISTS 'ea'@'localhost' IDENTIFIED BY 'ea-sandbox'; CREATE USER IF NOT EXISTS 'ea'@'127.0.0.1' IDENTIFIED BY 'ea-sandbox'; GRANT ALL ON easyappointments.* TO 'ea'@'localhost'; GRANT ALL ON easyappointments.* TO 'ea'@'127.0.0.1'; FLUSH PRIVILEGES;" """)
cfg = open(f"{ROOT}/config-sample.php").read()
for k, v in {"BASE_URL": B, "DB_HOST": "127.0.0.1", "DB_NAME": "easyappointments", "DB_USERNAME": "ea", "DB_PASSWORD": "ea-sandbox"}.items():
    cfg = re.sub(rf"(const {k}\s*=\s*)'[^']*'", rf"\g<1>'{v}'", cfg)
cfg = re.sub(r"(const DEBUG_MODE\s*=\s*)\w+", r"\g<1>false", cfg)
open(f"{ROOT}/config.php", "w").write(cfg)
print(sh(f"cd {ROOT} && php index.php console install")[-400:], flush=True)
srv = subprocess.Popen(["php", "-S", "127.0.0.1:8083", "-t", ROOT, "/opt/sandbox/build/router.php"], cwd=ROOT)
for _ in range(60):
    try:
        urllib.request.urlopen(B + "/", timeout=10); break
    except Exception:
        time.sleep(1)
AUTH = "Basic " + base64.b64encode(b"administrator:administrator").decode()


def api(method, path, body=None):
    req = urllib.request.Request(f"{B}/index.php/api/v1{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": AUTH, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: {e.code} {e.read().decode()[:400]}")


S = {}
for name, dur, price in [("Haircut", 30, 35), ("Beard trim", 15, 15), ("Colour consultation", 60, 0)]:
    S[name] = api("POST", "/services", {"name": name, "duration": dur, "price": price, "currency": "USD", "description": "",
                                       "availabilitiesType": "flexible", "attendantsNumber": 1})["id"]
day = {"start": "09:00", "end": "17:00", "breaks": [{"start": "12:00", "end": "13:00"}]}
plan = {d: (dict(day) if d not in ("saturday", "sunday") else None) for d in
        ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]}
for first, last, svcs in [("Ana", "Silva", ["Haircut", "Colour consultation"]), ("Marco", "Rossi", ["Haircut", "Beard trim"])]:
    api("POST", "/providers", {"firstName": first, "lastName": last, "email": f"{first.lower()}@example.test", "phone": "+15550100",
                               "timezone": "UTC", "language": "english", "services": [S[x] for x in svcs],
                               "settings": {"username": first.lower() + "-sandbox", "password": "sandbox-" + first.lower(),
                                            "notifications": False, "googleSync": False, "syncFutureDays": 90, "syncPastDays": 30,
                                            "calendarView": "default", "workingPlan": plan, "workingPlanExceptions": {}}})
for first, last in [("Priya", "Nair"), ("Daniel", "Okoro")]:
    api("POST", "/customers", {"firstName": first, "lastName": last, "email": f"{first.lower()}@example.test", "phone": "+15550199",
                               "timezone": "UTC", "language": "english"})
srv.terminate(); srv.wait()
sh("mysqladmin shutdown")
time.sleep(2)
sh("tar cf /opt/sandbox/ea-mysql.pristine.tar -C /var/lib mysql")
print("ea seeded: 3 services, 2 providers, 2 customers", flush=True)
