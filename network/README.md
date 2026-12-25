# The three nodes and the smart contract

This folder runs each blockchain node as a **separate program** with its own
process, port and copy of the blockchain. The website (`web/index.html`) uses
them when it is opened with `START_WEBSITE.bat`. It was added on 25 December
2026, after the report was written.

## The smart contract

`certificates.contract` holds the rules: who may register a university, who may
issue a certificate and who may revoke it. The authority deploys it, so its text
is stored in block 1. For every call, each node runs the contract itself and
refuses the block if a rule fails. The language is small and made for this
project (it is not Solidity): it can only check conditions and store text.

The website has the same rules in JavaScript, so it can check the chains itself.
The Bash scripts have an older transaction format and cannot validate this chain.

## Start

- **Windows:** double-click `START_WEBSITE.bat` in the main folder. Three node
  windows and one website window open, then the page http://127.0.0.1:8010.
- **Linux:** run `bash network/start_network.sh`.

Only Python 3.8 or newer is needed, no extra packages.

## Try it

1. Complete steps 1 to 3 on the website, then press **Present and verify**.
2. Under **Smart contract**, press **Unregistered university issues**. The nodes
   run the contract and refuse it.
3. Press **Edit block on node 1**. Node 1 is rejected, the other two still agree.
   Press **Sync nodes** to repair it.
4. Close the window **Node 2**. It becomes offline, and the certificate can still
   be verified. Close **Node 3** too: one node is not a majority, so it fails.

## Several computers

Start one node on each computer and give it the addresses of the others:

    python node.py --demo --name node1 --port 8001 --host 0.0.0.0 --peers http://192.168.1.12:8001,http://192.168.1.13:8001

Then start the website with the three addresses:

    python portal.py --open --nodes http://192.168.1.11:8001,http://192.168.1.12:8001,http://192.168.1.13:8001

The firewall of each computer must allow the port. Use a trusted network only:
`--demo` also allows the attacks and a new start from other computers.

## Files

| File | Function |
|---|---|
| `dvc.py` | Hashes, Ed25519 signatures, blocks, validation |
| `certificates.contract` | The smart contract |
| `contract.py` | Runs smart contracts |
| `node.py` | One node: stores, mines, sends, receives and checks blocks |
| `portal.py` | Opens the website and passes its requests to the nodes (not a node) |
