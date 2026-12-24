#!/usr/bin/env bash
# Usage: 09_benchmark.sh [N]  time to sign+anchor at difficulty 1,2,3; verify
source "$(dirname "$0")/chain.sh"
N="${1:-5}"; D="$(dirname "$0")"; ORIG="$NODES"; W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT; export DVC_NODES="$W/nodes"; NODES="$W/nodes"
t() { date +%s.%N; }
issue_one() {   # <file>: create, sign and anchor one new certificate
  "$D/02_create_certificate.sh" fbu "Test Student" 1 "BSc" 3.0 "$1" >/dev/null
  "$D/03_sign_certificate.sh" fbu "$1"
}
for d in 1 2 3; do
  rm -rf "$W/nodes"; cp -r "$ORIG" "$W/nodes"; export DIFFICULTY=$d
  tot=0; t0=$(t)
  for i in $(seq "$N"); do
    LASTCERT="$W/c$d$i.json"; out=$(issue_one "$LASTCERT")
    a=$(grep -o 'nonce [0-9]*' <<< "$out" | cut -d' ' -f2)
    tot=$((tot + a))
  done
  t1=$(t)
  awk -v d="$d" -v a="$t0" -v b="$t1" -v n="$N" -v s="$tot" 'BEGIN{
    printf "difficulty=%d  sign+anchor=%.0f ms  avg nonce attempts=%.0f\n",
           d, (b-a)/n*1000, s/n}'
  if [ "$d" = 2 ]; then
    H=$(chain_height node1); c=$(t)
    for _ in $(seq 10); do
      "$D/04_verify_certificate.sh" "$LASTCERT" >/dev/null
    done
    e=$(t); v=$(t); validate_chain node1 >/dev/null; w=$(t)
    awk -v h="$H" -v a="$c" -v b="$e" -v x="$v" -v y="$w" 'BEGIN{
      printf "verify (chain of %d blocks, 3 nodes): %.0f ms\n", h, (b-a)/10*1000
      printf "chain validation alone (%d blocks): %.0f ms\n", h, (y-x)*1000}'
    printf 'block file: %s bytes (1 transaction)\n' \
      "$(stat -c%s "$(ls "$W"/nodes/node1/blocks/*.json | tail -1)")"
  fi
done
