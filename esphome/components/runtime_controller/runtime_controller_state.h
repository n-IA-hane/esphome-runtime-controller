// From https://github.com/n-IA-hane/esphome-runtime-controller
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::runtime_controller {

inline bool runtime_name_equal(const char *left, const char *right) {
  return left == right || (left != nullptr && right != nullptr && std::strcmp(left, right) == 0);
}

static constexpr size_t MAX_POLICIES = 8;
static constexpr size_t MAX_ACTIVITY_POLICIES = 8;

struct PolicyValue {
  const char *policy{nullptr};
  const char *value{nullptr};
};

struct ResolvedPolicyValue : PolicyValue {
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  const char *source_activity{nullptr};
#endif
};

struct ResolvedPolicies {
  uint32_t mask{0};
  ResolvedPolicyValue values[MAX_POLICIES]{};
  size_t value_count{0};
};

const char *find_policy_value(const ResolvedPolicies &output, const char *policy, const char *fallback = nullptr);

}  // namespace esphome::runtime_controller
