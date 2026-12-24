#!/usr/bin/env bash
# One-shot demonstration of the blockchain-based certificate life cycle
cd "$(dirname "$0")"; chmod +x scripts/*.sh
rm -rf keys/* certs/* nodes; S=scripts; C=certs/ayse.json
step() { echo; echo "===== STEP $1 ====="; }
step "1: initialise the blockchain"; $S/00_init_chain.sh
step "2: create keys, register issuer"; $S/01_generate_keys.sh fbu
step "3: create certificate"
$S/02_create_certificate.sh fbu "Ayse Yilmaz" 20210001 \
    "BSc Computer Engineering" 3.45 $C
step "4: sign and anchor on blockchain"; $S/03_sign_certificate.sh fbu $C
step "5: verify certificate"; $S/04_verify_certificate.sh $C
step "6: tamper tests"; $S/05_tamper_test.sh $C
step "7: revoke certificate"
$S/06_revoke_certificate.sh fbu $C "degree withdrawn by the senate"
$S/04_verify_certificate.sh $C || true
step "8: blockchain explorer"; $S/07_chain_explorer.sh node1 2
step "9: benchmark (5 runs per difficulty)"; $S/09_benchmark.sh 5
