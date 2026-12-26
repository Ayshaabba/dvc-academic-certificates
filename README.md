# Blockchain-based Decentralized Verifiable Credentials for Academic Certificates

Graduation project - Fenerbahce University, Department of Computer Engineering.
A shell-script prototype that **creates keys, issues, signs and verifies academic
certificates on a blockchain** and **detects tampering** (Ed25519, SHA-256,
Merkle trees, proof of work, three nodes with majority consensus).

## Requirements
`bash`, `openssl` (>= 3.0), `jq`, `coreutils` (sha256sum, base64).

## Quick start
```bash
git clone https://github.com/Ayshaabba/dvc-academic-certificates.git
cd dvc-academic-certificates
./run_demo.sh            # about two minutes (includes proof-of-work benchmark)
```

## Scripts
| Script | Purpose |
|---|---|
| `scripts/chain.sh` | The blockchain: blocks, Merkle root, PoW, validation, consensus |
| `scripts/00_init_chain.sh` | Authority key, three nodes, genesis block |
| `scripts/01_generate_keys.sh <issuer>` | Ed25519 keys + DID, REGISTER_ISSUER block |
| `scripts/02_create_certificate.sh ...` | Unsigned JSON certificate |
| `scripts/03_sign_certificate.sh <issuer> <cert>` | Sign, then anchor digest (ISSUE block) |
| `scripts/04_verify_certificate.sh <cert>` | Ledger, consensus, issuer, digest, signature, anchor, revocation |
| `scripts/05_tamper_test.sh <cert>` | Nine attacks on certificate and ledger |
| `scripts/06_revoke_certificate.sh ...` | REVOKE transaction |
| `scripts/07_chain_explorer.sh [node] [block]` | Validate and print the chain |
| `scripts/08_sync_nodes.sh` | Every node adopts the longest valid chain |
| `scripts/09_benchmark.sh [N]` | Proof-of-work cost and verification time |

## Security notes
`keys/` and `nodes/` are git-ignored: **never commit a private key.** The network
of the scripts is simulated on one computer (three node folders, gossip = file copy) and the PoW
difficulty is low. Educational prototype - not for production use.

## Web demonstration

On Windows, double-click `START_WEBSITE.bat`: the website opens and uses three
separate node programs (Python 3.8 or newer). Opened directly, `web/index.html`
simulates the three nodes inside the page. The website adds a student wallet with selective disclosure and ten verification checks. See Section 4.13 of the report.

## Smart contract and three node programs

The rules for registering, issuing and revoking are in a Solidity smart contract,
`ethereum/AcademicCertificates.sol`. The website deploys its bytecode in block 1 of
the project's own blockchain (not the Ethereum network), and every node runs it in a
small Ethereum Virtual Machine, `network/evm.py`, before it accepts a block. The
nodes are separate programs that talk over HTTP. Added on 25 and 26 December 2026,
after the report was written. See `network/README.md` and `ethereum/README.md`.

## Screenshots

### Web page

Taken before the smart contract was added.

| Front page | Genuine certificate |
|---|---|
| ![Front page](docs/screenshots/web_front_page.png) | ![Genuine](docs/screenshots/web_genuine.png) |

| Certificate used by the wrong person | Node 1 rejected, nodes 2 and 3 agree |
|---|---|
| ![Not genuine](docs/screenshots/web_not_genuine.png) | ![Node 1 rejected](docs/screenshots/web_node1_rejected.png) |

### Main code

**Mining a block**
![Mining a block](docs/screenshots/code_mine_block.png)

**Checking a transaction**
![Checking a transaction](docs/screenshots/code_check_transaction.png)

**Validating the blockchain**
![Validating the blockchain](docs/screenshots/code_validate_chain.png)

**Signing a certificate**
![Signing a certificate](docs/screenshots/code_sign_certificate.png)

**Verifying a certificate**
![Verifying a certificate](docs/screenshots/code_verify_certificate.png)

**Tamper test**
![Tamper test](docs/screenshots/code_tamper_test.png)
