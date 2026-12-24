#!/usr/bin/env bash
# Usage: 04_verify_certificate.sh <cert.json>   (exit 0 = genuine, 1 = not)
# NODE=nodeN selects the blockchain node that is asked (default node1).
source "$(dirname "$0")/chain.sh"
CERT="${1:?cert}"; NODE="${NODE:-node1}"
jq -e '.proof.proofValue and .issuer and .id' "$CERT" >/dev/null 2>&1 \
  || { fail "no proof / issuer / id field"; exit 1; }
TMP=$(mktemp); trap 'rm -f "$TMP" "$TMP.sig" "$TMP.pub"' EXIT

# 1) The ledger itself must be a valid blockchain
validate_chain "$NODE" || { fail "ledger on $NODE is corrupted"; exit 1; }
ok "ledger: $NODE is a valid chain of $(chain_height "$NODE") blocks"
# 2) A majority of the nodes must agree on the head of the chain
AG=$(agreeing_nodes "$NODE")
HEAD=$(chain_head "$NODE" | cut -c1-12)
info "consensus: $AG of ${#NODE_LIST[@]} nodes agree with $NODE (head $HEAD...)"
[ "$AG" -ge 2 ] || { fail "$NODE disagrees with the majority"; exit 1; }

# 3) Resolve the issuer DID on the blockchain
ISS=$(jq -r .issuer "$CERT"); CID=$(jq -r .id "$CERT")
PEM=$(find_issuer_pem "$NODE" "$ISS")
[ -n "$PEM" ] || { fail "issuer $ISS is not registered on the blockchain"; exit 1; }
printf '%s\n' "$PEM" > "$TMP.pub"
ok "issuer found on blockchain: $ISS"
CALC=$(did_of_pem "$TMP.pub")
[ "did:dvc:$CALC" = "$ISS" ] \
  || { fail "DID does not match registered key"; exit 1; }

# 4) Integrity: recompute the digest of the canonical content
canon "$CERT" | tr -d '\n' > "$TMP"
NOW=$(sha256sum "$TMP" | cut -d' ' -f1); WAS=$(jq -r .proof.digestSHA256 "$CERT")
info "stored digest    : $WAS"
info "recomputed digest: $NOW"
GOOD=1
if [ "$NOW" = "$WAS" ]; then ok "integrity: content unchanged"
else fail "integrity: content was MODIFIED"; GOOD=0; fi
# 5) Authenticity: verify the Ed25519 signature
jq -r .proof.proofValue "$CERT" | base64 -d > "$TMP.sig"
if openssl pkeyutl -verify -pubin -inkey "$TMP.pub" -rawin -in "$TMP" \
        -sigfile "$TMP.sig" >/dev/null 2>&1; then ok "signature: valid"
else fail "signature: INVALID"; GOOD=0; fi
# 6) Anchor: the digest must have been written to the blockchain by the issuer
read -r ADIG AISS <<< "$(find_issue "$NODE" "$CID")"
if [ -z "${ADIG:-}" ]; then
  fail "anchor: certificate is NOT recorded on the blockchain"; GOOD=0
elif [ "$ADIG" != "$NOW" ] || [ "$AISS" != "$ISS" ]; then
  fail "anchor: blockchain holds a different digest"; GOOD=0
else ok "anchor: digest found on blockchain (issued by $ISS)"; fi
# 7) Revocation status
REV=$(find_revoke "$NODE" "$CID")
if [ -n "$REV" ]; then fail "revocation: certificate was REVOKED ($REV)"; GOOD=0
else ok "revocation: not revoked"; fi

[ "$GOOD" = 1 ] && { ok "RESULT: certificate is GENUINE"; exit 0; }
fail "RESULT: certificate is NOT genuine"; exit 1
