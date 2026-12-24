#!/usr/bin/env bash
# Usage: 05_tamper_test.sh <signed-cert.json>
# Part 1: attacks on the certificate.  Part 2: attacks on the blockchain.
# Attacks on the ledger are carried out on a private copy of the nodes.
source "$(dirname "$0")/chain.sh"
CERT="${1:?cert}"; D="$(dirname "$0")"; ORIG="$NODES"
W=$(mktemp -d); trap 'rm -rf "$W"; rm -f "$KEYS"/attacker.*' EXIT; PASS=1
export DVC_NODES="$W/nodes"; NODES="$W/nodes"; cp -r "$ORIG" "$W/nodes"
fresh() { rm -rf "$W/nodes"; cp -r "$ORIG" "$W/nodes"; }
run() {  # $1 = attack name, $2 = file presented to the verifier
  echo; echo "--- Attack: $1"
  if "$D/04_verify_certificate.sh" "$2"; then
    echo ">>> ATTACK SUCCEEDED (BAD)"; PASS=0
  else echo ">>> attack detected (GOOD)"; fi
}
ISS=$(jq -r .issuer "$CERT")
echo "=== PART 1: attacks on the certificate ==="
jq '.credentialSubject.gpa = "4.00"' "$CERT" > "$W/a.json"
run "A  GPA changed 3.45 -> 4.00" "$W/a.json"
jq '.credentialSubject.name = "Mallory Forger"' "$CERT" > "$W/b.json"
run "B  Student name replaced" "$W/b.json"
jq '.proof.proofValue |= (.[0:20] + (if .[20:21] == "A" then "B" else "A" end) + .[21:])' "$CERT" > "$W/c.json"
run "C  One signature character flipped" "$W/c.json"

# D: attacker key pair that was never registered on the blockchain
openssl genpkey -algorithm ED25519 -out "$KEYS/attacker.private.pem" 2>/dev/null
FP=$(openssl pkey -in "$KEYS/attacker.private.pem" -pubout -outform DER \
     2>/dev/null | sha256sum | cut -c1-32)
echo "did:dvc:$FP" > "$KEYS/attacker.did"
jq --arg d "did:dvc:$FP" 'del(.proof) | .issuer = $d' "$W/a.json" > "$W/d.json"
NOANCHOR=1 "$D/03_sign_certificate.sh" attacker "$W/d.json" >/dev/null
run "D  Re-signed with an attacker key (not on the blockchain)" "$W/d.json"

# E: insider signs with the REAL issuer key but never anchors on the blockchain
jq --arg i "urn:uuid:$(cat /proc/sys/kernel/random/uuid)" \
   'del(.proof) | .id = $i | .credentialSubject.gpa = "4.00"' "$CERT" > "$W/e.json"
for f in "$KEYS"/*.did; do                 # find the key name of the real issuer
  [ "$(cat "$f")" = "$ISS" ] && INSIDER=$(basename "$f" .did)
done
NOANCHOR=1 "$D/03_sign_certificate.sh" "$INSIDER" "$W/e.json" >/dev/null
run "E  Valid signature, but never anchored on the blockchain" "$W/e.json"

echo; echo "=== PART 2: attacks on the blockchain ledger (node1) ==="
LAST=$(ls "$W"/nodes/node1/blocks/*.json | tail -1)
edit() { jq '.transactions[0].digestSHA256 = "deadbeef"' "$LAST" > "$LAST.n" \
         && mv "$LAST.n" "$LAST"; }
edit
run "F  Transaction edited inside the last block of node1" "$CERT"

fresh; edit
remine_block "$LAST"
run "G  Block edited AND re-mined (valid hash and proof of work)" "$CERT"

fresh; APUB=$(openssl pkey -in "$KEYS/attacker.private.pem" -pubout 2>/dev/null)
jq -n --arg d "did:dvc:$FP" --arg t "$(now)" --arg p "$APUB" \
  '{type: "REGISTER_ISSUER", did: $d, name: "attacker", publicKeyPem: $p,
    timestamp: $t}' > "$W/r1.json"
sign_tx "$KEYS/attacker.private.pem" "$W/r1.json" sig      # no authority approval
jq -s '.' "$W/r1.json" > "$W/r.json"
( NODE_LIST=(node1); mine_block node1 "$W/r.json" >/dev/null )   # not gossiped
run "H  Attacker mines a block that registers its own key" "$W/d.json"

fresh; rm -f "$(ls "$W"/nodes/node1/blocks/*.json | tail -1)"
run "I  Last block deleted on node1 (valid but shorter chain)" "$CERT"

echo; echo "=== PART 3: recovery by consensus ==="
"$D/08_sync_nodes.sh"
echo; echo "--- Check: J  Genuine certificate after synchronisation"
"$D/04_verify_certificate.sh" "$CERT" || PASS=0
echo; [ "$PASS" = 1 ] && { ok "all attacks rejected"; exit 0; }
fail "some attack succeeded"; exit 1
