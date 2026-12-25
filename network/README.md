# Three node programs with a smart contract

`scripts/` and `web/` simulate the three nodes inside one program. This folder
runs each node as a **separate program** with its own port, process and copy of
the blockchain. The nodes talk to each other over HTTP and check every block
themselves. It was added on 25 December 2026, after the report was written.

## The smart contract

`certificates.contract` holds the rules: who may register a university, who may
issue a certificate and who may revoke it. The authority deploys it, so its text
is stored in block 1. For every call, each node runs the contract itself and
refuses the block if a rule fails. The language is small and made for this
project (it is not Solidity): it can only check conditions and store text.

The block format is the same as in `scripts/`, but the transactions are
different (DEPLOY and CALL), so the Bash scripts cannot validate this chain.

## Start

- **Windows:** double-click `START_NETWORK.bat`. Three node windows and one
  portal window open, then the page http://127.0.0.1:8010.
- **Linux:** run `bash start_network.sh`.

Only Python 3.8 or newer is needed, no extra packages.

## Try it

1. Press **Create, sign and anchor**, then **Check certificate**.
2. Close the window **Node 2**. The page shows it as offline, and the other two
   nodes still agree, so the certificate can still be checked.
3. Close **Node 3** too. One node is not a majority, so the check fails. Start
   the network again before the next step.
4. Press **Fake university tries to issue**. The smart contract refuses it.
5. Press **Edit its last block** on one node. It is rejected. Press **Repair from
   the others** to fix it. **Start again** makes a new blockchain at any time.
6. Close one node, add a certificate, and start that node again. It copies the missing blocks by itself.

## Several computers

Start one node on each computer and give it the addresses of the others:

    python node.py --name node1 --port 8001 --host 0.0.0.0 --peers http://192.168.1.12:8001,http://192.168.1.13:8001

Then start the portal with the three addresses:

    python portal.py --nodes http://192.168.1.11:8001,http://192.168.1.12:8001,http://192.168.1.13:8001

The firewall of each computer must allow the port. Use a trusted network only.

## Files

| File | Function |
|---|---|
| `dvc.py` | Hashes, Ed25519 signatures, blocks, validation |
| `certificates.contract` | The smart contract |
| `contract.py` | Runs smart contracts |
| `node.py` | One node: stores, mines, sends, receives and checks blocks |
| `portal.py`, `portal.html` | Page for the university and the employer (not a node) |

## Limits

With the start files, all nodes run on one computer. The traffic is not
encrypted, the mining is easy, and the portal keeps both the authority key and
the university key, which would be separated in a real system.
