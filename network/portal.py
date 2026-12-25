"""Web portal for the university and the employer. It is NOT a node: it only
talks to the three nodes over HTTP.   python portal.py  ->  http://127.0.0.1:8010"""
import argparse, base64, json, os, threading, time, uuid, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import dvc

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8010)
ap.add_argument("--nodes", default="http://127.0.0.1:8011,http://127.0.0.1:8012,http://127.0.0.1:8013")
ap.add_argument("--data", default=os.path.join(HERE, "chain-data"))
ap.add_argument("--open", action="store_true")
A = ap.parse_args()
NODES = [n.rstrip("/") for n in A.nodes.split(",")]
NEED = len(NODES) // 2 + 1          # majority of ALL nodes, also when some are offline
KEYS = os.path.join(A.data, "keys")


class Problem(Exception):
    pass


def call(url, data=None):
    req = Request(url, None if data is None else json.dumps(data).encode(),
                  {"Content-Type": "application/json", "X-DVC": "1"})
    try:
        with urlopen(req, timeout=15 if data is not None else 3) as r:
            return json.load(r)
    except HTTPError as e:
        raise Problem(json.load(e).get("error", "refused"))


def every(path):
    def one(n):
        try:
            return call(n + path)
        except Exception:
            return None
    with ThreadPoolExecutor(len(NODES)) as ex:
        return list(ex.map(one, NODES))


def consensus():
    """Download every chain, validate it here, and look for a majority."""
    info, groups = [], {}
    for url, r in zip(NODES, every("/chain")):
        if r is None:
            info.append({"url": url, "state": "offline", "why": "no answer", "blocks": []})
            continue
        why, st = dvc.validate(r["chain"])
        n = {"url": url, "state": "empty" if not r["chain"] else "rejected" if why else "valid",
             "why": why, "blocks": [{"index": b.get("index"), "hash": str(b.get("hash"))[:12],
             "type": ", ".join(str(t.get("function") or t.get("type")) for t in b.get("transactions", []))} for b in r["chain"]]}
        info.append(n)
        if not why:
            groups.setdefault(r["chain"][-1]["hash"], []).append((n, st))
    best = max(groups.values(), key=len, default=[])
    if len(best) < NEED:
        return info, None, len(best)
    for n, _ in best:
        n["state"] = "agrees"
    return info, best[0][1], len(best)


def submit(tx):
    for n in consensus()[0]:
        if n["state"] == "agrees":
            return call(n["url"] + "/tx", tx)
    raise Problem(f"fewer than {NEED} nodes agree, so nothing can be written")


def signed(seed, tx):
    pem = dvc.pub_pem(seed)
    tx.update(sender=dvc.did(pem), publicKeyPem=pem, timestamp=dvc.now(), nonce=uuid.uuid4().hex)
    dvc.sign_tx(seed, tx)
    return tx


def the_contract(st):               # only the authority can deploy, so take the first one
    return next(iter(st["contracts"].items()), (None, None)) if st else (None, None)


def invoke(seed, function, **args):  # call a function of the smart contract
    address = the_contract(consensus()[1])[0]
    if not address:
        raise Problem("the smart contract is not available, press Start again")
    return submit(signed(seed, {"type": "CALL", "contract": address, "function": function, "args": args}))


def start():                        # genesis block, smart contract, university
    info, st, _ = consensus()
    auth = dvc.load_key(os.path.join(KEYS, "authority.private.pem"))
    if st is None:
        if any(n["state"] != "empty" for n in info):
            raise Problem("all three nodes must be running and empty to start a new network")
        g = dvc.make_block(None, [{"type": "GENESIS", "authorityPublicKeyPem": dvc.pub_pem(auth),
                                   "timestamp": dvc.now()}])
        for n in NODES:
            call(n + "/genesis", g)
        st = consensus()[1]
    if not the_contract(st)[0]:
        with open(os.path.join(HERE, "certificates.contract"), encoding="utf-8") as f:
            submit(signed(auth, {"type": "DEPLOY", "source": f.read()}))
        st = consensus()[1]
    me = university()[2]
    if not the_contract(st)[1]["state"].get(f"registered[{me}]"):
        invoke(auth, "registerUniversity", university=me, name="Fenerbahce University")
    return {"message": "The network is running, the smart contract is deployed and the university is registered."}


def university():
    seed = dvc.load_key(os.path.join(KEYS, "university.private.pem"))
    pem = dvc.pub_pem(seed)
    return seed, pem, dvc.did(pem)


def issue(d):
    f = {k: str(d.get(k, "")).strip()[:200] for k in ("name", "studentId", "degree", "gpa")}
    if not all(f.values()):
        raise Problem("Fill in all four fields.")
    seed, pem, me = university()
    cert = {"@context": ["https://www.w3.org/2018/credentials/v1"], "id": f"urn:uuid:{uuid.uuid4()}",
            "type": ["VerifiableCredential", "AcademicCertificate"], "issuer": me, "issuanceDate": dvc.now(),
            "credentialSubject": {"id": "did:dvc:student:" + dvc.sha(f["studentId"])[:24], "name": f["name"],
                                  "degree": f["degree"], "gpa": f["gpa"], "university": "Fenerbahce University"}}
    data = dvc.canon(cert)
    cert["proof"] = {"type": "DvcEd25519Signature", "created": dvc.now(), "verificationMethod": me + "#key-1",
                     "proofPurpose": "assertionMethod", "publicKeyPem": pem, "digestSHA256": dvc.sha(data),
                     "proofValue": base64.b64encode(dvc.sign(seed, data.encode())).decode()}
    r = invoke(seed, "issue", certId=cert["id"], fingerprint=dvc.sha(data))
    return {"cert": cert, "message": f"The smart contract accepted it. Anchored in block {r['index']}, mined by {r['node']}."}


def revoke(cert):
    r = invoke(university()[0], "revoke", certId=str(cert["id"]), reason="degree withdrawn")
    return {"message": f"The smart contract accepted it. Revoked in block {r['index']}, mined by {r['node']}."}


def fake(d):                        # attack: an unregistered key calls the contract
    r = invoke(os.urandom(32), "issue", certId=f"urn:uuid:{uuid.uuid4()}", fingerprint="f" * 64)
    return {"message": f"ATTACK WORKED in block {r['index']}"}


def verify(cert):
    _, st, agree = consensus()
    checks = [[f"At least {NEED} of {len(NODES)} nodes agree on a valid chain", st is not None,
               f"{agree} of {len(NODES)} agree"]]
    if st is not None:
        try:
            iss, cid, proof = cert["issuer"], cert["id"], cert["proof"]
            s = (the_contract(st)[1] or {"state": {}})["state"]
            pem = proof["publicKeyPem"] if s.get(f"registered[{iss}]") else None
            data = dvc.canon({k: v for k, v in cert.items() if k != "proof"})
            dig, sig = dvc.sha(data), False
            if pem:
                try:
                    sig = dvc.did(pem) == iss and dvc.verify(dvc._der(pem, dvc.PUB), data.encode(), base64.b64decode(proof["proofValue"]))
                except ValueError:
                    pass
            checks += [
                ["University is registered in the smart contract", bool(pem), s.get(f"registered[{iss}]", "")],
                ["Content matches its fingerprint", dig == proof["digestSHA256"], ""],
                ["University signature is valid", sig, ""],
                ["Smart contract holds the same fingerprint",
                 s.get(f"fingerprintOf[{cid}]") == dig and s.get(f"issuerOf[{cid}]") == iss, ""],
                ["Certificate is not revoked", not s.get(f"revoked[{cid}]"), s.get(f"revoked[{cid}]", "")]]
        except (KeyError, TypeError, AttributeError):
            checks.append(["File is a signed certificate", False, "fields are missing"])
    return {"genuine": all(c[1] for c in checks), "checks": checks}


def edit(d):                        # keep a majority of good copies in the demonstration
    url = node_url(d)
    good = [n["url"] for n in consensus()[0] if n["state"] == "agrees"]
    if url in good and len(good) <= NEED:
        raise Problem("Another node is already damaged or offline. Repair it first, "
                      "otherwise there is no majority left.")
    return call(url + "/demo/edit", {})


def restart(d):                     # new blockchain, new contract; the old one is kept in chain-data/old
    for n, s in zip(NODES, every("/status")):
        if s is None:
            raise Problem(f"{n} is offline. Start all three nodes first.")
    for n in NODES:
        call(n + "/demo/reset", {})
    return start()


def node_url(d):
    i = d.get("node")
    if not isinstance(i, int) or not 0 <= i < len(NODES):
        raise Problem("unknown node")
    return NODES[i]


API = {"/api/start": lambda d: start(), "/api/issue": issue, "/api/revoke": revoke, "/api/fake": fake, "/api/verify": verify,
       "/api/edit": edit, "/api/restart": restart,
       "/api/repair": lambda d: call(node_url(d) + "/sync", {})}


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
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        if self.path == "/":
            with open(os.path.join(HERE, "portal.html"), "rb") as f:
                self.send(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/api/nodes":
            info, st, agree = consensus()
            address, c = the_contract(st)
            for n, s in zip(info, every("/status")):
                n["pid"] = s["pid"] if s else None
            self.send(200, {"nodes": info, "agree": agree, "need": NEED,
                            "contract": {"address": address, **c} if c else None})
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
    print(f"Portal: {url}   (nodes: {', '.join(NODES)})", flush=True)
    for _ in range(20):             # start the network once all nodes answer
        try:
            print(start()["message"], flush=True)
            break
        except Exception as e:
            last = e
            time.sleep(0.5)
    else:
        print("Network not started yet:", last, flush=True)
    if A.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
