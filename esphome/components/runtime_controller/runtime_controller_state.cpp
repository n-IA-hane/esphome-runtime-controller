// From https://github.com/n-IA-hane/esphome-runtime-controller
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#include "runtime_controller_state.h"


namespace esphome::runtime_controller {

const char *find_policy_value(const ResolvedPolicies &output, const char *policy, const char *fallback) {
  if (policy == nullptr)
    return fallback;
  for (size_t i = 0; i < output.value_count; i++) {
    if (runtime_name_equal(output.values[i].policy, policy))
      return output.values[i].value;
  }
  return fallback;
}

}  // namespace esphome::runtime_controller
