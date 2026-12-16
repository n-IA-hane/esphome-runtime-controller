// From https://github.com/n-IA-hane/esphome-runtime-controller
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#include "runtime_controller.h"

#ifdef USE_RUNTIME_CONTROLLER_LED
#include "esphome/components/light/light_state.h"
#endif
#ifdef USE_RUNTIME_CONTROLLER_OUTPUT_SCRIPT
#include "esphome/components/script/script.h"
#endif
#include "esphome/core/log.h"

namespace esphome::runtime_controller {

static const char *const TAG = "runtime_controller";

void RuntimeController::add_policy_value_trigger(const char *policy, const char *value, Trigger<> *trigger) {
  if (!this->allocate_storage_())
    return;
  if (policy == nullptr || policy[0] == '\0' || value == nullptr || trigger == nullptr)
    return;
  if (this->policy_value_action_count_ >= this->storage_->policy_value_actions.size()) {
    ESP_LOGE(TAG, "Cannot add policy action '%s:%s': maximum reached", policy, value);
    this->mark_config_error_();
    return;
  }
  this->storage_->policy_value_actions[this->policy_value_action_count_++] = PolicyValueAction{policy, value, trigger};
}

void RuntimeController::add_policy_output(const char *policy, const char *value, int32_t output) {
  if (!this->allocate_storage_())
    return;
  if (policy == nullptr || policy[0] == '\0' || value == nullptr)
    return;
  if (this->policy_output_count_ >= this->storage_->policy_outputs.size()) {
    ESP_LOGE(TAG, "Cannot add policy output '%s:%s': maximum reached", policy, value);
    this->mark_config_error_();
    return;
  }
  this->storage_->policy_outputs[this->policy_output_count_++] = PolicyOutput{policy, value, output};
}

void RuntimeController::set_policy_change_trigger(const char *policy, Trigger<int32_t> *trigger) {
  if (!this->allocate_storage_())
    return;
  if (policy == nullptr || policy[0] == '\0' || trigger == nullptr)
    return;
  if (this->policy_change_trigger_count_ >= this->storage_->policy_change_triggers.size()) {
    ESP_LOGE(TAG, "Cannot add policy on_change '%s': maximum reached", policy);
    this->mark_config_error_();
    return;
  }
  this->storage_->policy_change_triggers[this->policy_change_trigger_count_++] = PolicyChangeTrigger{policy, trigger};
}

#ifdef USE_RUNTIME_CONTROLLER_LED
void RuntimeController::add_led_state(const char *state, float red, float green, float blue, float brightness,
                                      const char *effect) {
  if (!this->allocate_storage_())
    return;
  if (state == nullptr || state[0] == '\0')
    return;
  if (this->led_state_count_ >= this->storage_->led_states.size()) {
    ESP_LOGE(TAG, "Cannot add LED state '%s': maximum reached", state);
    this->mark_config_error_();
    return;
  }
  this->storage_->led_states[this->led_state_count_++] = LedState{state, red, green, blue, brightness, effect};
}

#endif

void RuntimeController::publish_outputs_() {
#ifdef USE_RUNTIME_CONTROLLER_OUTPUT_SCRIPT
  if (this->output_script_ != nullptr)
    this->output_script_->execute();
#endif
}

void RuntimeController::publish_state_outputs_() {
  // Plain globals are the published snapshot. Write every binding (including
  // policies that disappeared) before invoking any policy or output callback.
  for (size_t i = 0; i < this->policy_global_output_count_; i++) {
    const auto &target = this->storage_->policy_global_outputs[i];
    if (target.set != nullptr) {
      const char *value = find_policy_value(this->resolved_policies_, target.policy, nullptr);
      target.set(target.target, this->resolve_policy_output_(target.policy, value));
    }
  }
  if (this->activity_mask_output_.target != nullptr && this->activity_mask_output_.set != nullptr)
    this->activity_mask_output_.set(this->activity_mask_output_.target, this->generic_activity_mask_);
  if (this->sequence_output_.target != nullptr && this->sequence_output_.set != nullptr)
    this->sequence_output_.set(this->sequence_output_.target, this->sequence_);
}

void RuntimeController::apply_generic_outputs_() {
  struct PolicyWinner {
    const char *policy{nullptr};
    const char *value{nullptr};
    int16_t priority{-32768};
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
    const char *source_activity{nullptr};
#endif
  };

  ResolvedPolicies output;
  PolicyWinner winners[MAX_POLICIES]{};
  size_t winner_count = 0;

  for (size_t i = 0; i < this->activity_count_; i++) {
    const auto &activity = this->storage_->activities[i];
    if (!activity.active)
      continue;
    output.mask |= activity.bit;

    for (size_t j = 0; j < activity.policy_count; j++) {
      const auto &candidate = activity.policies[j];
      if (candidate.policy == nullptr || candidate.policy[0] == '\0' || candidate.value == nullptr)
        continue;

      PolicyWinner *winner = nullptr;
      for (size_t k = 0; k < winner_count; k++) {
        if (runtime_name_equal(winners[k].policy, candidate.policy)) {
          winner = &winners[k];
          break;
        }
      }
      if (winner == nullptr) {
        if (winner_count >= MAX_POLICIES)
          continue;
        winner = &winners[winner_count++];
        winner->policy = candidate.policy;
      }
      int16_t priority = activity.priority;
#ifdef USE_RUNTIME_CONTROLLER_PRESENTATION_PRIORITY
      if ((this->presentation_priority_mask_ & activity.bit) != 0 &&
          (runtime_name_equal(candidate.policy, "presentation") || runtime_name_equal(candidate.policy, "led_status") ||
           runtime_name_equal(candidate.policy, "display_status")))
        priority = this->storage_->presentation_priorities[i];
#endif
      if (priority >= winner->priority) {
        winner->priority = priority;
        winner->value = candidate.value;
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
        winner->source_activity = activity.name;
#endif
      }
    }
  }

  output.value_count = winner_count;
  for (size_t i = 0; i < winner_count; i++) {
    output.values[i].policy = winners[i].policy;
    output.values[i].value = winners[i].value;
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
    output.values[i].source_activity = winners[i].source_activity;
#endif
  }

  this->generic_activity_mask_ = output.mask;
  this->resolved_policies_ = output;
}

void RuntimeController::apply_policy_change_(const char *policy, [[maybe_unused]] const char *previous,
                                             const char *value) {
#ifdef USE_RUNTIME_CONTROLLER_PRESENTATION_TRIGGER
  if (runtime_name_equal(policy, "presentation") && this->presentation_trigger_ != nullptr) {
    this->presentation_trigger_->trigger(previous != nullptr ? previous : "", value != nullptr ? value : "");
  }
#endif
#ifdef USE_RUNTIME_CONTROLLER_LED
  if (runtime_name_equal(policy, "led_status"))
    this->apply_led_state_(value);
#endif
  for (size_t j = 0; j < this->policy_value_action_count_; j++) {
    const auto &action = this->storage_->policy_value_actions[j];
    if (value != nullptr && runtime_name_equal(action.policy, policy) && runtime_name_equal(action.value, value)) {
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
      if (this->debug_)
        ESP_LOGI(TAG, "POLICY seq=%" PRIu32 " %s=%s", this->sequence_, policy, value);
#endif
      action.trigger->trigger();
    }
  }
  const int32_t output = this->resolve_policy_output_(policy, value);
  for (size_t j = 0; j < this->policy_change_trigger_count_; j++) {
    const auto &trigger = this->storage_->policy_change_triggers[j];
    if (runtime_name_equal(trigger.policy, policy)) {
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
      if (this->debug_) {
        ESP_LOGI(TAG, "POLICY_CHANGE seq=%" PRIu32 " %s=%s output=%" PRId32, this->sequence_, policy,
                 value != nullptr ? value : "(unset)", output);
      }
#endif
      trigger.trigger->trigger(output);
    }
  }
}

void RuntimeController::run_policy_actions_(const ResolvedPolicies &old_policies, const ResolvedPolicies &new_policies) {
  for (size_t i = 0; i < new_policies.value_count; i++) {
    const char *policy = new_policies.values[i].policy;
    const char *value = new_policies.values[i].value;
    const char *old_value = find_policy_value(old_policies, policy, nullptr);
    if (runtime_name_equal(old_value, value))
      continue;
    this->apply_policy_change_(policy, old_value, value);
  }
  // A policy can disappear when its last owning activity deactivates. Reset
  // bound globals/on_change outputs instead of leaving their previous value
  // latched indefinitely.
  for (size_t i = 0; i < old_policies.value_count; i++) {
    const char *policy = old_policies.values[i].policy;
    if (find_policy_value(new_policies, policy, nullptr) == nullptr)
      this->apply_policy_change_(policy, old_policies.values[i].value, nullptr);
  }
}

#ifdef USE_RUNTIME_CONTROLLER_LED
void RuntimeController::apply_led_state_(const char *state) {
  if (this->led_light_ == nullptr)
    return;
  if (state == nullptr) {
    auto call = this->led_light_->turn_off();
    call.set_save(false);
    call.perform();
    return;
  }
  const LedState *match = nullptr;
  for (size_t i = 0; i < this->led_state_count_; i++) {
    if (runtime_name_equal(this->storage_->led_states[i].state, state)) {
      match = &this->storage_->led_states[i];
      break;
    }
  }
  if (match == nullptr) {
    ESP_LOGW(TAG, "No LED mapping for led_status '%s'", state);
    return;
  }
  if (match->brightness <= 0.0f) {
    auto call = this->led_light_->turn_off();
    call.set_save(false);
    call.perform();
    return;
  }
  auto call = this->led_light_->turn_on();
  call.set_rgb(match->red, match->green, match->blue);
  call.set_brightness(match->brightness);
  call.set_effect(match->effect != nullptr ? match->effect : "None");
  call.set_save(false);
  call.perform();
}

#endif

int32_t RuntimeController::resolve_policy_output_(const char *policy, const char *value) const {
  if (policy == nullptr || value == nullptr)
    return 0;
  for (size_t i = 0; i < this->policy_output_count_; i++) {
    const auto &entry = this->storage_->policy_outputs[i];
    if (runtime_name_equal(entry.policy, policy) && runtime_name_equal(entry.value, value))
      return entry.output;
  }
  return 0;
}

}  // namespace esphome::runtime_controller
