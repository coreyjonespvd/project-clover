// Copyright (c) 2026 The Luckycoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// SLH-DSA-SHA2-128s (FIPS 205), pure mode, empty context string, for Project Clover.
// The vendored code in crypto/slhdsa/ is PQClean's SPHINCS+ round 3.1 (sphincs-sha2-128s-simple). FIPS 205
// differs from it only in the message it signs: M' = 0x00 || len(ctx) || ctx || M. These wrappers build that M'.

#ifndef LUCKYCOIN_CRYPTO_SLHDSA_H
#define LUCKYCOIN_CRYPTO_SLHDSA_H

#include "uint256.h"

#include <vector>

static const size_t SLHDSA_128S_SEED_SIZE = 48;   // SK.seed || SK.prf || PK.seed
static const size_t SLHDSA_128S_SK_SIZE = 64;
static const size_t SLHDSA_128S_PK_SIZE = 32;
static const size_t SLHDSA_128S_SIG_SIZE = 7856;

/** Derive a key pair from a 48-byte seed. */
bool CloverSlhKeyFromSeed(const std::vector<unsigned char>& seed, std::vector<unsigned char>& pk, std::vector<unsigned char>& sk);
/** Sign a 32-byte digest. Hedged (fresh randomness each time), as FIPS 205 recommends. */
bool CloverSlhSign(const std::vector<unsigned char>& sk, const uint256& msg, std::vector<unsigned char>& sig);
/** Verify a signature of a 32-byte digest. */
bool CloverSlhVerify(const std::vector<unsigned char>& sig, const std::vector<unsigned char>& pk, const uint256& msg);

#endif // LUCKYCOIN_CRYPTO_SLHDSA_H
