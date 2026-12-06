// Copyright (c) 2026 The Luckycoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Clover: quantum-safe addresses for Luckycoin (draft, regtest only).
// An address is bech32m (BIP350) over witness version 2 and a 32-byte program, the
// SHA-256 hash of an ML-DSA-44 (FIPS 204) public key. Mainnet addresses start "lky1z".

#ifndef LUCKYCOIN_CLOVER_H
#define LUCKYCOIN_CLOVER_H

#include "script/script.h"

#include <string>
#include <vector>

namespace bech32m
{
/** Encode a witness program as a bech32m address with the given prefix. */
std::string EncodeWitness(const std::string& hrp, int witver, const std::vector<unsigned char>& program);
/** Decode a bech32m witness address. Returns false on a bad checksum, prefix, version or length. */
bool DecodeWitness(const std::string& hrp, const std::string& addr, int& witver, std::vector<unsigned char>& program);
} // namespace bech32m

/** The output script of a Clover program: OP_2 <32 bytes>. */
CScript GetCloverScript(const std::vector<unsigned char>& program);
/** The program (SHA-256 of the public key) of an ML-DSA-44 public key. */
std::vector<unsigned char> CloverProgramFromPubKey(const std::vector<unsigned char>& pubkey);
/** True and the program if the script is a native Clover output. */
bool IsCloverScript(const CScript& script, std::vector<unsigned char>& program);

/** Address of a Clover program on the current chain (lky1z..., tlky1z..., rlky1z...). */
std::string EncodeCloverAddress(const std::vector<unsigned char>& program);
/** Decode a Clover address of the current chain into its program. */
bool DecodeCloverAddress(const std::string& address, std::vector<unsigned char>& program);
/** True if the string is a valid Clover address of the current chain. */
bool IsCloverAddress(const std::string& address);

#endif // LUCKYCOIN_CLOVER_H
