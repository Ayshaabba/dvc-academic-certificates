"""The blockchain: hashes, signatures, blocks and validation (same block format
as scripts/chain.sh). The certificate rules are NOT here: they are in the smart
contract that is stored on the chain (certificates.contract).
Only the Python standard library is used."""
import base64, hashlib, json, os
from datetime import datetime, timezone
import contract

DIFFICULTY = 2                      # leading zero hex digits (a block may use 1 to 4)
ZERO = "0" * 64


def sha(data):
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def canon(obj):                     # sorted keys, no spaces (like "jq -S -c")
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- Ed25519 (RFC 8032). Simple and slow: for a prototype, not production ----
P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
SQ = pow(2, (P - 1) // 4, P)


def _add(a, b):
    A = (a[1] - a[0]) * (b[1] - b[0]) % P
    B = (a[1] + a[0]) * (b[1] + b[0]) % P
    C = 2 * a[3] * b[3] * D % P
    Z = 2 * a[2] * b[2] % P
    e, f, g, h = B - A, Z - C, Z + C, B + A
    return (e * f % P, g * h % P, f * g % P, e * h % P)


def _mul(s, p):
    q = (0, 1, 1, 0)
    while s:
        if s & 1:
            q = _add(q, p)
        p = _add(p, p)
        s >>= 1
    return q


def _x(y, sign):
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P:
        x = x * SQ % P
    if (x * x - x2) % P:
        return None
    return P - x if x & 1 != sign else x


_gy = 4 * pow(5, P - 2, P) % P
_gx = _x(_gy, 0)
G = (_gx, _gy, 1, _gx * _gy % P)


def _enc(p):
    z = pow(p[2], P - 2, P)
    x, y = p[0] * z % P, p[1] * z % P
    return (y | (x & 1) << 255).to_bytes(32, "little")


def _dec(b):
    if len(b) != 32:
        return None
    y = int.from_bytes(b, "little")
    sign, y = y >> 255, y & (1 << 255) - 1
    x = _x(y, sign)
    return None if x is None else (x, y, 1, x * y % P)


def _h(b):
    return int.from_bytes(hashlib.sha512(b).digest(), "little")


def _expand(seed):
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little") & (1 << 254) - 8 | 1 << 254
    return a, h[32:]


def public_key(seed):
    return _enc(_mul(_expand(seed)[0], G))


def sign(seed, msg):
    a, prefix = _expand(seed)
    pub = _enc(_mul(a, G))
    r = _h(prefix + msg) % L
    R = _enc(_mul(r, G))
    return R + ((r + _h(R + pub + msg) * a) % L).to_bytes(32, "little")


def verify(pub, msg, sig):
    if len(sig) != 64:
        return False
    A, R, s = _dec(pub), _dec(sig[:32]), int.from_bytes(sig[32:], "little")
    if A is None or R is None or s >= L:
        return False
    a, b = _mul(s, G), _add(R, _mul(_h(sig[:32] + pub + msg) % L, A))
    return (a[0] * b[2] - b[0] * a[2]) % P == 0 and (a[1] * b[2] - b[1] * a[2]) % P == 0


# ---- keys as PEM files, the same format OpenSSL uses -------------------------
PUB = bytes.fromhex("302a300506032b6570032100")
PRIV = bytes.fromhex("302e020100300506032b657004220420")


def _pem(kind, der):
    return f"-----BEGIN {kind} KEY-----\n{base64.b64encode(der).decode()}\n-----END {kind} KEY-----"


def _der(pem, prefix):
    der = base64.b64decode("".join(pem.strip().splitlines()[1:-1]))
    if der[:len(prefix)] != prefix or len(der) != len(prefix) + 32:
        raise ValueError("not an Ed25519 key")
    return der[len(prefix):]


def pub_pem(seed):
    return _pem("PUBLIC", PUB + public_key(seed))


def did(pem):                       # first 128 bits of SHA-256(public key)
    return "did:dvc:" + sha(PUB + _der(pem, PUB))[:32]


def load_key(path):                 # read the private key, or create it
    if os.path.exists(path):
        with open(path) as f:
            return _der(f.read(), PRIV)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    seed = os.urandom(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(_pem("PRIVATE", PRIV + seed) + "\n")
    return seed


# ---- transactions and blocks -------------------------------------------------
def body(tx):
    return canon({k: v for k, v in tx.items() if k not in ("sig", "authSig")}).encode()


def sign_tx(seed, tx, field="sig"):
    tx[field] = base64.b64encode(sign(seed, body(tx))).decode()


def good_sig(pem, tx, field="sig"):
    try:
        return verify(_der(pem, PUB), body(tx), base64.b64decode(tx[field]))
    except Exception:
        return False


def merkle(ids):
    while len(ids) > 1:
        ids = [sha(ids[i] + (ids[i + 1] if i + 1 < len(ids) else ids[i]))
               for i in range(0, len(ids), 2)]
    return ids[0] if ids else ZERO


def block_hash(b):
    return sha("|".join(str(b[k]) for k in
               ("index", "timestamp", "prevHash", "merkleRoot", "nonce", "difficulty")))


def make_block(prev, txs, difficulty=DIFFICULTY):          # proof of work (no work for the genesis block)
    b = {"index": prev["index"] + 1 if prev else 0, "timestamp": now(),
         "prevHash": prev["hash"] if prev else ZERO,
         "merkleRoot": merkle([sha(canon(t)) for t in txs]),
         "nonce": 0, "difficulty": difficulty}
    b["hash"] = block_hash(b)
    while prev and not b["hash"].startswith("0" * difficulty):
        b["nonce"] += 1
        b["hash"] = block_hash(b)
    b["transactions"] = txs
    return b


def apply_tx(tx, st):               # returns "" when the transaction is allowed
    kind, sender = tx.get("type"), tx.get("sender")
    if kind not in ("DEPLOY", "CALL"):
        return "unknown transaction type"
    if did(tx["publicKeyPem"]) != sender:
        return "sender does not match the public key"
    if not good_sig(tx["publicKeyPem"], tx):
        return kind + ": invalid signature (forged or modified)"
    tid = sha(body(tx))
    if tid in st["seen"]:
        return "this transaction was already used"
    try:
        if kind == "DEPLOY":        # store the contract on the chain
            if sender != did(st["authority"]):
                return "only the authority can deploy a smart contract"
            name, functions = contract.parse(tx["source"])
            state = contract.run(tx["source"], {}, "on deploy", sender, {}) if "on deploy" in functions else {}
            st["contracts"]["contract:" + tid[:32]] = {"name": name, "source": tx["source"], "state": state}
        else:                       # run a function of a stored contract
            c = st["contracts"].get(tx["contract"])
            if not c:
                return "there is no smart contract at this address"
            if tx["function"] == "on deploy":
                return "on deploy runs only once"
            c["state"] = contract.run(c["source"], c["state"], tx["function"], sender, tx["args"])
    except contract.Refused as e:
        return f"smart contract refused: {e}"
    st["seen"].add(tid)
    return ""


def validate(chain):                # -> (reason, state); the reason is "" when valid
    st = {"authority": "", "contracts": {}, "seen": set()}
    prev, i = ZERO, 0
    try:
        if not chain:
            return "no blocks", st
        for i, b in enumerate(chain):
            txs = b["transactions"]
            why = ""
            if b["index"] != i:
                why = "wrong index or missing block"
            elif b["prevHash"] != prev:
                why = "link broken (prevHash)"
            elif b["hash"] != block_hash(b):
                why = "hash mismatch (header)"
            elif i and not (type(b["difficulty"]) is int and 1 <= b["difficulty"] <= 4
                            and b["hash"].startswith("0" * b["difficulty"])):
                why = "proof of work missing"
            elif b["merkleRoot"] != merkle([sha(canon(t)) for t in txs]):
                why = "Merkle root mismatch (transactions modified)"
            elif i == 0:
                if len(txs) != 1 or txs[0]["type"] != "GENESIS":
                    why = "first block is not a genesis block"
                else:
                    st["authority"] = txs[0]["authorityPublicKeyPem"]
            else:
                for t in txs:
                    why = why or apply_tx(t, st)
            if why:
                return f"block {i}: {why}", st
            prev = b["hash"]
    except Exception:
        return f"block {i}: damaged data", st
    return "", st
