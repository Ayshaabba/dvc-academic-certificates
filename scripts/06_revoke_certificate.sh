#!/usr/bin/env bash
# Usage: 06_revoke_certificate.sh <issuer> <cert.json> "<reason>"
source "$(dirname "$0")/chain.sh"
ISSUER="${1:?issuer}"; CERT="${2:?cert}"; REASON="${3:?reason}"
TX=$(mktemp); trap 'rm -f "$TX"' EXIT
jq -n --arg iss "$(cat "$KEYS/$ISSUER.did")" --arg id "$(jq -r .id "$CERT")" \
      --arg r "$REASON" --arg ts "$(now)" '{type: "REVOKE", issuer: $iss,
      certId: $id, reason: $r, timestamp: $ts}' > "$TX"
sign_tx "$KEYS/$ISSUER.private.pem" "$TX" sig
read -r IDX HASH NONCE < <(submit_tx "$TX")
ok "REVOKE for $(jq -r .id "$CERT") mined into block #$IDX (nonce $NONCE)"
