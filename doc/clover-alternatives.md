# Project Clover: reference repositories for each option

Mirrors the "Other ways we considered" table on https://scryptwallet.io/clover/. Links only: nothing here is vendored, and none of it is built into this branch except where stated. Licences are as shown on each repo's page and should be checked before reuse.

| Option | Status in Clover | Reference repository | Notes |
|---|---|---|---|
| **ML-DSA-44 (FIPS 204)** | **Implemented** (verified against NIST ACVP keyGen and sigVer vectors) | [pq-crystals/dilithium](https://github.com/pq-crystals/dilithium) | Official reference code for Dilithium/ML-DSA. |
| **Soqucoin design** (witness program = SHA-256 of the ML-DSA-44 key) | **Reused** (MIT) | [soqucoin/soqucoin](https://github.com/soqucoin/soqucoin) | A Scrypt merge-mined chain using ML-DSA-44. |
| **Hash-based: SLH-DSA (FIPS 205)** | Planned second key type; byte `0x01` reserved. An earlier attempt was removed because it failed NIST vectors | [pq-code-package/slhdsa-c](https://github.com/pq-code-package/slhdsa-c) | Work in progress upstream; its README says not to rely on it in production. Must pass the ACVP SLH-DSA-sigVer vectors before use. |
| **Bitcoin's SHRINCS + P-521 (P2MR, witness v2)** | Watching; not adopted | [shrincsnet/bitcoin-dev](https://github.com/shrincsnet/bitcoin-dev/tree/26-12-08-p2mr-shrincs-p521) (consensus prototype, doc: [`doc/p2mr-pqc.md`](https://github.com/shrincsnet/bitcoin-dev/blob/26-12-08-p2mr-shrincs-p521/doc/p2mr-pqc.md)); [shrincsnet/app-bitcoin-dev](https://github.com/shrincsnet/app-bitcoin-dev/tree/p2mr-prototype) (Ledger signer); [SHRINCS/shrincs-bip](https://github.com/SHRINCS/shrincs-bip) (spec, Python reference) | Test-network prototype that its own doc says is unreviewed. Stateless signature 5,777 bytes; relies on Taproot-style script, which Luckycoin lacks. |
| **FN-DSA (Falcon)** | Not planned | [pornin/c-fn-dsa](https://github.com/pornin/c-fn-dsa) | C implementation tracking the FIPS 206 draft (Unlicense). Floating-point signing is hard to make constant-time on small devices. |
| **Cross-scheme C implementations** | Reference only | [PQClean/PQClean](https://github.com/PQClean/PQClean) | Archived and read-only since Aug 2026. |
| **Hard fork with a new transaction format** | Rejected | none | Every node must upgrade at once or the chain splits. |
| **Wait** | Rejected | none | The rollout takes years, and holders need time to move coins. |

## Public examples of the other signature schemes

Clover uses **ML-DSA-44**. These are listed so readers can compare the alternatives against real code. They were found by web search and listed from each repo's own description; **we have not built, run or audited them**, and none should be treated as production-ready. Several say so themselves.

### SLH-DSA (FIPS 205)

| Language | Repository | What its page says |
|---|---|---|
| C | [pq-code-package/slhdsa-c](https://github.com/pq-code-package/slhdsa-c) | Portable C90, all 12 parameter sets; work in progress |
| C | [mkannwischer/slhdsa-c](https://github.com/mkannwischer/slhdsa-c) | Portable C, no external dependencies (an author's working copy of the above) |
| C | [jedisct1/slh-dsa.h](https://github.com/jedisct1/slh-dsa.h) | Single-file header, SLH-DSA-SHA2-128s only |
| Go | [KarpelesLab/slhdsa](https://github.com/KarpelesLab/slhdsa) | Dependency-free; says it is validated against NIST ACVP vectors |
| Go | [trailofbits/go-slh-dsa](https://github.com/trailofbits/go-slh-dsa) | FIPS 205 with fuzzing and mutation testing |
| Python | [colinxu2020/slhdsa](https://github.com/colinxu2020/slhdsa) | Pure Python |
| Python | [gmh5225/slh-dsa-py](https://github.com/gmh5225/slh-dsa-py/) | Follows the 2023 draft of FIPS 205, so check against the final standard |
| Rust (verify only) | [availproject/slh-dsa.zk](https://github.com/availproject/slh-dsa.zk) | Verification library for zkVMs, SHAKE-128s |
| Zig | [nandanito/slh-dsa-zig](https://github.com/nandanito/slh-dsa-zig) | Experimental |

**Our own attempt (removed).** Clover briefly carried the PQClean SPHINCS+ round-3.1 code (`sphincs-sha2-128s-simple`) with a FIPS 205 message prefix. It rejected all valid NIST ACVP sigVer vectors, because FIPS 205 differs from round 3.1 beyond that prefix. We removed it (commit `d05ea12`). Any SLH-DSA code must pass the ACVP vectors before it returns.

### SHRINCS (hash-based, stateful with a stateless fallback)

| Language | Repository | What its page says |
|---|---|---|
| Spec + Python | [SHRINCS/shrincs-bip](https://github.com/SHRINCS/shrincs-bip) | Draft BIP and reference code for test vectors; demonstration only |
| C++ | [BlockstreamResearch/shrincs-cpp](https://github.com/BlockstreamResearch/shrincs-cpp) | Not production-ready; no formal audit |
| Rust | [AppliedPQC/shrincs-rs](https://github.com/AppliedPQC/shrincs-rs) | Rust reference implementation of the draft BIP; not for production, unaudited |
| Rust | [XuJiandong/shrincs-rs](https://github.com/XuJiandong/shrincs-rs) | A port of the C++ implementation |
| C (hardware wallet) | [DmitriiKJ/ledger_shrincs](https://github.com/DmitriiKJ/ledger_shrincs) | Research prototype; C code for WOTS+C, XMSS, uXMSS, PORS |
| C (Ledger app) | [shrincsnet/app-bitcoin-dev, `p2mr-prototype`](https://github.com/shrincsnet/app-bitcoin-dev/tree/p2mr-prototype) | Testnet-only signer; stateless path only, 5,777-byte signatures |
| Formal verification | [remix7531/libshrincs](https://github.com/remix7531/libshrincs) | Implementation with proofs written in Rocq |
| Bitcoin script | [bitcoin-gsr/shrincs-gsr](https://github.com/bitcoin-gsr/shrincs-gsr) | Verifiers in GSR Script (tapleaf 0xc2) with cost measurements |
| Simplicity | [BlockstreamResearch/shrincs-simplicity-verifier](https://github.com/BlockstreamResearch/shrincs-simplicity-verifier) | Verifier written in Simplicity |
