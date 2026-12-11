#pragma once
/**
 * Device-side and host-side cryptographic self-test against Python-generated vectors.
 */
namespace vestige {

struct SelfTestReport {
  bool genesis_ok = false;
  int  vectors_passed = 0;
  int  vectors_total = 0;
  bool final_chain_ok = false;
  bool all_passed() const { return genesis_ok && final_chain_ok && vectors_passed == vectors_total; }
};

SelfTestReport runCryptoSelfTest();

}  // namespace vestige
