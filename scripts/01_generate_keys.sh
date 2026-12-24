#!/usr/bin/env bash
# Usage: 01_generate_keys.sh <issuer-name>
source "$(dirname "$0")/chain.sh"
NAME="${1:?usage: $0 <issuer-name>}"
PRIV="$KEYS/$NAME.private.pem"; PUB="$KEYS/$NAME.public.pem"
[ -e "$PRIV" ] && { fail "key for '$NAME' already exists"; exit 1; }

openssl genpkey -algorithm ED25519 -out "$PRIV" 2>/dev/null
chmod 600 "$PRIV"
openssl pkey -in "$PRIV" -pubout -out "$PUB" 2>/dev/null
DID="did:dvc:$(did_of_pem "$PUB")"      # DID = trunc128(SHA-256(public key))
echo "$DID" > "$KEYS/$NAME.did"

# Transaction REGISTER_ISSUER: signed by the issuer and approved by the authority
TX=$(mktemp); trap 'rm -f "$TX"' EXIT
jq -n --arg did "$DID" --arg name "$NAME" --arg pem "$(cat "$PUB")" \
      --arg ts "$(now)" '{type: "REGISTER_ISSUER", did: $did, name: $name,
      publicKeyPem: $pem, timestamp: $ts}' > "$TX"
sign_tx "$PRIV" "$TX" sig
sign_tx "$KEYS/authority.private.pem" "$TX" authSig
read -r IDX HASH NONCE < <(submit_tx "$TX")

ok "private key : $PRIV (mode 600)"
ok "public key  : $PUB"
ok "issuer DID  : $DID"
ok "REGISTER_ISSUER mined into block #$IDX (nonce $NONCE)"
ok "block hash  : $HASH"
