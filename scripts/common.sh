#!/usr/bin/env bash
# Shared helpers for the Blockchain-based Verifiable Credential (DVC) demo
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEYS="$ROOT/keys"; CERTS="$ROOT/certs"
mkdir -p "$KEYS" "$CERTS"
ok()   { printf '[ OK ] %s\n' "$*"; }
fail() { printf '[FAIL] %s\n' "$*"; }
info() { printf '[INFO] %s\n' "$*"; }
# Canonical form of the credential body (sorted keys, compact, no proof) so
# that the signer and the verifier hash exactly the same bytes.
canon() { jq -S -c 'del(.proof)' "$1"; }
