#!/usr/bin/env bash
# Usage: 08_sync_nodes.sh   -> every node adopts the longest VALID chain
source "$(dirname "$0")/chain.sh"
BEST=""; BLEN=0
for n in "${NODE_LIST[@]}"; do
  if validate_chain "$n" >/dev/null 2>&1; then
    L=$(chain_height "$n"); ok "$n holds a valid chain of $L blocks"
    [ "$L" -gt "$BLEN" ] && { BEST=$n; BLEN=$L; }
  else fail "$n holds an INVALID chain"; fi
done
[ -n "$BEST" ] || { fail "no valid chain found"; exit 1; }
REF="$(chain_height "$BEST") $(chain_head "$BEST")"
for n in "${NODE_LIST[@]}"; do
  MINE="$(chain_height "$n" 2>/dev/null) $(chain_head "$n" 2>/dev/null)" || true
  if [ "$n" != "$BEST" ] && [ "$MINE" != "$REF" ]; then
    rm -rf "$NODES/$n/blocks"; mkdir -p "$NODES/$n"
    cp -r "$NODES/$BEST/blocks" "$NODES/$n/blocks"
    info "$n replaced by the longest valid chain from $BEST"
  fi
done
ok "all nodes agree: $(agreeing_nodes "$BEST") of ${#NODE_LIST[@]}"
