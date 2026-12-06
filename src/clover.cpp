// Copyright (c) 2026 The Luckycoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include "clover.h"

#include "chainparams.h"
#include "crypto/sha256.h"
#include "script/interpreter.h"

#include <stdint.h>
#include <string.h>

namespace bech32m
{
namespace
{
const char* CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";
const uint32_t BECH32M_CONST = 0x2bc830a3;

uint32_t PolyMod(const std::vector<uint8_t>& v)
{
    static const uint32_t GEN[5] = {0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3};
    uint32_t chk = 1;
    for (uint8_t value : v) {
        uint8_t top = chk >> 25;
        chk = ((chk & 0x1ffffff) << 5) ^ value;
        for (int i = 0; i < 5; ++i) {
            if ((top >> i) & 1) chk ^= GEN[i];
        }
    }
    return chk;
}

std::vector<uint8_t> ExpandHRP(const std::string& hrp)
{
    std::vector<uint8_t> ret;
    for (char c : hrp) ret.push_back(static_cast<uint8_t>(c) >> 5);
    ret.push_back(0);
    for (char c : hrp) ret.push_back(static_cast<uint8_t>(c) & 31);
    return ret;
}

bool ConvertBits(std::vector<uint8_t>& out, const std::vector<uint8_t>& in, int frombits, int tobits, bool pad)
{
    int acc = 0, bits = 0;
    const int maxv = (1 << tobits) - 1;
    for (uint8_t value : in) {
        if (value >> frombits) return false;
        acc = (acc << frombits) | value;
        bits += frombits;
        while (bits >= tobits) {
            bits -= tobits;
            out.push_back((acc >> bits) & maxv);
        }
    }
    if (pad) {
        if (bits) out.push_back((acc << (tobits - bits)) & maxv);
    } else if (bits >= frombits || ((acc << (tobits - bits)) & maxv)) {
        return false;
    }
    return true;
}
} // namespace

std::string EncodeWitness(const std::string& hrp, int witver, const std::vector<unsigned char>& program)
{
    std::vector<uint8_t> data(1, static_cast<uint8_t>(witver));
    ConvertBits(data, std::vector<uint8_t>(program.begin(), program.end()), 8, 5, true);
    std::vector<uint8_t> enc = ExpandHRP(hrp);
    enc.insert(enc.end(), data.begin(), data.end());
    enc.resize(enc.size() + 6);
    uint32_t mod = PolyMod(enc) ^ BECH32M_CONST;
    std::string ret = hrp + "1";
    for (uint8_t d : data) ret += CHARSET[d];
    for (int i = 0; i < 6; ++i) ret += CHARSET[(mod >> (5 * (5 - i))) & 31];
    return ret;
}

bool DecodeWitness(const std::string& hrp, const std::string& addrIn, int& witver, std::vector<unsigned char>& program)
{
    if (addrIn.size() > 90 || addrIn.size() < hrp.size() + 8) return false;
    bool lower = false, upper = false;
    for (char c : addrIn) {
        if (c < 33 || c > 126) return false;
        if (c >= 'a' && c <= 'z') lower = true;
        if (c >= 'A' && c <= 'Z') upper = true;
    }
    if (lower && upper) return false;
    std::string addr;
    for (char c : addrIn) addr += (c >= 'A' && c <= 'Z') ? (c - 'A' + 'a') : c;
    size_t pos = addr.rfind('1');
    if (pos == std::string::npos || addr.substr(0, pos) != hrp || addr.size() - pos - 1 < 7) return false;
    std::vector<uint8_t> values;
    for (size_t i = pos + 1; i < addr.size(); ++i) {
        const char* p = strchr(CHARSET, addr[i]);
        if (!p) return false;
        values.push_back(p - CHARSET);
    }
    std::vector<uint8_t> enc = ExpandHRP(hrp);
    enc.insert(enc.end(), values.begin(), values.end());
    if (PolyMod(enc) != BECH32M_CONST) return false;
    values.resize(values.size() - 6);
    if (values.empty() || values[0] < 1 || values[0] > 16) return false; // bech32m is for versions 1-16
    witver = values[0];
    std::vector<uint8_t> prog;
    if (!ConvertBits(prog, std::vector<uint8_t>(values.begin() + 1, values.end()), 5, 8, false)) return false;
    if (prog.size() < 2 || prog.size() > 40) return false;
    program.assign(prog.begin(), prog.end());
    return true;
}
} // namespace bech32m

CScript GetCloverScript(const std::vector<unsigned char>& program)
{
    return CScript() << CScript::EncodeOP_N(CLOVER_WITNESS_VERSION) << program;
}

std::vector<unsigned char> CloverProgramFromPubKey(const std::vector<unsigned char>& pubkey)
{
    std::vector<unsigned char> program(CSHA256::OUTPUT_SIZE);
    CSHA256().Write(pubkey.data(), pubkey.size()).Finalize(program.data());
    return program;
}

bool IsCloverScript(const CScript& script, std::vector<unsigned char>& program)
{
    int version;
    return script.IsWitnessProgram(version, program) && version == CLOVER_WITNESS_VERSION && program.size() == CLOVER_PROGRAM_SIZE;
}

std::string EncodeCloverAddress(const std::vector<unsigned char>& program)
{
    return bech32m::EncodeWitness(Params().Bech32HRP(), CLOVER_WITNESS_VERSION, program);
}

bool DecodeCloverAddress(const std::string& address, std::vector<unsigned char>& program)
{
    int version;
    if (!bech32m::DecodeWitness(Params().Bech32HRP(), address, version, program)) return false;
    return version == CLOVER_WITNESS_VERSION && program.size() == CLOVER_PROGRAM_SIZE;
}

bool IsCloverAddress(const std::string& address)
{
    std::vector<unsigned char> program;
    return DecodeCloverAddress(address, program);
}
