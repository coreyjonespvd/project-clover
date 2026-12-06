// Copyright (c) 2026 The Luckycoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include "crypto/slhdsa.h"

#include <stdint.h>
#include <string.h>

extern "C" {
int PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_seed_keypair(uint8_t* pk, uint8_t* sk, const uint8_t* seed);
int PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_signature(uint8_t* sig, size_t* siglen, const uint8_t* m, size_t mlen, const uint8_t* sk);
int PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_verify(const uint8_t* sig, size_t siglen, const uint8_t* m, size_t mlen, const uint8_t* pk);
}

namespace
{
// FIPS 205 pure signing: M' = 0x00 || len(ctx) = 0x00 || M.
void BuildMessage(const uint256& msg, unsigned char* out)
{
    out[0] = 0x00;
    out[1] = 0x00;
    memcpy(out + 2, msg.begin(), 32);
}
}

bool CloverSlhKeyFromSeed(const std::vector<unsigned char>& seed, std::vector<unsigned char>& pk, std::vector<unsigned char>& sk)
{
    if (seed.size() != SLHDSA_128S_SEED_SIZE) return false;
    pk.assign(SLHDSA_128S_PK_SIZE, 0);
    sk.assign(SLHDSA_128S_SK_SIZE, 0);
    return PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_seed_keypair(pk.data(), sk.data(), seed.data()) == 0;
}

bool CloverSlhSign(const std::vector<unsigned char>& sk, const uint256& msg, std::vector<unsigned char>& sig)
{
    if (sk.size() != SLHDSA_128S_SK_SIZE) return false;
    unsigned char m[34];
    BuildMessage(msg, m);
    sig.assign(SLHDSA_128S_SIG_SIZE, 0);
    size_t siglen = 0;
    if (PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_signature(sig.data(), &siglen, m, sizeof(m), sk.data()) != 0) return false;
    return siglen == SLHDSA_128S_SIG_SIZE;
}

bool CloverSlhVerify(const std::vector<unsigned char>& sig, const std::vector<unsigned char>& pk, const uint256& msg)
{
    if (sig.size() != SLHDSA_128S_SIG_SIZE || pk.size() != SLHDSA_128S_PK_SIZE) return false;
    unsigned char m[34];
    BuildMessage(msg, m);
    return PQCLEAN_SPHINCSSHA2128SSIMPLE_CLEAN_crypto_sign_verify(sig.data(), sig.size(), m, sizeof(m), pk.data()) == 0;
}
