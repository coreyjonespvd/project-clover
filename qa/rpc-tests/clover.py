#!/usr/bin/env python3
# Copyright (c) 2026 The Luckycoin Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Clover: quantum-safe (ML-DSA-44) addresses, end to end on regtest.

Nodes 0 and 1 run the Clover rules (segwit + CSV at height 300, witness version 2 at 400).
Node 2 enforces segwit but not Clover: it stands in for a node that has not upgraded for
phase 2, and relays and mines anything that is valid under the old rules.

Checks:
  * heights and status are reported by getcloverinfo and getblockchaininfo
  * before activation, payments to Clover addresses are refused by relay policy
  * after activation, a Clover output is created, then spent with an ML-DSA-44 signature
  * spends with a bad signature, another key, a bad sighash byte or a bad key type are refused
  * a block holding an invalid Clover spend, mined by the old-rules node, is rejected by
    upgraded nodes; the old node then follows the upgraded chain (soft-fork behaviour)
  * a block with a Clover spend is mined through the merged-mining RPC (getauxblock)
"""

import binascii
import hashlib
import time
from decimal import Decimal

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import *
from test_framework.authproxy import JSONRPCException

SEGWIT_HEIGHT = 300
CLOVER_HEIGHT = 400

# Script verification flags of node 2: the standard set without the two "discourage upgradable"
# flags, so it accepts any witness version 2 spend as unencumbered, like a non-upgraded node.
OLD_NODE_FLAGS = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 6) | (1 << 8) | (1 << 9) | \
                 (1 << 10) | (1 << 11) | (1 << 13) | (1 << 14) | (1 << 15)

SIG_ITEM = 2421   # ML-DSA-44 signature + sighash byte
KEY_ITEM = 1313   # key type byte + ML-DSA-44 public key


def dsha(b):
    return hashlib.sha256(hashlib.sha256(b).digest()).digest()


def scrypt_pow(header):
    return hashlib.scrypt(header, salt=header, n=1024, r=1, p=1, dklen=32)


def compute_auxpow(block_hash_hex, target_hex):
    """Build a minimal merged-mining proof for the block: a parent coinbase that commits to the
    block hash, in a parent header whose scrypt hash meets the target."""
    coinbase = b"\xfa\xbe" + b"mm" + binascii.unhexlify(block_hash_hex) + b"\x01\x00\x00\x00" + b"\x00" * 4
    vin = b"\x01" + b"\x00" * 32 + b"\xff" * 4 + bytes([len(coinbase)]) + coinbase + b"\xff" * 4
    tx = b"\x01\x00\x00\x00" + vin + b"\x00" + b"\x00" * 4
    target = int(target_hex, 16)
    nonce = 0
    while True:
        header = b"\x01\x00\x00\x00" + b"\x00" * 32 + dsha(tx) + b"\x00" * 4 + b"\x00" * 4 + nonce.to_bytes(4, "little")
        if int.from_bytes(scrypt_pow(header), "little") <= target:
            break
        nonce += 1
    parent_hash = dsha(header)
    auxpow = tx + parent_hash + b"\x00" + b"\x00" * 4 + b"\x00" + b"\x00" * 4 + header
    return binascii.hexlify(auxpow).decode()


def patch_from_end(tx_hex, offset_from_end, new_byte):
    """Replace one byte, counted from the end of a serialized transaction."""
    raw = bytearray(binascii.unhexlify(tx_hex))
    raw[len(raw) - offset_from_end] = new_byte
    return binascii.hexlify(raw).decode()


class CloverTest(BitcoinTestFramework):

    def __init__(self):
        super().__init__()
        self.setup_clean_chain = True
        self.num_nodes = 3

    def setup_network(self):
        common = ["-whitelist=127.0.0.1", "-debug=0"]
        upgraded = common + ["-acceptnonstdtxn=0"]   # apply mainnet relay policy
        self.nodes = start_nodes(3, self.options.tmpdir, [
            upgraded,
            upgraded,
            common + ["-cloverheight=100000000", "-acceptnonstdtxn=1", "-promiscuousmempoolflags=%d" % OLD_NODE_FLAGS],
        ])
        connect_nodes_bi(self.nodes, 0, 1)
        connect_nodes_bi(self.nodes, 0, 2)
        connect_nodes_bi(self.nodes, 1, 2)
        self.is_network_split = False
        self.sync_all()

    def mine_to(self, node, height):
        while node.getblockcount() < height:
            node.generate(min(50, height - node.getblockcount()))
        sync_blocks(self.nodes)

    def fund_clover(self, address, amount):
        """Pay `amount` from node 0's wallet to a Clover address; returns (txid, vout)."""
        node = self.nodes[0]
        raw = node.createrawtransaction([], {address: amount})
        funded = node.fundrawtransaction(raw)
        signed = node.signrawtransaction(funded["hex"])
        assert signed["complete"]
        txid = node.sendrawtransaction(signed["hex"])
        program = node.decodecloveraddress(address)["scriptPubKey"]
        vout = [o["n"] for o in node.decoderawtransaction(signed["hex"])["vout"] if o["scriptPubKey"]["hex"] == program][0]
        return txid, vout

    def clover_spend(self, key, txid, vout, amount, fee=Decimal("0.02"), node=None):
        node = node or self.nodes[0]
        dest = node.getnewaddress()
        raw = node.createrawtransaction([{"txid": txid, "vout": vout}], {dest: amount - fee})
        res = node.cloversignrawtransaction(raw, [{"txid": txid, "vout": vout, "amount": amount,
                                                   "publickey": key["publickey"], "secretkey": key["secretkey"]}])
        assert_equal(res["signed"], 1)
        return res["hex"]

    def assert_rejected(self, node, tx_hex, fragment):
        try:
            node.sendrawtransaction(tx_hex)
        except JSONRPCException as e:
            assert fragment in e.error["message"], "expected '%s' in '%s'" % (fragment, e.error["message"])
            return
        raise AssertionError("transaction was accepted, expected rejection containing '%s'" % fragment)

    def run_test(self):
        n0, n1, n2 = self.nodes

        print("Status before activation")
        info = n0.getcloverinfo()
        assert_equal(info["segwit_height"], SEGWIT_HEIGHT)
        assert_equal(info["clover_height"], CLOVER_HEIGHT)
        assert_equal(info["address_prefix"], "rlky1z")
        assert not info["segwit_active"] and not info["clover_active"]
        assert_equal(n0.getblockchaininfo()["clover"]["clover_height"], CLOVER_HEIGHT)
        assert_equal(n2.getcloverinfo()["clover_height"], 100000000)

        key = n0.clovergetnewkey()
        assert key["address"].startswith("rlky1z")
        assert_equal(len(key["publickey"]), 1312 * 2)
        dec = n0.decodecloveraddress(key["address"])
        assert dec["isvalid"] and dec["program"] == key["program"]
        assert not n0.decodecloveraddress("rlky1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq")["isvalid"]

        self.mine_to(n0, 200)
        print("Height 200: paying a Clover address is non-standard before Clover is enforced")
        raw = n0.createrawtransaction([], {key["address"]: 1})
        signed = n0.signrawtransaction(n0.fundrawtransaction(raw)["hex"])["hex"]
        self.assert_rejected(n0, signed, "scriptpubkey")

        self.mine_to(n0, SEGWIT_HEIGHT - 1)
        assert n0.getcloverinfo()["segwit_active"]           # enforced in the next block (300)
        assert not n0.getcloverinfo()["clover_active"]
        self.mine_to(n0, SEGWIT_HEIGHT + 5)
        print("Phase 1 (segwit + CSV) active at %d" % SEGWIT_HEIGHT)
        gbt = n0.getblocktemplate({"rules": ["segwit"]})
        assert "!segwit" in gbt["rules"] and "csv" in gbt["rules"]
        assert "default_witness_commitment" in gbt
        assert_raises_jsonrpc(-8, "Support for 'segwit' rule requires explicit client support", n0.getblocktemplate)
        self.assert_rejected(n0, signed, "scriptpubkey")     # still refused: Clover not yet enforced

        self.mine_to(n0, CLOVER_HEIGHT - 1)
        assert n0.getcloverinfo()["clover_active"]
        assert not n2.getcloverinfo()["clover_active"]
        print("Phase 2 (Clover) active at %d" % CLOVER_HEIGHT)

        # --- create and spend a Clover output -----------------------------------------------------------------
        amount = Decimal("10")
        txid, vout = self.fund_clover(key["address"], amount)
        n0.generate(1)
        sync_blocks(self.nodes)
        utxo = n0.gettxout(txid, vout)
        assert_equal(utxo["scriptPubKey"]["type"], "witness_v2_clover")
        assert_equal(utxo["scriptPubKey"]["addresses"], [key["address"]])
        assert_equal(utxo["value"], amount)

        spend = self.clover_spend(key, txid, vout, amount)
        d = n0.decoderawtransaction(spend)
        assert_equal(len(d["vin"][0]["txinwitness"]), 2)
        assert_equal(len(d["vin"][0]["txinwitness"][0]), SIG_ITEM * 2)
        assert_equal(len(d["vin"][0]["txinwitness"][1]), KEY_ITEM * 2)
        print("Clover spend: %d bytes, %d vbytes (1 input, 1 output)" % (d["size"], d["vsize"]))

        # invalid variants (witness of the only input ends just before the 4-byte locktime)
        sig_end = 4 + KEY_ITEM + 3                           # 3 = varint length of the key item
        bad_sig = patch_from_end(spend, sig_end + 200, int(spend[-2 * (sig_end + 200):][:2], 16) ^ 0x01)
        self.assert_rejected(n0, bad_sig, "Clover ML-DSA-44 signature verification failed")
        bad_hashtype = patch_from_end(spend, sig_end + 1, 0x02)
        self.assert_rejected(n0, bad_hashtype, "Signature hash type missing or not understood")
        bad_keytype = patch_from_end(spend, 4 + KEY_ITEM, 0x01)
        self.assert_rejected(n0, bad_keytype, "Clover public key must be")
        other = n0.clovergetnewkey()
        wrong_key = self.clover_spend(other, txid, vout, amount)
        self.assert_rejected(n0, wrong_key, "Witness program hash mismatch")

        # a valid spend is accepted, relayed and mined
        spend_id = n0.sendrawtransaction(spend)
        sync_mempools([n0, n1])
        assert spend_id in n1.getrawmempool()
        n0.generate(1)
        sync_blocks(self.nodes)
        assert n1.gettxout(txid, vout) is None
        assert_equal(n1.getrawtransaction(spend_id, 1)["confirmations"], 1)
        print("Valid Clover spend mined and accepted by all nodes")

        # --- soft-fork behaviour: an invalid Clover spend mined by the old-rules node --------------------------
        txid2, vout2 = self.fund_clover(key["address"], amount)
        n0.generate(1)
        sync_blocks(self.nodes)
        thief = self.clover_spend(other, txid2, vout2, amount, node=n2)   # wrong key: invalid under Clover
        self.assert_rejected(n0, thief, "Witness program hash mismatch")
        thief_id = n2.sendrawtransaction(thief)                           # old rules: unencumbered, accepted
        tip_before = n0.getbestblockhash()
        bad_block = n2.generate(1)[0]
        time.sleep(3)
        assert_equal(n0.getbestblockhash(), tip_before)
        assert_equal(n1.getbestblockhash(), tip_before)
        assert_equal(n2.getbestblockhash(), bad_block)
        tips = {t["hash"]: t["status"] for t in n0.getchaintips()}
        assert tips.get(bad_block) in ("invalid", "headers-only"), tips.get(bad_block)
        print("Upgraded nodes rejected the old node's block with an invalid Clover spend")
        n0.generate(2)
        sync_blocks(self.nodes)
        assert_equal(n2.getbestblockhash(), n0.getbestblockhash())
        assert thief_id not in n2.getrawmempool() or n2.getblockcount() == n0.getblockcount()
        assert n0.gettxout(txid2, vout2) is not None                     # the coins were never stolen
        print("Old-rules node re-organised onto the upgraded chain")

        # --- merged mining: a Clover spend mined through getauxblock -------------------------------------------
        spend2 = self.clover_spend(key, txid2, vout2, amount)
        spend2_id = n0.sendrawtransaction(spend2)
        auxblock = n0.getauxblock()
        target = "".join(reversed([auxblock["target"][i:i + 2] for i in range(0, len(auxblock["target"]), 2)]))
        assert n0.getauxblock(auxblock["hash"], compute_auxpow(auxblock["hash"], target))
        sync_blocks(self.nodes)
        block = n1.getblock(n1.getbestblockhash())
        assert spend2_id in block["tx"]
        assert "auxpow" in block or block["version"] & 0x100
        print("Clover spend mined through the merged-mining RPC (getauxblock)")


if __name__ == '__main__':
    CloverTest().main()
