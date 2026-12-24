#!/usr/bin/env bash
# Usage: 00_init_chain.sh   -> creates the registry authority key and 3 nodes
source "$(dirname "$0")/chain.sh"
AUTH="$KEYS/authority"
if [ ! -e "$AUTH.private.pem" ]; then
  openssl genpkey -algorithm ED25519 -out "$AUTH.private.pem" 2>/dev/null
  chmod 600 "$AUTH.private.pem"
  openssl pkey -in "$AUTH.private.pem" -pubout -out "$AUTH.public.pem" 2>/dev/null
fi
GEN=$(init_chain "$AUTH.public.pem")
ok "registry authority key : $AUTH.private.pem (mode 600)"
ok "nodes created          : ${NODE_LIST[*]}"
ok "proof-of-work difficulty: $DIFFICULTY leading zero hex digits"
ok "genesis block hash     : $GEN"
