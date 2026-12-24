#!/usr/bin/env bash
# Usage: 07_chain_explorer.sh [node] [block-number]
source "$(dirname "$0")/chain.sh"
NODE="${1:-node1}"
info "validating every block of $NODE ..."
validate_chain "$NODE" 1 || exit 1
for n in "${NODE_LIST[@]}"; do
  info "$n: height $(chain_height "$n"), head $(chain_head "$n" | cut -c1-16)..."
done
ok "$(agreeing_nodes "$NODE") of ${#NODE_LIST[@]} nodes agree on the same chain"
if [ -n "${2:-}" ]; then
  echo; info "contents of block #$2:"
  jq . "$NODES/$NODE/blocks/$(printf '%06d' "$2").json"
fi
