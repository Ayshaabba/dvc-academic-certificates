#!/usr/bin/env bash
# A minimal permissioned blockchain in Bash: blocks linked by SHA-256, Merkle
# root, proof of work, signed transactions, three nodes, majority consensus.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
NODES="${DVC_NODES:-$ROOT/nodes}"
NODE_LIST=(node1 node2 node3)
DIFFICULTY="${DIFFICULTY:-2}"             # number of leading zero hex digits
ZERO=$(printf '%064d' 0)
now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
sha() { local h; h=$(sha256sum); printf '%s' "${h%% *}"; }
zeros() { printf '%*s' "$1" '' | tr ' ' 0; }
did_of_pem() { openssl pkey -pubin -in "$1" -outform DER 2>/dev/null \
               | sha256sum | cut -c1-32; }

# ---- Merkle root of a list of transaction ids -----------------------------
merkle() {
  local -a lvl=("$@") nxt; local i a b
  [ "${#lvl[@]}" -eq 0 ] && { printf '%s' "$ZERO"; return; }
  while [ "${#lvl[@]}" -gt 1 ]; do
    nxt=()
    for ((i = 0; i < ${#lvl[@]}; i += 2)); do
      a=${lvl[i]}; b=${lvl[i+1]:-${lvl[i]}}
      nxt+=("$(printf '%s%s' "$a" "$b" | sha)")
    done
    lvl=("${nxt[@]}")
  done
  printf '%s' "${lvl[0]}"
}
block_hash() { printf '%s|%s|%s|%s|%s|%s' "$@" | sha; }  # idx ts prev mr n diff

# ---- signed transactions ----------------------------------------------------
sign_tx() {   # <private-key> <tx.json> <field: sig|authSig>
  local t; t=$(mktemp)
  jq -S -c 'del(.sig, .authSig)' "$2" | tr -d '\n' > "$t"
  openssl pkeyutl -sign -inkey "$1" -rawin -in "$t" -out "$t.s"
  jq --arg s "$(base64 -w0 "$t.s")" ".$3 = \$s" "$2" > "$2.n" && mv "$2.n" "$2"
  rm -f "$t" "$t.s"
}
verify_sig() {   # <public-key.pem> <tx.json> <field>
  local t rc=1; t=$(mktemp)
  jq -S -c 'del(.sig, .authSig)' "$2" | tr -d '\n' > "$t"
  jq -r ".$3 // \"\"" "$2" | base64 -d > "$t.s" 2>/dev/null || true
  openssl pkeyutl -verify -pubin -inkey "$1" -rawin -in "$t" \
          -sigfile "$t.s" >/dev/null 2>&1 && rc=0
  rm -f "$t" "$t.s"; return $rc
}

# ---- block creation and mining ---------------------------------------------
write_block() {  # node idx ts prev merkle nonce diff hash txs.json
  jq -n --argjson i "$2" --arg ts "$3" --arg p "$4" --arg m "$5" \
        --argjson n "$6" --argjson d "$7" --arg h "$8" --slurpfile t "$9" '{
    index: $i, timestamp: $ts, prevHash: $p, merkleRoot: $m, nonce: $n,
    difficulty: $d, hash: $h, transactions: $t[0]}' \
    > "$NODES/$1/blocks/$(printf '%06d' "$2").json"
}
tx_ids() { jq -S -c '.[]' "$1" | while IFS= read -r t; do
             printf '%s' "$t" | sha; echo; done; }
mine_block() {   # <node> <txs-array.json>  -> prints: index hash nonce
  local node="$1" txs="$2" last idx prev ts mr n=0 h pre p
  last=$(ls "$NODES/$node"/blocks/*.json | tail -1)
  idx=$(( $(jq .index "$last") + 1 )); prev=$(jq -r .hash "$last"); ts=$(now)
  mapfile -t ids < <(tx_ids "$txs"); mr=$(merkle "${ids[@]}")
  pre=$(zeros "$DIFFICULTY")
  while :; do                                   # proof of work
    h=$(printf '%s|%s|%s|%s|%s|%s' "$idx" "$ts" "$prev" "$mr" "$n" "$DIFFICULTY" \
        | sha256sum); h=${h%% *}
    [[ $h == $pre* ]] && break; n=$((n + 1))
  done
  write_block "$node" "$idx" "$ts" "$prev" "$mr" "$n" "$DIFFICULTY" "$h" "$txs"
  for p in "${NODE_LIST[@]}"; do               # gossip the new block to peers
    [ "$p" = "$node" ] && continue
    mkdir -p "$NODES/$p/blocks"
    cp "$NODES/$node/blocks/$(printf '%06d' "$idx").json" "$NODES/$p/blocks/"
  done
  echo "$idx $h $n"
}
submit_tx() {   # <signed-tx.json>  -> mined into a new block by the miner node
  local t; t=$(mktemp); jq -s '.' "$1" > "$t"
  mine_block "${MINER:-node1}" "$t"; rm -f "$t"
}

# ---- genesis block (contains the public key of the registry authority) -----
init_chain() {   # <authority-public-key.pem>
  local node f t; t=$(mktemp)
  for node in "${NODE_LIST[@]}"; do
    rm -rf "$NODES/$node"; mkdir -p "$NODES/$node/blocks"
  done
  jq -n --arg pem "$(cat "$1")" '[{type: "GENESIS", authorityPublicKeyPem: $pem,
        note: "Fenerbahce University credential ledger"}]' > "$t"
  local mr; mr=$(merkle "$(jq -S -c '.[0]' "$t" | tr -d '\n' | sha)")
  local h; h=$(block_hash 0 2026-01-01T00:00:00Z "$ZERO" "$mr" 0 0)
  for node in "${NODE_LIST[@]}"; do
    write_block "$node" 0 2026-01-01T00:00:00Z "$ZERO" "$mr" 0 0 "$h" "$t"
  done
  rm -f "$t"; echo "$h"
}

# ---- read-only queries on one node -------------------------------------------
chain_txs() { cat "$NODES/$1"/blocks/*.json | jq -c '.transactions[]'; }
chain_height() { ls "$NODES/$1"/blocks/*.json | wc -l; }
chain_head() { jq -r .hash "$(ls "$NODES/$1"/blocks/*.json | tail -1)"; }
authority_pem() { jq -r '.transactions[0].authorityPublicKeyPem' \
                  "$NODES/$1/blocks/000000.json"; }

# ---- full validation of a chain ---------------------------------------------
check_tx() {   # <tx.json> <tmpdir> <issued-array-name>  -> 0 ok, 1 invalid
  local tx="$1" tmp="$2" ty did pem
  ty=$(jq -r .type "$tx")
  case "$ty" in
    GENESIS) ;;
    REGISTER_ISSUER)
      did=$(jq -r .did "$tx"); jq -r .publicKeyPem "$tx" > "$tmp/pk.pem"
      [ "did:dvc:$(did_of_pem "$tmp/pk.pem")" = "$did" ] \
        || { WHY="DID does not match its public key"; return 1; }
      verify_sig "$tmp/pk.pem" "$tx" sig \
        || { WHY="REGISTER_ISSUER: invalid issuer signature"; return 1; }
      verify_sig "$tmp/auth.pem" "$tx" authSig \
        || { WHY="REGISTER_ISSUER: no authority approval"; return 1; }
      cp "$tmp/pk.pem" "$tmp/$(printf '%s' "$did" | sha).pem" ;;
    ISSUE|REVOKE)
      did=$(jq -r .issuer "$tx"); pem="$tmp/$(printf '%s' "$did" | sha).pem"
      [ -f "$pem" ] || { WHY="$ty by an issuer that is not registered"; return 1; }
      verify_sig "$pem" "$tx" sig \
        || { WHY="$ty: invalid issuer signature (forged or modified)"; return 1; }
      if [ "$ty" = ISSUE ]; then echo "$did" > "$tmp/i.$(jq -r .certId "$tx" | sha)"
      else [ "$(cat "$tmp/i.$(jq -r .certId "$tx" | sha)" 2>/dev/null)" = "$did" ] \
        || { WHY="REVOKE: certificate was not issued by this issuer"; return 1; }
      fi ;;
    *) WHY="unknown transaction type"; return 1 ;;
  esac
}
validate_chain() {   # <node> [verbose=0]  -> 0 valid, 1 invalid
  local node="$1" v="${2:-0}" prev="$ZERO" exp=0 f idx calc pre tmp ntx k mr
  tmp=$(mktemp -d); pre=$(zeros "$DIFFICULTY"); WHY=""
  authority_pem "$node" > "$tmp/auth.pem"
  for f in "$NODES/$node"/blocks/*.json; do
    idx=$(jq .index "$f")
    calc=$(block_hash "$idx" "$(jq -r .timestamp "$f")" "$prev" \
           "$(jq -r .merkleRoot "$f")" "$(jq .nonce "$f")" "$(jq .difficulty "$f")")
    mapfile -t ids < <(jq -S -c '.transactions' "$f" | tx_ids /dev/stdin)
    mr=$(merkle "${ids[@]}")
    if   [ "$idx" != "$exp" ]; then WHY="wrong index or missing block"
    elif [ "$(jq -r .prevHash "$f")" != "$prev" ]; then WHY="link broken (prevHash)"
    elif [ "$calc" != "$(jq -r .hash "$f")" ]; then WHY="hash mismatch (header)"
    elif [ "$idx" -gt 0 ] && [[ $calc != $pre* ]]; then WHY="proof of work missing"
    elif [ "$mr" != "$(jq -r .merkleRoot "$f")" ]; then
      WHY="Merkle root mismatch (transactions modified)"
    fi
    ntx=$(jq '.transactions | length' "$f")
    for ((k = 0; k < ntx; k++)); do
      [ -n "$WHY" ] && break
      jq ".transactions[$k]" "$f" > "$tmp/tx.json"
      check_tx "$tmp/tx.json" "$tmp" || true
    done
    [ -z "$WHY" ] || { fail "block $idx: $WHY"; rm -rf "$tmp"; return 1; }
    [ "$v" = 1 ] && ok "block $idx  hash ${calc:0:16}...  nonce $(jq .nonce "$f")  tx $ntx"
    prev=$calc; exp=$((exp + 1))
  done
  rm -rf "$tmp"; return 0
}

# ---- lookups (always on a validated chain) ---------------------------------
find_issuer_pem() {   # <node> <did> -> public key PEM (first registration wins)
  chain_txs "$1" | jq -r --arg d "$2" 'first(select(.type == "REGISTER_ISSUER"
    and .did == $d) | .publicKeyPem) // empty'
}
find_issue() {        # <node> <certId> -> "digest issuer"
  chain_txs "$1" | jq -r --arg c "$2" 'first(select(.type == "ISSUE"
    and .certId == $c) | "\(.digestSHA256) \(.issuer)") // empty'
}
find_revoke() {       # <node> <certId> -> reason (empty if not revoked)
  chain_txs "$1" | jq -r --arg c "$2" 'first(select(.type == "REVOKE"
    and .certId == $c) | .reason) // empty'
}

# ---- consensus: majority of nodes must report the same head ------------------
agreeing_nodes() {    # <node> -> number of nodes with the same height and head
  local n c=0 ref; ref="$(chain_height "$1") $(chain_head "$1")"
  for n in "${NODE_LIST[@]}"; do
    [ -d "$NODES/$n/blocks" ] || continue
    [ "$(chain_height "$n") $(chain_head "$n")" = "$ref" ] && c=$((c + 1))
  done
  echo "$c"
}

# ---- attack-simulation helper: recompute Merkle root, PoW and hash in place ---
remine_block() {   # <block-file>
  local f="$1" idx ts prev mr n=0 h pre
  idx=$(jq .index "$f"); ts=$(jq -r .timestamp "$f"); prev=$(jq -r .prevHash "$f")
  mapfile -t ids < <(jq -S -c '.transactions' "$f" | tx_ids /dev/stdin)
  mr=$(merkle "${ids[@]}"); pre=$(zeros "$DIFFICULTY")
  while :; do
    h=$(block_hash "$idx" "$ts" "$prev" "$mr" "$n" "$DIFFICULTY")
    [[ $h == $pre* ]] && break; n=$((n + 1))
  done
  jq --arg m "$mr" --argjson n "$n" --arg h "$h" \
     '.merkleRoot = $m | .nonce = $n | .hash = $h' "$f" > "$f.n" && mv "$f.n" "$f"
}
