# The smart contract in Solidity (Ethereum)

`AcademicCertificates.sol` is the smart contract of the project. The website
deploys it on the project's own blockchain, and the three nodes run it (see
`network/README.md`). It was added on 26 December 2026, after the report was
written.

After a change, compile it again:

    npm install solc@0.8.30
    node ethereum/compile.js

The same file also runs on Ethereum. That is easy to show in Remix.

## Run it in Remix (nothing to install)

1. Open https://remix.ethereum.org and create a file `AcademicCertificates.sol`.
2. Paste the contract and compile it (compiler 0.8.20 or newer).
3. Open **Deploy & run transactions**, choose a **Remix VM** environment and press
   **Deploy**. The first account becomes the authority.
4. Under **Deployed Contracts**, call the functions:

| Step | Account | Function | Input | Result |
|---|---|---|---|---|
| 1 | second | `issue` | `CERT-1`, `abc123` | refused: not registered |
| 2 | first | `registerUniversity` | address of the second account, `Fenerbahce University` | accepted |
| 3 | second | `issue` | `CERT-1`, `abc123` | accepted |
| 4 | any | `verify` | `CERT-1`, `abc123` | GENUINE |
| 5 | any | `verify` | `CERT-1`, `abc999` | NOT GENUINE: content was changed |
| 6 | second | `revoke` | `CERT-1`, `degree withdrawn` | accepted |
| 7 | any | `verify` | `CERT-1`, `abc123` | NOT GENUINE: revoked |

`abc123` stands for the SHA-256 fingerprint of a certificate. The Remix VM is a
test blockchain inside the browser: it uses no real money.
