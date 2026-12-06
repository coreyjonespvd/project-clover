# Project Clover: quantum-safe addresses for Luckycoin (regtest branch)

This branch of Luckycoin Core 5.0.1 implements the Project Clover proposal
(<https://scryptwallet.io/clover/>) on **regtest only**. Mainnet and testnet behaviour is
unchanged: no activation height is set for them, so this binary follows today's rules there.

**Status: research.** Nothing here has had outside review. Do not use it to hold real coins.

## What it adds

Clover activates in two phases, by block height. Luckycoin cannot use BIP9 miner signaling:
the merged-mining chain ID `0x2013` fills the top bits of every block version, so the
version-bits marker can never appear.

| Phase | Regtest height | Rules |
|---|---|---|
| 1 | 300 (`-segwitheight`) | Segregated witness (BIP141/143/147) and CheckSequenceVerify (BIP68/112/113). This code already ships in Luckycoin Core 5.0.1, where it is disabled. |
| 2 | 400 (`-cloverheight`) | Witness version 2 outputs are spent only with an ML-DSA-44 (FIPS 204) signature. |

### Output

`OP_2 <32 bytes>`: the program is SHA-256 of a 1,312-byte ML-DSA-44 public key. Addresses are
bech32m (BIP350) with prefix `lky` (mainnet), `tlky` (testnet) or `rlky` (regtest), so they
start `lky1z`, `tlky1z` or `rlky1z`.

### Spend

The witness has exactly two items:

1. a 2,420-byte ML-DSA-44 signature followed by the sighash byte `0x01` (SIGHASH_ALL; other
   values are reserved);
2. the key type byte `0x00` followed by the 1,312-byte public key, whose SHA-256 must equal the program.

Key type `0x00` is ML-DSA-44. Key type `0x01` is reserved for a second, hash-based signature (SLH-DSA, FIPS 205) that may be added later; today any other key type fails the spend. An earlier SLH-DSA attempt was taken out because the code it used did not pass NIST's FIPS 205 test vectors.

The signed message is the 32-byte BIP143 digest, with the output script as script code and
Luckycoin's chain ID in front (the `CHAINSIG_VERSION_REVIVAL` replay protection), signed in
FIPS 204 pure mode with an empty context. The witness layout matches Soqucoin's version 1
spends, so Soqucoin signing code needs only the version, prefix and digest changed.

Only native outputs are covered. A version 2 program wrapped in P2SH stays unencumbered, as
Taproot does for version 1, and relay policy refuses it. Each Clover input counts as one
signature operation. Before phase 2, paying a Clover address is non-standard, because such
coins would be unprotected.

## Build and test

```
./autogen.sh
./configure --with-incompatible-bdb --without-gui
make -j"$(nproc)"
cd qa/rpc-tests
LUCKYCOIND=$PWD/../../src/luckycoind python3 clover.py
```

`clover.py` runs three nodes and checks:

- activation status;
- the relay policy before activation;
- a Clover output created and then spent;
- four invalid spends refused: bad signature, wrong key, bad sighash byte and bad key type;
- a block with an invalid Clover spend, mined by a node without the Clover rules, rejected by
  upgraded nodes, with the old node then reorganizing onto the upgraded chain;
- a Clover spend mined through the merged-mining RPC (`getauxblock`).

It needs Python 3.6 or later; no extra modules.

## Wallet

The wallet derives its Clover keys from the HD seed it already has, so nothing new needs backing up:
a wallet backup covers them, and an encrypted wallet protects them (unlock it to create an address or
to spend). Only the derivation index of each address is stored. Key `n` is ML-DSA-44 key generation
(FIPS 204) run on the first 32 bytes of `HMAC-SHA512("Project Clover ML-DSA-44 v1", hdseed || n)`,
with `n` as 4 big-endian bytes. The wallet needs to be an HD wallet, which is the default.

| RPC | What it does |
|---|---|
| `getnewcloveraddress` | Returns the next unused Clover address. |
| `listcloveraddresses` | Lists the wallet's Clover addresses, their index and balance. |
| `sendtoaddress` | Accepts a Clover address as the destination. Clover coins are signed automatically when spent. |
| `migratetoclover [address] [maxinputs]` | Moves ordinary coins to a Clover address of the wallet (a new one by default) in one transaction, taking the fee from the amount. |
| `restorecloveraddresses count` | Registers the first `count` addresses of the seed. Use it after restoring from a seed or an old backup, then restart with `-rescan`. |

`listunspent` shows the Clover address of each Clover coin. `sendmany`, `getnewaddress` and the
address book do not know about Clover addresses yet.

```
luckycoin-cli -regtest getnewcloveraddress
luckycoin-cli -regtest migratetoclover          # move everything spendable to a new Clover address
luckycoin-cli -regtest sendtoaddress <any address> 5
```

`qa/rpc-tests/clover_wallet.py` covers this end to end, including recovery from a backup taken before
any Clover address existed.

## Try it by hand

```
luckycoind -regtest -daemon
luckycoin-cli -regtest generate 450
luckycoin-cli -regtest getcloverinfo
luckycoin-cli -regtest clovergetnewkey                 # returns address, publickey, secretkey
luckycoin-cli -regtest createrawtransaction '[]' '{"rlky1z...": 10}'
luckycoin-cli -regtest fundrawtransaction <hex>
luckycoin-cli -regtest signrawtransaction <hex>
luckycoin-cli -regtest sendrawtransaction <hex>
# spend it
luckycoin-cli -regtest createrawtransaction '[{"txid":"...","vout":0}]' '{"<address>": 9.98}'
luckycoin-cli -regtest cloversignrawtransaction <hex> '[{"txid":"...","vout":0,"amount":10,"publickey":"...","secretkey":"..."}]'
luckycoin-cli -regtest sendrawtransaction <hex>
```

`clovergetnewkey` and `cloversignrawtransaction` refuse to run outside regtest: they handle
secret keys in plain hex.

## Measured

A Clover spend with one input and one output is 3,828 bytes, or 1,021 virtual bytes.

## Other regtest changes

These are needed for testing and do not touch mainnet or testnet:

- Regtest mines at minimum difficulty (`powLimit` `0x7fff…`). Before this change each block
  needed about a million scrypt hashes.
- Regtest signs with the chain-ID digest from block 0, matching `signrawtransaction`.
  Before this change, raw-signed transactions failed below height 276,500.
- `generate`, `getblocktemplate`, `createauxblock` and `getauxblock` include witness
  transactions once segwit is enforced. In 5.0.1 they never did.

## Files

- `src/script/interpreter.*`: version 2 verification (`SCRIPT_VERIFY_CLOVER`) and `CloverSignatureHash`.
- `src/validation.*`: height activation (`IsWitnessEnabled`, `IsCSVEnabled`, `IsCloverEnabled`).
- `src/clover.*`: bech32m and address helpers.
- `src/rpc/clover.cpp`: `getcloverinfo`, `decodecloveraddress`, `clovergetnewkey` and
  `cloversignrawtransaction`.
- `src/wallet/wallet.cpp` (end of file) and `src/wallet/rpcwallet.cpp`: key derivation, signing and the wallet RPCs above.
- `src/crypto/dilithium/`: ML-DSA-44 reference implementation (pq-crystals, CC0-1.0 or
  Apache-2.0), as vendored by Soqucoin (<https://github.com/soqucoin/soqucoin>, MIT). See
  `src/crypto/dilithium/LICENSE`.
- `qa/rpc-tests/clover.py`, `qa/rpc-tests/clover_wallet.py`: end-to-end tests.
