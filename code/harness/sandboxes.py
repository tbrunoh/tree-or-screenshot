"""Sandbox control for Part B. Each app runs on localhost inside the harness container, is reset to its pristine
database before every run, and, where the task needs a signed-in user, is logged in by the harness (never the model)
with the app's local test account. Ground truth for tasks that change data is read from the app's database."""
import os, shutil, sqlite3, subprocess, time, urllib.request

ROUTER = "/opt/sandbox/build/router.php"
APPS = {
    "kanboard": {"docroot": "/opt/sandbox/kanboard", "port": 8081, "router": False, "kind": "sqlite",
                 "db": "/opt/sandbox/kanboard/data/db.sqlite", "pristine": "/opt/sandbox/kanboard.pristine.sqlite",
                 "login": ("/?controller=AuthController&action=login", "admin", "admin"), "login_default": True},
    "grocy": {"docroot": "/opt/sandbox/grocy/public", "port": 8082, "router": True, "kind": "sqlite",
              "db": "/opt/sandbox/grocy/data/grocy.db", "pristine": "/opt/sandbox/grocy.pristine.db",
              "login": None, "login_default": False},
    "ea": {"docroot": "/opt/sandbox/ea", "port": 8083, "router": True, "kind": "mysql", "dbname": "easyappointments",
           "pristine": "/opt/sandbox/ea-mysql.pristine.tar",
           "login": ("/index.php/login", "administrator", "administrator"), "login_default": False},
}
_srv = {}


def _mysql_restart(a):
    subprocess.run("mysqladmin shutdown", shell=True, capture_output=True)
    for _ in range(30):
        if subprocess.run("mysqladmin ping --silent", shell=True).returncode != 0:
            break
        time.sleep(0.5)
    shutil.rmtree("/var/lib/mysql", ignore_errors=True)
    subprocess.run(f"tar xf {a['pristine']} -C /var/lib", shell=True, check=True)
    os.makedirs("/run/mysqld", exist_ok=True)
    subprocess.run("chown -R mysql:mysql /var/lib/mysql /run/mysqld", shell=True)
    subprocess.Popen(["mysqld_safe", "--user=mysql", "--bind-address=127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if subprocess.run("mysqladmin ping --silent", shell=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError("mysqld did not come back")


def reset(app):
    a = APPS[app]
    if app in _srv:
        _srv[app].terminate(); _srv[app].wait()
    if a["kind"] == "sqlite":
        shutil.copy(a["pristine"], a["db"])
    else:
        _mysql_restart(a)
    cmd = ["php", "-S", f"127.0.0.1:{a['port']}", "-t", a["docroot"]] + ([ROUTER] if a["router"] else [])
    _srv[app] = subprocess.Popen(cmd, cwd=a["docroot"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{a['port']}/", timeout=10); return
        except Exception:
            time.sleep(0.5)


def login(page, app, wanted=None):
    """Harness-side login with the sandbox's local test account, before the model sees anything."""
    a = APPS[app]
    if not (a["login_default"] if wanted is None else wanted) or not a["login"]:
        return
    path, user, pw = a["login"]
    page.goto(f"http://127.0.0.1:{a['port']}{path}", wait_until="load")
    page.locator("input[name=username], #username").first.fill(user)
    page.locator("input[name=password], #password").first.fill(pw)
    page.locator("button[type=submit], input[type=submit], #login").first.click()
    try:  # some apps sign in with a script and then redirect
        page.wait_for_url(lambda u: "login" not in u.lower(), timeout=15000)
    except Exception:
        pass
    page.wait_for_load_state("load")


def query(app, sql, args=()):
    a = APPS[app]
    if a["kind"] == "sqlite":
        con = sqlite3.connect(a["db"])
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()
    out = subprocess.run(["mysql", "-N", "-B", a["dbname"], "-e", sql], capture_output=True, text=True, check=True).stdout
    return [tuple(l.split("\t")) for l in out.splitlines()]


def check(task):
    """True when every state condition holds. Each condition: {"sql", "expect"} compared to the first cell as text."""
    for c in task["state"]:
        rows = query(task["sandbox"], c["sql"], tuple(c.get("args", ())))
        got = rows[0][0] if rows and rows[0] else None
        if str(got) != str(c["expect"]):
            return False
    return True
