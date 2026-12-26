"""Opens the website (web/index.html) and passes its requests to the nodes.
It is NOT a node: it stores no blocks and no keys.
  python portal.py  ->  http://127.0.0.1:8010"""
import argparse, json, os, threading, time, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         **{"/" + n: (n, "text/javascript; charset=utf-8") for n in ("nacl-fast.min.js", "evm.js", "contract.js")}}
ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8010)
ap.add_argument("--nodes", default="http://127.0.0.1:8011,http://127.0.0.1:8012,http://127.0.0.1:8013")
ap.add_argument("--open", action="store_true")
A = ap.parse_args()
NODES = [n.rstrip("/") for n in A.nodes.split(",")]


class Problem(Exception):
    pass


def call(url, data=None):
    req = Request(url, None if data is None else json.dumps(data).encode(),
                  {"Content-Type": "application/json", "X-DVC": "1"})
    try:
        with urlopen(req, timeout=20 if data is not None else 3) as r:
            return json.load(r)
    except HTTPError as e:
        raise Problem(json.load(e).get("error", "refused"))


def every(path):                    # ask all nodes at the same time; None = offline
    def one(n):
        try:
            return call(n + path)
        except Exception:
            return None
    with ThreadPoolExecutor(len(NODES)) as ex:
        return list(ex.map(one, NODES))


def chains():                       # the website checks these chains itself
    return {"nodes": [{"url": n, "pid": s and s["pid"], "chain": c and c["chain"]}
                      for n, s, c in zip(NODES, every("/status"), every("/chain"))]}


def new(d):                         # new blockchain; the old one is kept in chain-data/old
    for _ in range(20):             # the nodes may still be starting
        ready = every("/status")
        if all(ready):
            break
        time.sleep(0.4)
    for i, s in enumerate(ready, 1):
        if s is None:
            raise Problem(f"Node {i} is not running. Open START_WEBSITE.bat again")
    for n in NODES:
        call(n + "/demo/reset", {})
    for n in NODES:
        call(n + "/genesis", d["block"])
    return {"result": "started"}


def node(d):
    i = d.get("node")
    if type(i) is not int or not 0 <= i < len(NODES):
        raise Problem("unknown node")
    return NODES[i]


def demo(d):
    path = {"edit": "/demo/edit", "cut": "/demo/cut", "sync": "/sync"}.get(d.get("action"))
    if not path:
        raise Problem("unknown action")
    return call(node(d) + path, {})


API = {"/api/new": new, "/api/demo": demo,
       "/api/tx": lambda d: call(node(d) + "/tx", {"tx": d["tx"], "difficulty": d.get("difficulty")})}


class Server(ThreadingHTTPServer):    # on Windows, refuse a port that is already in use
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, out, kind="application/json"):
        out = out if isinstance(out, bytes) else json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(out)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in FILES:
            with open(os.path.join(WEB, FILES[path][0]), "rb") as f:
                self.send(200, f.read(), FILES[path][1])
        elif path == "/api/chains":
            self.send(200, chains())
        else:
            self.send(404, {"error": "not found"})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.headers.get("X-DVC") == "1" and self.path == "/quit":
            self.send(200, {"result": "stopping"})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if self.headers.get("X-DVC") != "1" or size > 1_000_000 or self.path not in API:
            return self.send(403, {"error": "refused"})
        try:
            self.send(200, API[self.path](json.loads(self.rfile.read(size) or b"{}")))
        except Problem as e:
            self.send(400, {"error": str(e)})
        except URLError:
            self.send(400, {"error": "this node is not running"})
        except Exception as e:
            self.send(400, {"error": f"{type(e).__name__}: {e}"})


def open_port(host, port):          # take the port over from an older window of this program
    for _ in range(20):
        try:
            return Server((host, port), Handler)
        except OSError:
            try:
                call(f"http://127.0.0.1:{port}/quit", {})
            except Exception:
                pass
            time.sleep(0.5)
    raise SystemExit(f"Port {port} is used by another program. Close the old black windows and try again.")


if __name__ == "__main__":
    server = open_port("127.0.0.1", A.port)
    url = f"http://127.0.0.1:{A.port}"
    print(f"Website: {url}   (nodes: {', '.join(NODES)})", flush=True)
    if A.open:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
