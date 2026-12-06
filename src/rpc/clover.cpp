// Copyright (c) 2026 The Luckycoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Clover RPCs: status of the activation, address decoding, and (regtest only) key generation and
// signing so the quantum-safe spend path can be exercised without a wallet that knows ML-DSA keys.

#include "chain.h"
#include "chainparams.h"
#include "clover.h"
#include "core_io.h"
#include "primitives/transaction.h"
#include "rpc/server.h"
#include "script/interpreter.h"
#include "utilstrencodings.h"
#include "validation.h"

extern "C" {
#include "crypto/dilithium/api.h"
}

#include <limits>
#include <univalue.h>

static UniValue HeightOrNull(int nHeight)
{
    if (nHeight == std::numeric_limits<int>::max()) return NullUniValue;
    return UniValue(nHeight);
}

UniValue CloverStatus()
{
    LOCK(cs_main);
    const CBlockIndex* tip = chainActive.Tip();
    const Consensus::Params& params = Params().GetConsensus(tip ? tip->nHeight + 1 : 0);
    UniValue obj(UniValue::VOBJ);
    obj.pushKV("segwit_height", HeightOrNull(params.SegwitHeight));
    obj.pushKV("clover_height", HeightOrNull(params.CloverHeight));
    obj.pushKV("next_block", tip ? tip->nHeight + 1 : 0);
    obj.pushKV("segwit_active", IsWitnessEnabled(tip, params));
    obj.pushKV("csv_active", IsCSVEnabled(tip, params));
    obj.pushKV("clover_active", IsCloverEnabled(tip, params));
    obj.pushKV("address_prefix", Params().Bech32HRP() + "1z");
    obj.pushKV("signature_scheme", "ML-DSA-44 (FIPS 204)");
    return obj;
}

UniValue getcloverinfo(const JSONRPCRequest& request)
{
    if (request.fHelp || request.params.size() != 0)
        throw std::runtime_error(
            "getcloverinfo\n"
            "\nShows the Clover activation heights and whether each phase is enforced in the next block.\n"
            "\nResult:\n"
            "{\n"
            "  \"segwit_height\": n,      (numeric or null) phase 1 height (segwit + CSV); null if not scheduled\n"
            "  \"clover_height\": n,      (numeric or null) phase 2 height (ML-DSA-44 spends); null if not scheduled\n"
            "  \"next_block\": n,         (numeric) height of the next block\n"
            "  \"segwit_active\": b,      (boolean)\n"
            "  \"csv_active\": b,         (boolean)\n"
            "  \"clover_active\": b,      (boolean)\n"
            "  \"address_prefix\": \"s\",  (string) Clover addresses on this chain start with this\n"
            "  \"signature_scheme\": \"s\"\n"
            "}\n"
            + HelpExampleCli("getcloverinfo", "") + HelpExampleRpc("getcloverinfo", ""));
    return CloverStatus();
}

UniValue decodecloveraddress(const JSONRPCRequest& request)
{
    if (request.fHelp || request.params.size() != 1)
        throw std::runtime_error(
            "decodecloveraddress \"address\"\n"
            "\nDecodes a Clover (bech32m, witness version 2) address of this chain.\n"
            "\nResult:\n"
            "{\n"
            "  \"isvalid\": b,\n"
            "  \"program\": \"hex\",       (string) SHA-256 of the ML-DSA-44 public key\n"
            "  \"scriptPubKey\": \"hex\"   (string) OP_2 <program>\n"
            "}\n"
            + HelpExampleCli("decodecloveraddress", "\"rlky1z...\""));
    UniValue obj(UniValue::VOBJ);
    std::vector<unsigned char> program;
    bool valid = DecodeCloverAddress(request.params[0].get_str(), program);
    obj.pushKV("isvalid", valid);
    if (valid) {
        CScript script = GetCloverScript(program);
        obj.pushKV("program", HexStr(program));
        obj.pushKV("scriptPubKey", HexStr(script.begin(), script.end()));
    }
    return obj;
}

static void RequireRegtest()
{
    if (!Params().MineBlocksOnDemand())
        throw JSONRPCError(RPC_METHOD_NOT_FOUND, "This Clover test command is only available on regtest: it handles secret keys in plain hex.");
}

UniValue clovergetnewkey(const JSONRPCRequest& request)
{
    if (request.fHelp || request.params.size() != 0)
        throw std::runtime_error(
            "clovergetnewkey\n"
            "\nRegtest only. Generates an ML-DSA-44 key pair and returns it with its Clover address.\n"
            "The secret key is returned in plain hex and is not stored: this is a test tool, not a wallet.\n"
            "\nResult:\n"
            "{\n"
            "  \"address\": \"s\",        (string) rlky1z...\n"
            "  \"program\": \"hex\",\n"
            "  \"scriptPubKey\": \"hex\",\n"
            "  \"publickey\": \"hex\",    (string) 1312 bytes\n"
            "  \"secretkey\": \"hex\"     (string) 2560 bytes\n"
            "}\n"
            + HelpExampleCli("clovergetnewkey", ""));
    RequireRegtest();
    std::vector<unsigned char> pk(pqcrystals_dilithium2_ref_PUBLICKEYBYTES), sk(pqcrystals_dilithium2_ref_SECRETKEYBYTES);
    if (pqcrystals_dilithium2_ref_keypair(pk.data(), sk.data()) != 0)
        throw JSONRPCError(RPC_INTERNAL_ERROR, "ML-DSA-44 key generation failed");
    std::vector<unsigned char> program = CloverProgramFromPubKey(pk);
    CScript script = GetCloverScript(program);
    UniValue obj(UniValue::VOBJ);
    obj.pushKV("address", EncodeCloverAddress(program));
    obj.pushKV("program", HexStr(program));
    obj.pushKV("scriptPubKey", HexStr(script.begin(), script.end()));
    obj.pushKV("publickey", HexStr(pk));
    obj.pushKV("secretkey", HexStr(sk));
    return obj;
}

UniValue cloversignrawtransaction(const JSONRPCRequest& request)
{
    if (request.fHelp || request.params.size() != 2)
        throw std::runtime_error(
            "cloversignrawtransaction \"hexstring\" [{\"txid\":\"id\",\"vout\":n,\"amount\":x,\"publickey\":\"hex\",\"secretkey\":\"hex\"},...]\n"
            "\nRegtest only. Adds Clover witnesses (ML-DSA-44 signature + public key) to the inputs that spend\n"
            "the listed Clover outputs. Other inputs are left as they are; sign them with signrawtransaction.\n"
            "Signatures cover the BIP143 digest with SIGHASH_ALL and Luckycoin's chain ID, so sign Clover inputs\n"
            "after every input and output is final.\n"
            "\nResult:\n"
            "{\n"
            "  \"hex\": \"value\",      (string) the transaction with Clover witnesses\n"
            "  \"signed\": n          (numeric) number of inputs signed\n"
            "}\n"
            + HelpExampleCli("cloversignrawtransaction", "\"hex\" '[{\"txid\":\"...\",\"vout\":0,\"amount\":1.5,\"publickey\":\"...\",\"secretkey\":\"...\"}]'"));
    RequireRegtest();
    RPCTypeCheck(request.params, {UniValue::VSTR, UniValue::VARR});

    CMutableTransaction mtx;
    if (!DecodeHexTx(mtx, request.params[0].get_str(), true))
        throw JSONRPCError(RPC_DESERIALIZATION_ERROR, "TX decode failed");

    struct CloverInput { std::vector<unsigned char> pk, sk, program; CAmount amount; };
    std::map<COutPoint, CloverInput> keys;
    const UniValue& inputs = request.params[1].get_array();
    for (unsigned int i = 0; i < inputs.size(); ++i) {
        const UniValue& o = inputs[i].get_obj();
        RPCTypeCheckObj(o, {
            {"txid", UniValueType(UniValue::VSTR)},
            {"vout", UniValueType(UniValue::VNUM)},
            {"amount", UniValueType()},
            {"publickey", UniValueType(UniValue::VSTR)},
            {"secretkey", UniValueType(UniValue::VSTR)},
        });
        CloverInput in;
        in.pk = ParseHexO(o, "publickey");
        in.sk = ParseHexO(o, "secretkey");
        if (in.pk.size() != CLOVER_PUBKEY_SIZE)
            throw JSONRPCError(RPC_INVALID_PARAMETER, "publickey must be 1312 bytes");
        if (in.sk.size() != (size_t)pqcrystals_dilithium2_ref_SECRETKEYBYTES)
            throw JSONRPCError(RPC_INVALID_PARAMETER, "secretkey must be 2560 bytes");
        in.program = CloverProgramFromPubKey(in.pk);
        in.amount = AmountFromValue(find_value(o, "amount"));
        int nOut = find_value(o, "vout").get_int();
        if (nOut < 0)
            throw JSONRPCError(RPC_INVALID_PARAMETER, "vout must be positive");
        keys[COutPoint(ParseHashO(o, "txid"), nOut)] = in;
    }

    const CTransaction txConst(mtx);
    PrecomputedTransactionData txdata(txConst);
    int nSigned = 0;
    for (unsigned int i = 0; i < mtx.vin.size(); ++i) {
        std::map<COutPoint, CloverInput>::const_iterator it = keys.find(mtx.vin[i].prevout);
        if (it == keys.end()) continue;
        const CloverInput& in = it->second;
        uint256 sighash = CloverSignatureHash(in.program, txConst, i, in.amount, &txdata);
        std::vector<unsigned char> sig(pqcrystals_dilithium2_ref_BYTES);
        size_t siglen = 0;
        if (pqcrystals_dilithium2_ref_signature(sig.data(), &siglen, sighash.begin(), 32, NULL, 0, in.sk.data()) != 0 || siglen != CLOVER_SIG_SIZE)
            throw JSONRPCError(RPC_INTERNAL_ERROR, "ML-DSA-44 signing failed");
        if (pqcrystals_dilithium2_ref_verify(sig.data(), siglen, sighash.begin(), 32, NULL, 0, in.pk.data()) != 0)
            throw JSONRPCError(RPC_INVALID_PARAMETER, strprintf("Secret key does not match the public key for input %u", i));
        sig.push_back(SIGHASH_ALL);
        std::vector<unsigned char> keyItem(1, CLOVER_KEY_TYPE_MLDSA44);
        keyItem.insert(keyItem.end(), in.pk.begin(), in.pk.end());
        mtx.vin[i].scriptWitness.stack.clear();
        mtx.vin[i].scriptWitness.stack.push_back(sig);
        mtx.vin[i].scriptWitness.stack.push_back(keyItem);
        ++nSigned;
    }

    UniValue result(UniValue::VOBJ);
    result.pushKV("hex", EncodeHexTx(mtx));
    result.pushKV("signed", nSigned);
    return result;
}

static const CRPCCommand commands[] =
{ //  category              name                        actor (function)            okSafeMode
  //  --------------------- --------------------------  --------------------------  ----------
    { "clover",             "getcloverinfo",            &getcloverinfo,             true,  {} },
    { "clover",             "decodecloveraddress",      &decodecloveraddress,       true,  {"address"} },
    { "clover",             "clovergetnewkey",          &clovergetnewkey,           true,  {} },
    { "clover",             "cloversignrawtransaction", &cloversignrawtransaction,  false, {"hexstring","inputs"} },
};

void RegisterCloverRPCCommands(CRPCTable &t)
{
    for (unsigned int vcidx = 0; vcidx < ARRAYLEN(commands); vcidx++)
        t.appendCommand(commands[vcidx].name, &commands[vcidx]);
}
