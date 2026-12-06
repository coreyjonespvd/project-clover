#!/usr/bin/env python3
# Copyright (c) 2026 The Luckycoin Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Project Clover: SLH-DSA-SHA2-128s (FIPS 205) as a second key type, on regtest.

  * getnewcloveraddress "slhdsa128s" gives a normal-looking Clover address; listcloveraddresses names its type
  * the wallet receives, then spends it with a two-item witness (7,856-byte signature + type 0x01 and a 32-byte key)
  * a transaction can spend ML-DSA-44 and SLH-DSA coins together
  * a flipped bit in the signature is rejected
  * restorecloveraddresses with type "slhdsa128s" brings the keys back from the HD seed
"""

import os
import shutil
from decimal import Decimal

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import *
from test_framework.authproxy import JSONRPCException


class CloverSlhTest(BitcoinTestFramework):

    def __init__(self):
        super().__init__()
        self.setup_clean_chain = True
        self.num_nodes = 3

    def setup_network(self):
        args = ["-whitelist=127.0.0.1", "-debug=0", "-acceptnonstdtxn=0"]
        self.nodes = [start_node(0, self.options.tmpdir, args), start_node(1, self.options.tmpdir, args)]
        connect_nodes_bi(self.nodes, 0, 1)
        self.is_network_split = False

    def gen(self, node, n):
        while n > 0:
            step = min(50, n)
            node.generate(step)
            n -= step

    def clover_coins(self, node):
        return [u for u in node.listunspent(1) if u["scriptPubKey"].startswith("5220") and len(u["scriptPubKey"]) == 68]

    def run_test(self):
        n0, n1 = self.nodes[0], self.nodes[1]
        n0.backupwallet("wallet-before-slh.dat")
        backup = os.path.join(self.options.tmpdir, "node0", "regtest", "backups", "wallet-before-slh.dat")
        self.gen(n0, 450)
        self.sync_all()

        ml = n0.getnewcloveraddress()
        slh = n0.getnewcloveraddress("slhdsa128s")
        assert slh.startswith("rlky1z") and slh != ml
        types = {e["address"]: e["type"] for e in n0.listcloveraddresses()}
        assert_equal(types[ml], "mldsa44")
        assert_equal(types[slh], "slhdsa128s")
        try:
            n0.getnewcloveraddress("nonsense")
            raise AssertionError("bad type accepted")
        except JSONRPCException as e:
            assert "type must be" in e.error["message"], e.error["message"]

        # Receive at both types
        n0.sendtoaddress(slh, 10)
        n0.sendtoaddress(ml, 10)
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        coins = {u["address"]: u for u in self.clover_coins(n0)}
        assert coins[slh]["spendable"] and coins[ml]["spendable"]

        # Spend the SLH coin alone to an ordinary address (move the ML-DSA coin away first so only SLH is left)
        self.gen(n1, 100)
        self.sync_all()
        res = n0.migratetoclover(slh, 1000, None)       # all ordinary coins to the SLH address
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        dest = n1.getnewaddress()
        txid = n0.sendtoaddress(dest, 12)
        tx = n0.getrawtransaction(txid, 1)
        sizes = set()
        for vin in tx["vin"]:
            w = vin["txinwitness"]
            assert_equal(len(w), 2)
            sizes.add((len(w[0]) // 2, len(w[1]) // 2))
        assert (7857, 33) in sizes, sizes          # SLH-DSA signature + sighash byte, type + 32-byte key
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        assert_equal(n1.getreceivedbyaddress(dest), Decimal("12"))

        # A bit flipped in an SLH signature is rejected
        coin = [u for u in self.clover_coins(n0) if u["address"] == slh][0]
        rawtx = n0.createrawtransaction([{"txid": coin["txid"], "vout": coin["vout"]}], {n1.getnewaddress(): coin["amount"] - Decimal("0.01")})
        signed = n0.signrawtransaction(rawtx)
        assert signed["complete"], signed
        tx = n0.decoderawtransaction(signed["hex"])
        sig = tx["vin"][0]["txinwitness"][0]
        assert_equal(len(sig), 2 * 7857)
        bad = sig[:100] + ("0" if sig[100] != "0" else "1") + sig[101:]
        assert signed["hex"].count(sig) == 1
        try:
            n1.sendrawtransaction(signed["hex"].replace(sig, bad))
            raise AssertionError("forged SLH signature accepted")
        except JSONRPCException as e:
            assert "script" in e.error["message"].lower() or "verify" in e.error["message"].lower(), e.error["message"]
        # ... while the genuine one is accepted
        n1.sendrawtransaction(signed["hex"])
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()

        # Both key types in one transaction
        ml2 = n0.getnewcloveraddress()
        slh2 = n0.getnewcloveraddress("slhdsa128s")
        n1.sendtoaddress(ml2, 20)        # funded from node 1, so node 0 holds both coins separately
        n1.sendtoaddress(slh2, 20)
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        have = [u for u in self.clover_coins(n0) if u["address"] in (ml2, slh2)]
        assert len(have) == 2, (ml2, slh2, [(u['address'], u['amount'], u['confirmations']) for u in self.clover_coins(n0)], n0.getrawmempool())
        txid = n0.sendtoaddress(n1.getnewaddress(), Decimal("30"))
        tx = n0.getrawtransaction(txid, 1)
        kinds = set(len(v["txinwitness"][0]) // 2 for v in tx["vin"] if v.get("txinwitness"))
        assert 2421 in kinds and 7857 in kinds, kinds
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()

        # Recovery: an old backup plus restorecloveraddresses finds SLH-DSA keys again
        n0.sendtoaddress(slh, 2)   # make sure an SLH coin exists to recover
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        want = sorted((u["txid"], u["vout"]) for u in self.clover_coins(n0) if u["address"] == slh)
        assert len(want) >= 1
        n2dir = os.path.join(self.options.tmpdir, "node2", "regtest")
        os.makedirs(n2dir, exist_ok=True)
        shutil.copyfile(backup, os.path.join(n2dir, "wallet.dat"))
        args = ["-whitelist=127.0.0.1", "-debug=0", "-acceptnonstdtxn=0"]
        n2 = start_node(2, self.options.tmpdir, args)
        connect_nodes_bi([n0, n1, n2], 0, 2)
        sync_blocks([n0, n1, n2])
        assert_equal(len(n2.listcloveraddresses()), 0)
        n2.restorecloveraddresses(10, "slhdsa128s")
        assert all(e["type"] == "slhdsa128s" for e in n2.listcloveraddresses())
        stop_node(n2, 2)
        n2 = start_node(2, self.options.tmpdir, args + ["-rescan"])
        connect_nodes_bi([n0, n1, n2], 0, 2)
        sync_blocks([n0, n1, n2])
        got = sorted((u["txid"], u["vout"]) for u in self.clover_coins(n2))
        assert set(want) <= set(got), (want, got)
        txid = n2.sendtoaddress(n1.getnewaddress(), 1)
        assert any(len(v["txinwitness"][0]) // 2 == 7857 for v in n2.getrawtransaction(txid, 1)["vin"])
        stop_node(n2, 2)


if __name__ == '__main__':
    CloverSlhTest().main()
