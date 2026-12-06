#!/usr/bin/env python3
# Copyright (c) 2026 The Luckycoin Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Project Clover wallet support, end to end on regtest.

The wallet derives ML-DSA-44 keys from its HD seed, so the checks are:
  * getnewcloveraddress / listcloveraddresses
  * a payment to a Clover address is seen by the wallet and counted in its balance
  * migratetoclover moves ordinary coins to a Clover address
  * sendtoaddress spends Clover coins: the wallet signs them with ML-DSA-44 (two-item witness)
  * another node's wallet can receive Clover coins and spend them back
  * a wallet restored from an old backup (no Clover records) finds its Clover coins again with
    restorecloveraddresses + rescan, which shows the keys come from the seed alone
"""

import os
import shutil
from decimal import Decimal

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import *
from test_framework.authproxy import JSONRPCException


class CloverWalletTest(BitcoinTestFramework):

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

    def unspent_clover(self, node):
        return [u for u in node.listunspent(1) if u["scriptPubKey"].startswith("5220") and len(u["scriptPubKey"]) == 68]

    def run_test(self):
        n0, n1 = self.nodes[0], self.nodes[1]
        n0.backupwallet("wallet-before-clover.dat")   # this node keeps backups in <datadir>/backups
        backup = os.path.join(self.options.tmpdir, "node0", "regtest", "backups", "wallet-before-clover.dat")

        self.gen(n0, 450)
        self.sync_all()

        # Address generation
        addr = n0.getnewcloveraddress()
        assert addr.startswith("rlky1z"), addr
        listed = n0.listcloveraddresses()
        assert_equal(len(listed), 1)
        assert_equal(listed[0]["address"], addr)
        assert_equal(listed[0]["index"], 0)
        assert n0.decodecloveraddress(addr)["isvalid"]
        assert addr != n0.getnewcloveraddress()

        # Receiving: the wallet recognises the output as its own
        n0.sendtoaddress(addr, 10)
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        coins = self.unspent_clover(n0)
        assert_equal(len(coins), 1)
        assert_equal(coins[0]["address"], addr)
        assert coins[0]["spendable"]
        assert_equal(coins[0]["amount"], Decimal("10"))
        entry = [e for e in n0.listcloveraddresses() if e["address"] == addr][0]
        assert_equal(entry["balance"], Decimal("10"))

        # Migration: everything ordinary and mature moves to one Clover address
        self.gen(n1, 100)       # mature node 0's remaining coinbases; node 1 takes the new ones
        self.sync_all()
        res = n0.migratetoclover(None, 1000)
        assert res["inputs"] > 1
        assert res["address"].startswith("rlky1z")
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        assert_equal(n0.getrawmempool(), [])
        # whatever is left spendable is a Clover coin
        rest = [u for u in n0.listunspent(1) if u["spendable"] and u not in self.unspent_clover(n0)]
        assert_equal(len(rest), 0)
        # a second run has nothing ordinary left to move
        try:
            n0.migratetoclover()
            raise AssertionError("second migration should find nothing to move")
        except JSONRPCException as e:
            assert "Nothing to migrate" in e.error["message"], e.error["message"]
        # a Clover address that is not ours cannot be the target
        foreign = n1.getnewcloveraddress()
        try:
            n0.migratetoclover(foreign)
            raise AssertionError("foreign address accepted")
        except JSONRPCException as e:
            assert "does not belong to this wallet" in e.error["message"], e.error["message"]

        # Spending Clover coins with the wallet: ordinary destination
        dest = n1.getnewaddress()
        txid = n0.sendtoaddress(dest, 25)
        tx = n0.getrawtransaction(txid, 1)
        assert len(tx["vin"]) >= 1
        for vin in tx["vin"]:
            assert_equal(len(vin["txinwitness"]), 2)
            assert_equal(len(vin["txinwitness"][0]), 2 * 2421)    # ML-DSA-44 signature + sighash byte
            assert_equal(len(vin["txinwitness"][1]), 2 * 1313)    # key type + public key
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        assert_equal(n1.getreceivedbyaddress(dest), Decimal("25"))

        # Another wallet receives at its own Clover address and spends the coins back
        txid = n0.sendtoaddress(foreign, 7)
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        assert_equal(len(self.unspent_clover(n1)), 1)
        back = n0.getnewcloveraddress()
        txid = n1.sendtoaddress(back, 3)
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        self.sync_all()
        assert any(u["address"] == back and u["amount"] == Decimal("3") for u in self.unspent_clover(n0))

        # Recovery from the seed: start a wallet that predates every Clover record
        want = sorted((u["txid"], u["vout"]) for u in self.unspent_clover(n0))
        clover_total = sum(u["amount"] for u in self.unspent_clover(n0))
        n2dir = os.path.join(self.options.tmpdir, "node2", "regtest")
        os.makedirs(n2dir, exist_ok=True)
        shutil.copyfile(backup, os.path.join(n2dir, "wallet.dat"))
        args = ["-whitelist=127.0.0.1", "-debug=0", "-acceptnonstdtxn=0"]
        n2 = start_node(2, self.options.tmpdir, args)
        connect_nodes_bi([n0, n1, n2], 0, 2)
        sync_blocks([n0, n1, n2])
        assert_equal(len(n2.listcloveraddresses()), 0)
        added = n2.restorecloveraddresses(30)["added"]
        assert_equal(added, 30)
        stop_node(n2, 2)
        n2 = start_node(2, self.options.tmpdir, args + ["-rescan"])
        connect_nodes_bi([n0, n1, n2], 0, 2)
        sync_blocks([n0, n1, n2])
        got = sorted((u["txid"], u["vout"]) for u in self.unspent_clover(n2))
        assert_equal(got, want)
        # (ordinary change addresses made after the backup are not in it, so only Clover coins come back)
        assert_equal(n2.getbalance(), clover_total)
        # ... and it can spend one of them, which only works if the same key came back
        txid = n2.sendtoaddress(n1.getnewaddress(), 1)
        tx = n2.getrawtransaction(txid, 1)
        assert any(len(v.get("txinwitness", [])) == 2 for v in tx["vin"])
        sync_mempools(self.nodes[:2])
        n1.generate(1)
        sync_blocks([n0, n1, n2])
        stop_node(n2, 2)


if __name__ == '__main__':
    CloverWalletTest().main()
