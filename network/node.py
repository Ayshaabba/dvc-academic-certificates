"""One blockchain node: a separate program with its own copy of the chain.

  python node.py --name node1 --port 8011 --peers http://127.0.0.1:8012,http://127.0.0.1:8013

To use several computers add "--host 0.0.0.0" and put their addresses in --peers.
"""
import argparse, json, os, shutil, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
import dvc

ap = argparse.ArgumentParser()
ap.add_argument("--name", required=True)
ap.add_argument("--port", type=int, required=True)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--peers", default="")
ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "chain-data"))
ap.add_argument("--demo", action="store_true", help="allow the demonstration attacks and 'start again'")
A = ap.parse_args()
PEERS = [p.rstrip("/") for p in A.peers.split(",") if p]
DIR = os.path.join(A.data, A.name, "blocks")
ID_FILE = os.path.join(A.data, A.name, "network-id")   # genesis hash this node trusts
os.makedirs(DIR, exist_ok=True)
LOCK = threading.RLock()
CACHE = {}
PAUSE = [0]                         # after the "cut" attack, wait before copying the block back


def log(*a):
    print(time.strftime("%H:%M:%S"), f"[{A.name}]", *a, flush=True)


def call(url, data=None, timeout=4):
    req = Request(url, None if data is None else json.dumps(data).encode(),
                  {"Content-Type": "application/json", "X-DVC": "1"})
    with urlopen(req, timeout=timeout) as r:
        return json.load(r)


def ask_all(path, data=None):       # ask every peer at the same time
    def one(p):
        try:
            return p, call(p + path, data)
        except Exception:
            return p, None          # peer is offline
    if not PEERS:
        return []
    with ThreadPoolExecutor(len(PEERS)) as ex:
        return list(ex.map(one, PEERS))


# ---- this node's own copy on disk --------------------------------------------
def network_id():
    try:
        with open(ID_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def load():
    chain = []
    for name in sorted(n for n in os.listdir(DIR) if n.endswith(".json")):
        try:
            with open(os.path.join(DIR, name), encoding="utf-8") as f:
                chain.append(json.load(f))
        except (OSError, ValueError):
            chain.append({})
    return chain


def write(b):
    path = os.path.join(DIR, f"{b['index']:06d}.json")
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(b, f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def store(chain):                   # replace the whole copy
    for name in os.listdir(DIR):
        if name.endswith(".json") and int(name[:6]) >= len(chain):
            os.remove(os.path.join(DIR, name))
    for b in chain:
        write(b)
    with open(ID_FILE, "w") as f:
        f.write(chain[0]["hash"])


def check(chain):                   # validate, remembering earlier results
    key = dvc.sha(json.dumps(chain))
    if key not in CACHE:
        if len(CACHE) > 200:
            CACHE.clear()
        why = dvc.validate(chain)[0]
        if not why and network_id() and chain[0]["hash"] != network_id():
            why = "block 0: a different network"
        CACHE[key] = why
    return CACHE[key]


def status():
    with LOCK:
        chain = load()
        why = check(chain)
        return {"name": A.name, "port": A.port, "pid": os.getpid(), "height": len(chain),
                "head": chain[-1].get("hash", "") if chain else "", "valid": not why, "why": why}


# ---- talking to the other nodes ----------------------------------------------
def sync(repair=False):
    """Adopt the longest valid chain of the peers (equal length: smaller hash)."""
    offers = [(p, r["chain"]) for p, r in ask_all("/chain") if r and r.get("chain")]
    with LOCK:
        mine = load()
        broken = bool(check(mine))
        if broken and mine and not repair:
            return "my chain is damaged"
        good = [(p, c) for p, c in offers if not check(c)]
        if not good:
            return "no valid chain found"
        peer, best = min(good, key=lambda x: (-len(x[1]), x[1][-1]["hash"]))
        if broken or (-len(best), best[-1]["hash"]) < (-len(mine), mine[-1]["hash"]):
            store(best)
            log(f"copied the valid chain of {len(best)} blocks from {peer}")
            return "updated"
        return "already up to date"


def follow():                       # catch up after being offline
    while True:
        time.sleep(3)
        try:
            if time.time() < PAUSE[0]:
                continue
            me = status()
            if me["height"] and not me["valid"]:
                continue            # damaged: wait for a repair request
            for _, s in ask_all("/status"):
                if s and s["valid"] and (-s["height"], s["head"]) < (-me["height"], me["head"]):
                    sync()
                    break
        except Exception as e:
            log("sync problem:", e)


def new_tx(tx, difficulty):         # check a transaction, mine it, send the block
    with LOCK:
        chain = load()
        why = check(chain)
        if why:
            return 409, {"error": why}
        b = dvc.make_block(chain[-1], [tx], difficulty if difficulty in (1, 2, 3, 4) else dvc.DIFFICULTY)
        why = dvc.validate(chain + [b])[0]
        if why:
            log("REFUSED transaction:", why)
            return 400, {"error": why}
        write(b)
    log(f"mined block {b['index']} ({tx['type']} {tx.get('function', '')}), nonce {b['nonce']}, sending it to {len(PEERS)} peers")
    for peer, r in ask_all("/block", b):
        log("  ", peer, "->", "offline" if r is None else r.get("result"))
    return 200, {"index": b["index"], "hash": b["hash"], "nonce": b["nonce"], "node": A.name}


def new_block(b):                   # a block from another node: check it myself
    with LOCK:
        chain = load()
        if chain and chain[-1].get("hash") == b.get("hash"):
            return 200, {"result": "already have it"}
        if check(chain):
            return 200, {"result": "rejected, my own chain is damaged"}
        why = dvc.validate(chain + [b])[0]
        if not why:
            write(b)
            log(f"received block {b['index']}, checked it, accepted")
            return 200, {"result": "accepted"}
    log("received a block that does not fit:", why)
    return 200, {"result": "rejected: " + why}


def genesis(b):                     # only an empty node accepts a genesis block
    with LOCK:
        if load() or network_id():
            return 409, {"error": "this node already belongs to a network"}
        why = dvc.validate([b])[0]
        if why:
            return 400, {"error": why}
        store([b])
    log("joined the network", b["hash"][:16])
    return 200, {"result": "accepted"}


def edit_last():                    # the attack used in the demonstration
    with LOCK:
        chain = load()
        if not chain:
            return 409, {"error": "no blocks"}
        t = chain[-1]["transactions"][0]
        if t.get("args", {}).get("fingerprint"):
            t["args"]["fingerprint"] = "f" * 64
        else:
            t["timestamp"] = "2000-01-01T00:00:00Z"
        write(chain[-1])
    log("ATTACK: my last block was edited on disk")
    return 200, {"result": "edited"}


def cut_last():                     # the second attack: this node loses its last block
    with LOCK:
        chain = load()
        if len(chain) < 2:
            return 409, {"error": "no block to lose"}
        os.remove(os.path.join(DIR, f"{len(chain) - 1:06d}.json"))
        PAUSE[0] = time.time() + 10
    log("ATTACK: my last block was deleted")
    return 200, {"result": "cut"}


def reset():                        # start again: the old copy is moved, not deleted
    with LOCK:
        home = os.path.join(A.data, A.name)
        if load() or network_id():
            old = os.path.join(A.data, "old", f"{A.name}-{time.time_ns()}")
            os.makedirs(old)
            for name in ("blocks", "network-id"):
                if os.path.exists(os.path.join(home, name)):
                    shutil.move(os.path.join(home, name), old)
        os.makedirs(DIR, exist_ok=True)
        CACHE.clear()
    log("empty again, waiting for a new network")
    return 200, {"result": "empty"}


class Server(ThreadingHTTPServer):    # on Windows, refuse a port that is already in use
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        out = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        if self.path == "/status":
            self.reply(200, status())
        elif self.path == "/chain":
            with LOCK:
                chain = load()
            self.reply(200, {"chain": chain})
        else:
            self.reply(404, {"error": "use /status or /chain"})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.headers.get("X-DVC") != "1" or size > 2_000_000:
            return self.reply(403, {"error": "refused"})
        try:
            data = json.loads(self.rfile.read(size) or b"{}")
            if self.path == "/tx":
                res = new_tx(data["tx"], data.get("difficulty"))
            elif self.path == "/block":
                res = new_block(data)
            elif self.path == "/genesis":
                res = genesis(data)
            elif self.path == "/sync":
                res = 200, {"result": sync(repair=True)}
            elif self.path == "/demo/edit" and A.demo:
                res = edit_last()
            elif self.path == "/demo/cut" and A.demo:
                res = cut_last()
            elif self.path == "/demo/reset" and A.demo:
                res = reset()
            elif self.path == "/quit" and A.demo and self.client_address[0] == "127.0.0.1":
                self.reply(200, {"result": "stopping"})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            else:
                res = 404, {"error": "unknown request"}
        except Exception as e:
            res = 400, {"error": f"bad request: {e}"}
        self.reply(*res)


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
    server = open_port(A.host, A.port)
    log(f"running on http://{A.host}:{A.port} (process {os.getpid()}), peers: {', '.join(PEERS) or 'none'}")
    threading.Thread(target=follow, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("stopped")
