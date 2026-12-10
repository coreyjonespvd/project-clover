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
