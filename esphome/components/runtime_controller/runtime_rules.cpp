// From https://github.com/n-IA-hane/esphome-runtime-controller
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#include "runtime_controller.h"
#include "esphome/core/log.h"

#include <iterator>
#include <new>

namespace esphome::runtime_controller {

static const char *const TAG = "runtime_controller";

static uint8_t activity_index_or_invalid(int index) {
  return index >= 0 ? static_cast<uint8_t>(index) : RuntimeController::INVALID_ACTIVITY;
}

void RuntimeController::set_static_event_rules(const StaticEventRule *rules, size_t count) {
  if (!this->allocate_storage_())
    return;
  if (count > 64 || (count != 0 && rules == nullptr) || this->event_rule_count_ != 0) {
    this->mark_config_error_();
    return;
  }
  for (size_t i = 0; i < count; ++i) {
    const auto &rule = rules[i];
    const size_t conditions = rule.any_count + rule.all_count + rule.none_count;
    if (rule.update_count > 16 || rule.any_count > 8 || rule.all_count > 8 || rule.none_count > 8 ||
        (rule.update_count && rule.updates == nullptr) || (conditions && rule.conditions == nullptr)) {
      this->mark_config_error_();
      return;
    }
    for (size_t j = 0; j < rule.update_count; ++j)
      if (rule.updates[j].index >= this->activity_count_) {
        this->mark_config_error_();
        return;
      }
    for (size_t j = 0; j < conditions; ++j)
      if (rule.conditions[j] >= this->activity_count_) {
        this->mark_config_error_();
        return;
      }
  }
  this->storage_->static_rules = rules;
  this->event_rule_count_ = count;
}

void RuntimeController::materialize_rule_(const StaticEventRule &source, EventRule &dest) const {
  dest.event = source.event;
  dest.action = source.action;
  dest.update_count = source.update_count;
  for (size_t j = 0; j < source.update_count; ++j) {
    const auto &update = source.updates[j];
    dest.updates[j] = {this->storage_->activities[update.index].name, update.active, update.index};
  }
  size_t offset = 0;
  auto copy = [this, &source, &offset](auto &names, auto &indices, size_t count) {
    for (size_t j = 0; j < count; ++j) {
      indices[j] = source.conditions[offset++];
      names[j] = this->storage_->activities[indices[j]].name;
    }
  };
  dest.any_count = source.any_count;
  dest.all_count = source.all_count;
  dest.none_count = source.none_count;
  copy(dest.any_active, dest.any_active_index, dest.any_count);
  copy(dest.all_active, dest.all_active_index, dest.all_count);
  copy(dest.none_active, dest.none_active_index, dest.none_count);
}

bool RuntimeController::materialize_event_rules_() {
  if (this->storage_->static_rules == nullptr)
    return true;
  const uint8_t flags = this->storage_in_psram_ ? RAMAllocator<EventRule>::ALLOC_EXTERNAL
                                              : RAMAllocator<EventRule>::ALLOC_INTERNAL;
  RAMAllocator<EventRule> allocator(flags);
  EventRule *rules = allocator.allocate(64);
  if (rules == nullptr) {
    this->mark_config_error_();
    return false;
  }
  for (size_t i = 0; i < 64; ++i)
    new (rules + i) EventRule{};
  for (size_t i = 0; i < this->event_rule_count_; ++i)
    this->materialize_rule_(this->storage_->static_rules[i], rules[i]);
  auto &previous = this->storage_->event_rules;
  if (previous.entries != nullptr)
    allocator.deallocate(previous.entries, previous.capacity);
  previous = {rules, 64};
  this->storage_->static_rules = nullptr;
  return true;
}

void RuntimeController::add_event_activity(const char *event, const char *activity, bool active) {
  if (!this->allocate_storage_())
    return;
  if (event == nullptr || event[0] == '\0' || activity == nullptr || activity[0] == '\0')
    return;
  if (this->event_update_count_ >= this->storage_->event_updates.size()) {
    ESP_LOGE(TAG, "Cannot add event update '%s:%s': maximum reached", event, activity);
    this->mark_config_error_();
    return;
  }
  this->storage_->event_updates[this->event_update_count_++] = EventActivity{
      event, activity, active, activity_index_or_invalid(this->find_activity_(activity))};
}

void RuntimeController::add_event_rule(const char *event, const char *action) {
  if (!this->allocate_storage_() || !this->materialize_event_rules_())
    return;
  if (event == nullptr || event[0] == '\0')
    return;
  if (this->event_rule_count_ >= this->storage_->event_rules.size()) {
    ESP_LOGE(TAG, "Cannot add event rule '%s': maximum reached", event);
    this->mark_config_error_();
    return;
  }
  this->storage_->event_rules[this->event_rule_count_++] = EventRule{event, action};
}

void RuntimeController::add_event_rule_update(const char *activity, bool active) {
  if (!this->allocate_storage_() || !this->materialize_event_rules_())
    return;
  if (this->event_rule_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &rule = this->storage_->event_rules[this->event_rule_count_ - 1];
  if (rule.update_count >= std::size(rule.updates)) {
    ESP_LOGE(TAG, "Cannot add event rule update '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  ActivityUpdate update{activity, active, activity_index_or_invalid(this->find_activity_(activity))};
  rule.updates[rule.update_count++] = update;
}

void RuntimeController::add_event_rule_any_active(const char *activity) {
  if (!this->allocate_storage_() || !this->materialize_event_rules_())
    return;
  if (this->event_rule_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &rule = this->storage_->event_rules[this->event_rule_count_ - 1];
  if (rule.any_count >= std::size(rule.any_active)) {
    ESP_LOGE(TAG, "Cannot add event rule any condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = rule.any_count++;
  rule.any_active[index] = activity;
  rule.any_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

void RuntimeController::add_event_rule_all_active(const char *activity) {
  if (!this->allocate_storage_() || !this->materialize_event_rules_())
    return;
  if (this->event_rule_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &rule = this->storage_->event_rules[this->event_rule_count_ - 1];
  if (rule.all_count >= std::size(rule.all_active)) {
    ESP_LOGE(TAG, "Cannot add event rule all condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = rule.all_count++;
  rule.all_active[index] = activity;
  rule.all_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

void RuntimeController::add_event_rule_none_active(const char *activity) {
  if (!this->allocate_storage_() || !this->materialize_event_rules_())
    return;
  if (this->event_rule_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &rule = this->storage_->event_rules[this->event_rule_count_ - 1];
  if (rule.none_count >= std::size(rule.none_active)) {
    ESP_LOGE(TAG, "Cannot add event rule none condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = rule.none_count++;
  rule.none_active[index] = activity;
  rule.none_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

void RuntimeController::add_derived_activity(const char *activity) {
  if (!this->allocate_storage_())
    return;
  if (activity == nullptr || activity[0] == '\0')
    return;
  if (this->derived_activity_count_ >= this->storage_->derived_activities.size()) {
    ESP_LOGE(TAG, "Cannot add derived activity '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  DerivedActivity derived;
  derived.activity = activity;
  derived.activity_index = activity_index_or_invalid(this->find_activity_(activity));
  this->storage_->derived_activities[this->derived_activity_count_++] = derived;
}

void RuntimeController::add_derived_any_active(const char *activity) {
  if (!this->allocate_storage_())
    return;
  if (this->derived_activity_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &derived = this->storage_->derived_activities[this->derived_activity_count_ - 1];
  if (derived.any_count >= std::size(derived.any_active)) {
    ESP_LOGE(TAG, "Cannot add derived any condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = derived.any_count++;
  derived.any_active[index] = activity;
  derived.any_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

void RuntimeController::add_derived_all_active(const char *activity) {
  if (!this->allocate_storage_())
    return;
  if (this->derived_activity_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &derived = this->storage_->derived_activities[this->derived_activity_count_ - 1];
  if (derived.all_count >= std::size(derived.all_active)) {
    ESP_LOGE(TAG, "Cannot add derived all condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = derived.all_count++;
  derived.all_active[index] = activity;
  derived.all_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

void RuntimeController::add_derived_none_active(const char *activity) {
  if (!this->allocate_storage_())
    return;
  if (this->derived_activity_count_ == 0 || activity == nullptr || activity[0] == '\0')
    return;
  auto &derived = this->storage_->derived_activities[this->derived_activity_count_ - 1];
  if (derived.none_count >= std::size(derived.none_active)) {
    ESP_LOGE(TAG, "Cannot add derived none condition '%s': maximum reached", activity);
    this->mark_config_error_();
    return;
  }
  const size_t index = derived.none_count++;
  derived.none_active[index] = activity;
  derived.none_active_index[index] = activity_index_or_invalid(this->find_activity_(activity));
}

template<typename Matcher> bool RuntimeController::matches_(const Matcher &matcher) const {
  if (matcher.any_count > 0) {
    bool any = false;
    for (size_t i = 0; i < matcher.any_count; i++)
      any |= this->is_activity_active_(matcher.any_active[i], matcher.any_active_index[i]);
    if (!any)
      return false;
  }
  for (size_t i = 0; i < matcher.all_count; i++) {
    if (!this->is_activity_active_(matcher.all_active[i], matcher.all_active_index[i]))
      return false;
  }
  for (size_t i = 0; i < matcher.none_count; i++) {
    if (this->is_activity_active_(matcher.none_active[i], matcher.none_active_index[i]))
      return false;
  }
  return true;
}

bool RuntimeController::rule_matches_(size_t index) const {
  if (this->storage_->static_rules == nullptr)
    return this->matches_(this->storage_->event_rules[index]);
  const auto &rule = this->storage_->static_rules[index];
  size_t offset = 0;
  bool any = rule.any_count == 0;
  for (size_t i = 0; i < rule.any_count; ++i)
    any |= this->storage_->activities[rule.conditions[offset++]].active;
  if (!any)
    return false;
  for (size_t i = 0; i < rule.all_count; ++i)
    if (!this->storage_->activities[rule.conditions[offset++]].active)
      return false;
  for (size_t i = 0; i < rule.none_count; ++i)
    if (this->storage_->activities[rule.conditions[offset++]].active)
      return false;
  return true;
}

bool RuntimeController::apply_rule_updates_(size_t index) {
  bool changed = false;
  if (this->storage_->static_rules != nullptr) {
    const auto &rule = this->storage_->static_rules[index];
    for (size_t i = 0; i < rule.update_count; ++i)
      changed |= this->apply_activity_update_by_index_(rule.updates[i].index, rule.updates[i].active);
  } else {
    const auto &rule = this->storage_->event_rules[index];
    for (size_t i = 0; i < rule.update_count; ++i)
      changed |= this->apply_activity_update_(rule.updates[i]);
  }
  return changed;
}

bool RuntimeController::derived_matches_(const RuntimeController::DerivedActivity &derived) const {
  return this->matches_(derived);
}

bool RuntimeController::apply_derived_activities_() {
  bool changed = false;
  // Derived activities may depend on earlier or later derived entries. Resolve
  // the acyclic graph to a fixed point so YAML list order cannot change state.
  // Validation rejects cycles; at most N passes are needed for N nodes.
  for (size_t pass = 0; pass < this->derived_activity_count_; pass++) {
    bool pass_changed = false;
    for (size_t i = 0; i < this->derived_activity_count_; i++) {
      const auto &derived = this->storage_->derived_activities[i];
      pass_changed |= derived.activity_index != INVALID_ACTIVITY
                          ? this->set_activity_value_by_index_(derived.activity_index, this->derived_matches_(derived))
                          : this->set_activity_value_(derived.activity, this->derived_matches_(derived));
    }
    changed |= pass_changed;
    if (!pass_changed)
      break;
  }
  return changed;
}

}  // namespace esphome::runtime_controller
