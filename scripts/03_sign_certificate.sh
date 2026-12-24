#!/usr/bin/env bash
# Usage: 03_sign_certificate.sh <issuer> <cert.json>
# Signs the certificate AND anchors its digest on the blockchain (ISSUE).
# NOANCHOR=1 skips the anchoring (used only by the attack simulation).
source "$(dirname "$0")/chain.sh"
ISSUER="${1:?issuer}"; CERT="${2:?cert}"
TMP=$(mktemp); trap 'rm -f "$TMP" "$TMP.sig" "$TMP.tx"' EXIT

canon "$CERT" | tr -d '\n' > "$TMP"                 # 1. canonical bytes
HASH=$(sha256sum "$TMP" | cut -d' ' -f1)            # 2. SHA-256 digest
openssl pkeyutl -sign -inkey "$KEYS/$ISSUER.private.pem" \
        -rawin -in "$TMP" -out "$TMP.sig"          # 3. Ed25519 signature
SIG=$(base64 -w0 "$TMP.sig")
DID=$(cat "$KEYS/$ISSUER.did")

jq --arg sig "$SIG" --arg vm "$DID#key-1" --arg h "$HASH" '.proof = {
  type: "DvcEd25519Signature", created: (now | todate),
  verificationMethod: $vm, proofPurpose: "assertionMethod",
  digestSHA256: $h, proofValue: $sig}' "$CERT" > "$CERT.tmp" \
  && mv "$CERT.tmp" "$CERT"
ok "SHA-256 digest : $HASH"
ok "signature      : ${SIG:0:40}... (${#SIG} chars base64)"
ok "signed         : $CERT"

[ "${NOANCHOR:-0}" = 1 ] && exit 0
# 4. Transaction ISSUE: the digest is written to the blockchain
jq -n --arg iss "$DID" --arg id "$(jq -r .id "$CERT")" --arg h "$HASH" \
      --arg ts "$(now)" '{type: "ISSUE", issuer: $iss, certId: $id,
      digestSHA256: $h, timestamp: $ts}' > "$TMP.tx"
sign_tx "$KEYS/$ISSUER.private.pem" "$TMP.tx" sig
read -r IDX BHASH NONCE < <(submit_tx "$TMP.tx")
ok "ISSUE anchored in block #$IDX (nonce $NONCE)"
ok "block hash     : $BHASH"
