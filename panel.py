#!/usr/bin/env python3
"""Панель: серверы, клиенты, выдача конфига приложению."""
import base64, hashlib, hmac, html, json, os, secrets, shutil, sqlite3, ssl, subprocess, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DOMAIN = "panel.krancardinalcommerce.com"
PORT = int(os.environ.get("PORT", 443))
DB = os.environ.get("DB", "/var/lib/panel/data.db")
ADMIN = os.environ.get("ADMIN_PASSWORD", "")
APP_SECRET = os.environ.get("APP_SECRET", "")
FOREVER = 315360000
FAILS = {}

def q(sql, *args):
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with c:
            return c.execute(sql, args).fetchall()
    finally:
        c.close()

def init():
    q("CREATE TABLE IF NOT EXISTS servers(id INTEGER PRIMARY KEY, name TEXT, host TEXT, port INTEGER, proxy TEXT, payload TEXT)")
    if "hostkey" not in [r["name"] for r in q("PRAGMA table_info(servers)")]:
        q("ALTER TABLE servers ADD COLUMN hostkey TEXT DEFAULT ''")
    if "sni" not in [r["name"] for r in q("PRAGMA table_info(servers)")]:
        q("ALTER TABLE servers ADD COLUMN sni TEXT DEFAULT ''")
    for col in ("wspath", "wshost"):
        if col not in [r["name"] for r in q("PRAGMA table_info(servers)")]:
            q(f"ALTER TABLE servers ADD COLUMN {col} TEXT DEFAULT ''")
    q("CREATE TABLE IF NOT EXISTS clients(device TEXT PRIMARY KEY, name TEXT, server INTEGER, login TEXT, password TEXT, blocked INTEGER DEFAULT 0)")
    q("CREATE TABLE IF NOT EXISTS pending(device TEXT PRIMARY KEY, seen REAL)")

def e(v):
    return html.escape(str(v), quote=True)

def inp(name, label, value=""):
    return f'<label>{label}<input name="{name}" value="{e(value)}" autocomplete="off" autocapitalize="off"></label>'

def button(action, label, hidden="", ask=False):
    confirm = ' onsubmit="return confirm(\'Точно?\')"' if ask else ""
    return f'<form method="post" action="/admin/{action}"{confirm}>{hidden}<button>{label}</button></form>'

def hid(name, value):
    return f'<input type="hidden" name="{name}" value="{e(value)}">'

def page():
    servers = q("SELECT * FROM servers ORDER BY id")
    def options(current):
        return '<label>Сервер<select name="server">' + "".join(
            f'<option value="{s["id"]}"{" selected" if s["id"] == current else ""}>{e(s["name"])}</option>' for s in servers) + "</select></label>"
    def server_form(s):
        s = s or {"id": "", "name": "", "host": "", "port": 443, "proxy": "", "payload": "", "hostkey": "", "sni": "", "wspath": "", "wshost": ""}
        return ('<form method="post" action="/admin/server">' + hid("id", s["id"]) + inp("name", "Название", s["name"])
                + inp("host", "SSH хост", s["host"]) + inp("port", "SSH порт", s["port"]) + inp("proxy", "Прокси host:port", s["proxy"])
                + inp("sni", "SNI (только для SSL/TLS: прокси и payload оставь пустыми)", s["sni"] or "")
                + inp("wspath", "VLESS: путь WebSocket (только для VLESS, например /vless)", s["wspath"] or "")
                + inp("wshost", "VLESS: Host (можно пусто)", s["wshost"] or "")
                + f'<label>Payload<textarea name="payload" rows="5">{e(s["payload"])}</textarea></label>'
                + f'<label>Отпечатки ключа (SHA256:...)<textarea name="hostkey" rows="4">{e(s["hostkey"] or "")}</textarea></label><button>Сохранить</button></form>')
    out = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Панель</title>',
           '<style>body{font:16px sans-serif;margin:16px;max-width:600px}input,textarea,select{display:block;width:100%;box-sizing:border-box;padding:8px;margin:2px 0 8px}button{padding:10px 16px;margin:4px 0}details{border:1px solid #aaa;border-radius:8px;padding:8px;margin:8px 0}</style>',
           "<h2>Новые телефоны</h2>"]
    waiting = q("SELECT * FROM pending ORDER BY seen DESC")
    if not waiting:
        out.append("<p>Пусто</p>")
    for p in waiting:
        head = f'<details><summary>ID {e(p["device"][:8])}</summary>'
        if servers:
            head += ('<form method="post" action="/admin/client">' + hid("device", p["device"]) + inp("name", "Имя клиента") + options(None)
                     + inp("login", "Логин") + inp("password", "Пароль (для VLESS: UUID)") + "<button>Добавить клиента</button></form>")
        else:
            head += "<p>Сначала добавь сервер.</p>"
        out.append(head + button("forget", "Убрать", hid("device", p["device"]), True) + "</details>")
    out.append("<h2>Клиенты</h2>")
    for c in q("SELECT * FROM clients ORDER BY name"):
        d = hid("device", c["device"])
        out.append(f'<details><summary>{e(c["name"])} (ID {e(c["device"][:8])}){" — ЗАБЛОКИРОВАН" if c["blocked"] else ""}</summary>'
                   + '<form method="post" action="/admin/client">' + d + inp("name", "Имя клиента", c["name"]) + options(c["server"])
                   + inp("login", "Логин", c["login"]) + inp("password", "Пароль (для VLESS: UUID)", c["password"]) + "<button>Сохранить</button></form>"
                   + button("block", "Разблокировать" if c["blocked"] else "Заблокировать", d)
                   + button("delete", "Удалить клиента", d, True) + "</details>")
    out.append("<h2>Серверы</h2>")
    for s in servers:
        out.append(f'<details><summary>{e(s["name"])}</summary>{server_form(s)}{button("delserver", "Удалить сервер", hid("id", s["id"]), True)}</details>')
    out.append(f'<details><summary>+ Добавить сервер</summary>{server_form(None)}</details>')
    out.append('<h2>Payload на всех серверах</h2><form method="post" action="/admin/payload" onsubmit="return confirm(\'Заменить на всех?\')"><textarea name="payload" rows="5" required></textarea><button>Сменить на всех</button></form>')
    return "".join(out)

def admin_action(action, f):
    device = f.get("device", "")
    if action == "server":
        vals = (f.get("name", ""), f.get("host", "").strip(), int(f.get("port") or 22), f.get("proxy", "").strip(), f.get("payload", "").strip(), f.get("hostkey", "").strip(), f.get("sni", "").strip(), f.get("wspath", "").strip(), f.get("wshost", "").strip())
        if f.get("id"):
            q("UPDATE servers SET name=?,host=?,port=?,proxy=?,payload=?,hostkey=?,sni=?,wspath=?,wshost=? WHERE id=?", *vals, int(f["id"]))
        else:
            q("INSERT INTO servers(name,host,port,proxy,payload,hostkey,sni,wspath,wshost) VALUES(?,?,?,?,?,?,?,?,?)", *vals)
    elif action == "client":
        q("INSERT INTO clients(device,name,server,login,password) VALUES(?,?,?,?,?) ON CONFLICT(device) DO UPDATE SET "
          "name=excluded.name,server=excluded.server,login=excluded.login,password=excluded.password",
          device, f.get("name", ""), int(f["server"]), f.get("login", "").strip(), f.get("password", ""))
        q("DELETE FROM pending WHERE device=?", device)
    elif action == "block":
        q("UPDATE clients SET blocked=1-blocked WHERE device=?", device)
    elif action == "delete":
        q("DELETE FROM clients WHERE device=?", device)
    elif action == "forget":
        q("DELETE FROM pending WHERE device=?", device)
    elif action == "delserver":
        q("DELETE FROM servers WHERE id=?", int(f["id"]))
    elif action == "payload" and f.get("payload", "").strip():
        q("UPDATE servers SET payload=? WHERE COALESCE(sni,'')='' AND COALESCE(wspath,'')=''", f["payload"].strip())

class H(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *a):
        pass

    def send(self, code, body=b"", kind="application/json", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def js(self, data, code=200):
        self.send(code, json.dumps(data).encode())

    def deny(self, message):
        self.js({"detail": json.dumps({"error": "banned", "message": message})}, 403)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if 0 <= n <= 100000 else b""

    def admin_ok(self):
        ip = self.client_address[0]
        count, since = FAILS.get(ip, (0, time.time()))
        if time.time() - since > 900:
            count, since = 0, time.time()
        if count >= 10:
            self.send(429, b"wait 15 min", "text/plain")
            return False
        given = self.headers.get("Authorization", "")
        good = "Basic " + base64.b64encode(f"admin:{ADMIN}".encode()).decode()
        if ADMIN and hmac.compare_digest(given.encode(), good.encode()):
            return True
        if given:
            FAILS[ip] = (count + 1, since)
        self.send(401, b"login required", "text/plain", [("WWW-Authenticate", 'Basic realm="panel"')])
        return False

    def client(self):
        device = (self.headers.get("X-Api-Key") or "").strip()
        if not 8 <= len(device) <= 64:
            self.deny("Неверный ID")
            return None
        rows = q("SELECT * FROM clients WHERE device=?", device)
        if rows and not rows[0]["blocked"]:
            return rows[0]
        if not rows and q("SELECT COUNT(*) n FROM pending")[0]["n"] < 200:
            q("INSERT OR IGNORE INTO pending VALUES(?,?)", device, time.time())
        self.deny("Доступ не открыт. ID " + device[:8])
        return None

    def do_GET(self):
        if self.path == "/api/v1/ping":
            return self.js({"ok": True, "serverTime": int(time.time())})
        if self.path == "/api/v1/configs":
            c = self.client()
            if not c:
                return
            rows = q("SELECT * FROM servers WHERE id=?", c["server"])
            configs = [{"id": f's{s["id"]}', "name": s["name"], "mode": ("SSH_TLS_PAYLOAD" if s["payload"] else "SSH_TLS") if s["sni"] else ("SSH_PROXY_PAYLOAD" if s["proxy"] else "SSH_PAYLOAD"),
                        "sni": s["sni"] or "",
                        "sshHost": s["host"], "sshPort": s["port"], "username": c["login"], "password": c["password"],
                        "proxy": s["proxy"], "payload": s["payload"], "hostKey": s["hostkey"] or ""} for s in rows]
            for cfg, s in zip(configs, rows):
                if s["wspath"]:
                    cfg.update(mode="VLESS_WS_TLS", vlessUuid=c["password"].strip(), wsPath=s["wspath"], wsHost=s["wshost"] or "",
                               username="", password="", proxy="", payload="", hostKey="")
            key = hashlib.sha256(f'{APP_SECRET}:{c["device"]}'.encode()).digest()
            nonce = os.urandom(12)
            return self.js({"enc": base64.b64encode(nonce + AESGCM(key).encrypt(nonce, json.dumps(configs).encode(), None)).decode()})
        if self.path in ("/admin", "/admin/"):
            if self.admin_ok():
                self.send(200, page().encode(), "text/html")
            return
        self.send(404)

    def do_POST(self):
        data = self.body()
        if self.path in ("/api/v1/register", "/api/v1/session/heartbeat"):
            c = self.client()
            if c:
                self.js({"ok": True, "label": c["name"], "timeRemaining": FOREVER, "expired": False, "banned": False})
            return
        if self.path.startswith("/admin/") and self.admin_ok():
            if self.headers.get("Origin") != "https://" + self.headers.get("Host", ""):
                return self.send(403, b"bad origin", "text/plain")
            form = {k: v[0] for k, v in parse_qs(data.decode(), keep_blank_values=True).items()}
            try:
                admin_action(self.path[7:], form)
            except (ValueError, KeyError):
                return self.send(400, "Проверь поля".encode(), "text/plain")
            return self.send(303, extra=[("Location", "/admin")])
        if not self.path.startswith("/admin/"):
            self.send(404)

class Server(ThreadingHTTPServer):
    daemon_threads = True
    def finish_request(self, request, address):
        request.settimeout(30)
        try:
            tls = self.context.wrap_socket(request, server_side=True)
        except (OSError, ssl.SSLError):
            return
        try:
            self.RequestHandlerClass(tls, address, self)
        finally:
            tls.close()

def serve():
    init()
    live = f"/etc/letsencrypt/live/{DOMAIN}"
    server = Server(("0.0.0.0", PORT), H)
    server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.context.load_cert_chain(os.environ.get("CERT", live + "/fullchain.pem"), os.environ.get("KEY", live + "/privkey.pem"))
    server.serve_forever()

def install():
    os.makedirs("/opt/panel", exist_ok=True)
    os.makedirs("/var/lib/panel", mode=0o700, exist_ok=True)
    shutil.copy(__file__, "/opt/panel/panel.py")
    if not os.path.exists("/opt/panel/env"):
        with open(os.open("/opt/panel/env", os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(f"ADMIN_PASSWORD={secrets.token_hex(8)}\nAPP_SECRET={secrets.token_hex(32)}\n")
    with open("/etc/systemd/system/panel.service", "w") as f:
        f.write("[Service]\nEnvironmentFile=/opt/panel/env\nExecStart=/usr/bin/python3 /opt/panel/panel.py\n"
                "Restart=always\nRuntimeMaxSec=1d\n[Install]\nWantedBy=multi-user.target\n")
    for cmd in (["daemon-reload"], ["enable", "panel"], ["restart", "panel"]):
        subprocess.run(["systemctl", *cmd], check=True)
    time.sleep(2)
    subprocess.run(["systemctl", "is-active", "panel"])
    print(f"\nПанель: https://{DOMAIN}/admin\nЛогин: admin")
    print(next(l for l in open("/opt/panel/env") if l.startswith("ADMIN")).strip())

if __name__ == "__main__":
    install() if sys.argv[1:] == ["install"] else serve()
