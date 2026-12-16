// From https://github.com/n-IA-hane/esphome-runtime-controller
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#include "runtime_controller.h"

#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include <cstdio>
#include <cstring>
#include <iterator>
#include <new>

#ifdef USE_RUNTIME_CONTROLLER_VOIP
#include "esphome/components/voip_stack/voip_stack.h"
#endif

namespace esphome::runtime_controller {

static const char *const TAG = "runtime_controller";

RuntimeController::~RuntimeController() { this->release_storage_(); }

void RuntimeController::set_event_rule_capacity(size_t capacity) {
  if (this->config_error_ || capacity == this->event_rule_capacity_)
    return;
  if (capacity > 64 || this->storage_ != nullptr) {
    ESP_LOGE(TAG, "Rule capacity must be at most 64 and set before storage allocation");
    this->mark_config_error_();
    return;
  }
  this->event_rule_capacity_ = capacity;
}

void RuntimeController::set_storage_in_psram(bool storage_in_psram) {
  if (this->config_error_)
    return;
  if (this->storage_ != nullptr && storage_in_psram != this->storage_in_psram_) {
    const bool storage_is_empty =
        this->activity_count_ == 0 && this->action_count_ == 0 && this->event_trigger_count_ == 0 &&
        this->event_update_count_ == 0 && this->event_rule_count_ == 0 && this->derived_activity_count_ == 0 &&
        this->policy_value_action_count_ == 0 && this->policy_output_count_ == 0 &&
        this->policy_change_trigger_count_ == 0 && this->policy_global_output_count_ == 0 &&
#ifdef USE_RUNTIME_CONTROLLER_LED
        this->led_state_count_ == 0 &&
#endif
        this->storage_->pending_actions.empty() && this->storage_->pending_events.empty();
    if (!storage_is_empty) {
      ESP_LOGE(TAG, "Cannot change runtime storage placement after configuration has started");
      this->mark_config_error_();
      return;
    }
    this->release_storage_();
  }
  this->storage_in_psram_ = storage_in_psram;
  (void) this->allocate_storage_();
}

void RuntimeController::set_storage_capacities(const StorageCapacities &capacities) {
  const StorageCapacities maximum{};
  if (this->storage_ != nullptr || capacities.activities > maximum.activities ||
      capacities.actions > maximum.actions || capacities.event_triggers > maximum.event_triggers ||
      capacities.event_updates > maximum.event_updates || capacities.derived > maximum.derived ||
      capacities.policy_actions > maximum.policy_actions || capacities.policy_outputs > maximum.policy_outputs ||
      capacities.policy_changes > maximum.policy_changes || capacities.policy_globals > maximum.policy_globals ||
      capacities.led_states > maximum.led_states) {
    ESP_LOGE(TAG, "Storage capacities must fit the supported limits and precede configuration");
    this->mark_config_error_();
    return;
  }
  this->storage_capacities_ = capacities;
}

template<typename T> static void add_table_bytes(size_t &bytes, size_t count) {
  bytes = (bytes + alignof(T) - 1) & ~(alignof(T) - 1);
  bytes += sizeof(T) * count;
}

size_t RuntimeController::configuration_storage_bytes_() const {
  size_t bytes = sizeof(Storage);
  const auto &c = this->storage_capacities_;
#ifdef USE_RUNTIME_CONTROLLER_PRESENTATION_PRIORITY
  add_table_bytes<int16_t>(bytes, c.activities);
#endif
  add_table_bytes<ActivityConfig>(bytes, c.activities);
  add_table_bytes<NamedAction>(bytes, c.actions);
  add_table_bytes<NamedAction>(bytes, c.event_triggers);
  add_table_bytes<EventActivity>(bytes, c.event_updates);
  add_table_bytes<DerivedActivity>(bytes, c.derived);
  add_table_bytes<PolicyValueAction>(bytes, c.policy_actions);
  add_table_bytes<PolicyOutput>(bytes, c.policy_outputs);
  add_table_bytes<PolicyChangeTrigger>(bytes, c.policy_changes);
  add_table_bytes<PolicyGlobalOutput>(bytes, c.policy_globals);
#ifdef USE_RUNTIME_CONTROLLER_LED
  add_table_bytes<LedState>(bytes, c.led_states);
#endif
  return bytes;
}

bool RuntimeController::allocate_storage_() {
  if (this->config_error_)
    return false;
  if (this->storage_ != nullptr)
    return true;
  const uint8_t flags = this->storage_in_psram_ ? RAMAllocator<uint8_t>::ALLOC_EXTERNAL
                                              : RAMAllocator<uint8_t>::ALLOC_INTERNAL;
  const size_t bytes = this->configuration_storage_bytes_();
  RAMAllocator<uint8_t> allocator(flags);
  uint8_t *memory = allocator.allocate(bytes);
  if (memory == nullptr) {
    ESP_LOGE(TAG, "Failed to allocate %u bytes of runtime storage", static_cast<unsigned>(bytes));
    this->mark_config_error_();
    return false;
  }
  Storage *storage = new (memory) Storage{};
  storage->allocated_bytes = bytes;
  size_t offset = sizeof(Storage);
  auto bind = [memory, &offset](auto &table, size_t count) {
    using T = std::remove_pointer_t<decltype(table.entries)>;
    offset = (offset + alignof(T) - 1) & ~(alignof(T) - 1);
    table = {reinterpret_cast<T *>(memory + offset), count};
    for (size_t i = 0; i < count; ++i)
      new (table.entries + i) T{};
    offset += sizeof(T) * count;
  };
  const auto &c = this->storage_capacities_;
#ifdef USE_RUNTIME_CONTROLLER_PRESENTATION_PRIORITY
  bind(storage->presentation_priorities, c.activities);
#endif
  bind(storage->activities, c.activities);
  bind(storage->actions, c.actions);
  bind(storage->event_triggers, c.event_triggers);
  bind(storage->event_updates, c.event_updates);
  bind(storage->derived_activities, c.derived);
  bind(storage->policy_value_actions, c.policy_actions);
  bind(storage->policy_outputs, c.policy_outputs);
  bind(storage->policy_change_triggers, c.policy_changes);
  bind(storage->policy_global_outputs, c.policy_globals);
#ifdef USE_RUNTIME_CONTROLLER_LED
  bind(storage->led_states, c.led_states);
#endif
  if (this->event_rule_capacity_ > 0) {
    RAMAllocator<EventRule> rule_allocator(flags);
    EventRule *rules = rule_allocator.allocate(this->event_rule_capacity_);
    if (rules == nullptr) {
      storage->~Storage();
      allocator.deallocate(memory, bytes);
      this->mark_config_error_();
      return false;
    }
    for (size_t i = 0; i < this->event_rule_capacity_; ++i)
      new (rules + i) EventRule{};
    storage->event_rules = {rules, this->event_rule_capacity_};
  }
  this->storage_ = storage;
  return true;
}

void RuntimeController::release_storage_() {
  if (this->storage_ == nullptr)
    return;
  auto &rules = this->storage_->event_rules;
  if (rules.entries != nullptr) {
    for (size_t i = 0; i < rules.capacity; ++i)
      rules.entries[i].~EventRule();
    RAMAllocator<EventRule> allocator;
    allocator.deallocate(rules.entries, rules.capacity);
  }
  const size_t bytes = this->storage_->allocated_bytes;
  this->storage_->~Storage();
  RAMAllocator<uint8_t> allocator;
  allocator.deallocate(reinterpret_cast<uint8_t *>(this->storage_), bytes);
  this->storage_ = nullptr;
}

void RuntimeController::setup() {
  (void) this->allocate_storage_();
  if (this->config_error_) {
    ESP_LOGE(TAG, "Runtime Controller configuration or storage error; refusing to run");
    this->mark_failed();
    return;
  }
  {
    Transaction transaction(*this);
    const ResolvedPolicies old_policies = this->resolved_policies_;
    const uint32_t old_mask = this->generic_activity_mask_;
#ifdef USE_RUNTIME_CONTROLLER_VOIP
    if (this->voip_ != nullptr && !this->voip_callback_registered_) {
      this->voip_callback_registered_ = true;
      this->voip_->add_on_state_callback([this](voip_stack::CallState) { this->on_voip_event(); });
    }
#endif
#ifdef USE_RUNTIME_CONTROLLER_VOIP
    (void) this->sync_voip_activity_(this->capture_voip_activity_());
#endif
    (void) this->apply_derived_activities_();
    this->apply_generic_outputs_();
    this->commit_outputs_("setup", old_mask, old_policies);
  }
  if (this->storage_->pending_actions.empty() && this->storage_->pending_events.empty())
    this->disable_loop();
}

void RuntimeController::loop() {
  if (this->storage_ == nullptr || this->config_error_ || this->dispatching_)
    return;
  this->drain_pending_actions_();
  this->drain_pending_events_();
#ifdef USE_RUNTIME_CONTROLLER_VOIP
  // Do not let reconciliation overtake captured observations in the queue.
  if (this->storage_->pending_events.empty())
    this->on_voip_event();
#endif
  if (this->storage_->pending_actions.empty() && this->storage_->pending_events.empty())
    this->disable_loop();
}

void RuntimeController::dump_config() {
  ESP_LOGCONFIG(TAG, "Runtime Controller:");
  if (this->storage_ == nullptr) {
    ESP_LOGE(TAG, "  Runtime storage unavailable; configuration failed");
    return;
  }
  ESP_LOGCONFIG(TAG, "  Activities: %u/%u", static_cast<unsigned>(this->activity_count_),
                static_cast<unsigned>(MAX_ACTIVITIES));
  ESP_LOGCONFIG(TAG, "  Actions: %u/%u", static_cast<unsigned>(this->action_count_),
                static_cast<unsigned>(MAX_ACTIONS));
  ESP_LOGCONFIG(TAG, "  Event rules: %u/%u", static_cast<unsigned>(this->event_rule_count_),
                static_cast<unsigned>(this->storage_->static_rules != nullptr ? this->event_rule_count_
                                                                           : this->storage_->event_rules.size()));
  ESP_LOGCONFIG(TAG, "  Event updates: %u/%u", static_cast<unsigned>(this->event_update_count_),
                static_cast<unsigned>(this->storage_->event_updates.size()));
  ESP_LOGCONFIG(TAG, "  Derived activities: %u/%u", static_cast<unsigned>(this->derived_activity_count_),
                static_cast<unsigned>(this->storage_->derived_activities.size()));
  ESP_LOGCONFIG(TAG, "  Storage: %u bytes in %s RAM",
                static_cast<unsigned>(this->storage_->allocated_bytes + this->storage_->event_rules.size() * sizeof(EventRule)),
                this->storage_in_psram_ ? "external" : "internal");
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  ESP_LOGCONFIG(TAG, "  Debug: %s", YESNO(this->debug_));
#else
  ESP_LOGCONFIG(TAG, "  Debug: compiled out");
#endif
  ESP_LOGCONFIG(TAG, "  Config valid: %s", YESNO(!this->config_error_));
#ifdef USE_RUNTIME_CONTROLLER_VOIP
  ESP_LOGCONFIG(TAG, "  VoIP observer: %s", this->voip_ != nullptr ? "configured" : "missing");
#endif
}

void RuntimeController::mark_config_error_() { this->config_error_ = true; }

void RuntimeController::observe_event(const char *name) {
  if (!this->allocate_storage_())
    return;
  if (this->storage_->pending_events.size() == 16 && !this->dispatching_)
    this->drain_pending_events_();
  (void) this->enqueue_event_(name);
}

void RuntimeController::observe_activity(const char *name, bool active) {
  if (!this->allocate_storage_())
    return;
  if (this->storage_->pending_events.size() == 16 && !this->dispatching_)
    this->drain_pending_events_();
  (void) this->enqueue_activity_update_(name, active);
}

#ifdef USE_RUNTIME_CONTROLLER_PRESENTATION_PRIORITY
void RuntimeController::set_activity_presentation_priority(const char *activity, int16_t priority) {
  if (!this->allocate_storage_())
    return;
  int index = this->find_activity_(activity);
  if (index < 0) {
    this->mark_config_error_();
    return;
  }
  this->storage_->presentation_priorities[index] = priority;
  this->presentation_priority_mask_ |= this->storage_->activities[index].bit;
}
#endif

void RuntimeController::add_activity(const char *name, int16_t priority, bool initial) {
  if (!this->allocate_storage_())
    return;
  if (name == nullptr || name[0] == '\0')
    return;
  if (this->activity_count_ >= this->storage_->activities.size()) {
    ESP_LOGE(TAG, "Cannot add activity '%s': maximum %u activities reached", name,
             static_cast<unsigned>(MAX_ACTIVITIES));
    this->mark_config_error_();
    return;
  }
  ActivityConfig activity;
  activity.name = name;
  activity.bit = 1u << this->activity_count_;
  activity.priority = priority;
  activity.active = initial;
  this->storage_->activities[this->activity_count_++] = activity;
}

void RuntimeController::set_activity_group(const char *activity_name, const char *group) {
  if (!this->allocate_storage_())
    return;
  int index = this->find_activity_(activity_name);
  if (index < 0 || group == nullptr || group[0] == '\0')
    return;
  this->storage_->activities[index].group = group;
}

void RuntimeController::add_activity_policy(const char *activity_name, const char *policy, const char *value) {
  if (!this->allocate_storage_())
    return;
  int index = this->find_activity_(activity_name);
  if (index < 0) {
    ESP_LOGE(TAG, "Cannot add policy '%s': unknown activity '%s'", policy != nullptr ? policy : "-",
             activity_name != nullptr ? activity_name : "-");
    return;
  }
  auto &activity = this->storage_->activities[index];
  if (activity.policy_count >= MAX_ACTIVITY_POLICIES) {
    ESP_LOGE(TAG, "Cannot add policy '%s' to activity '%s': maximum %u policies reached",
             policy != nullptr ? policy : "-", activity_name, static_cast<unsigned>(MAX_ACTIVITY_POLICIES));
    this->mark_config_error_();
    return;
  }
  activity.policies[activity.policy_count++] = PolicyValue{policy, value};
}

void RuntimeController::add_action_trigger(const char *name, Trigger<> *trigger) {
  if (!this->allocate_storage_())
    return;
  if (name == nullptr || name[0] == '\0' || trigger == nullptr)
    return;
  if (this->action_count_ >= this->storage_->actions.size()) {
    ESP_LOGE(TAG, "Cannot add action '%s': maximum %u actions reached", name, static_cast<unsigned>(MAX_ACTIONS));
    this->mark_config_error_();
    return;
  }
  this->storage_->actions[this->action_count_++] = NamedAction{name, trigger};
}

void RuntimeController::add_event_trigger(const char *name, Trigger<> *trigger) {
  if (!this->allocate_storage_())
    return;
  if (name == nullptr || name[0] == '\0' || trigger == nullptr)
    return;
  if (this->event_trigger_count_ >= this->storage_->event_triggers.size()) {
    ESP_LOGE(TAG, "Cannot add event trigger '%s': maximum %u triggers reached", name,
             static_cast<unsigned>(MAX_ACTIONS));
    this->mark_config_error_();
    return;
  }
  this->storage_->event_triggers[this->event_trigger_count_++] = NamedAction{name, trigger};
}

#ifdef USE_RUNTIME_CONTROLLER_VOIP
void RuntimeController::on_voip_event() {
  if (this->storage_ == nullptr || this->config_error_)
    return;
  // Capture each callback's state now. Re-reading the live phone when draining
  // would collapse a queued ringing -> idle pair into two idle observations.
  const uint8_t index = this->capture_voip_activity_();
  if (this->dispatching_ || (!this->storage_->pending_events.empty() && !this->draining_pending_events_)) {
    (void) this->enqueue_voip_activity_(index);
    if (!this->dispatching_)
      this->drain_pending_events_();
    return;
  }
  this->process_voip_activity_(index);
}

void RuntimeController::process_voip_activity_(uint8_t index) {
  if (index == this->last_voip_activity_index_)
    return;
  Transaction transaction(*this);
  const uint32_t old_mask = this->generic_activity_mask_;
  const ResolvedPolicies old_policies = this->resolved_policies_;
  if (!this->sync_voip_activity_(index))
    return;
  (void) this->apply_derived_activities_();
  this->apply_generic_outputs_();
  this->commit_outputs_("voip_event", old_mask, old_policies);
}

#endif

void RuntimeController::event(const char *name) {
  if (this->storage_ == nullptr || this->config_error_ || name == nullptr || name[0] == '\0')
    return;
  if (this->dispatching_ || (!this->storage_->pending_events.empty() && !this->draining_pending_events_)) {
    (void) this->enqueue_event_(name);
    if (!this->dispatching_)
      this->drain_pending_events_();
    return;
  }
  Transaction transaction(*this);
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_) {
    ESP_LOGI(TAG, "EVENT seq=%" PRIu32 " name=%s mask=0x%08" PRIx32, this->sequence_,
             name != nullptr ? name : "-", this->generic_activity_mask_);
  }
#endif
  const uint32_t old_mask = this->generic_activity_mask_;
  const ResolvedPolicies old_policies = this->resolved_policies_;
  bool changed = false;
  bool event_known = false;
#ifdef USE_RUNTIME_CONTROLLER_VOICE_MEDIA
  changed |= this->update_announcement_context_(name);
#endif

  for (size_t i = 0; i < this->event_rule_count_; i++) {
    const auto *static_rules = this->storage_->static_rules;
    const char *event = static_rules != nullptr ? static_rules[i].event : this->storage_->event_rules[i].event;
    const char *action = static_rules != nullptr ? static_rules[i].action : this->storage_->event_rules[i].action;
    if (!runtime_name_equal(event, name))
      continue;
    event_known = true;
    if (!this->rule_matches_(i))
      continue;
    changed |= this->apply_rule_updates_(i);
    changed |= this->apply_derived_activities_();
    if (changed) {
      this->apply_generic_outputs_();
      this->commit_outputs_(name != nullptr ? name : "event", old_mask, old_policies);
    }
    this->run_named_action_(action, name);
    this->run_event_trigger_(name);
    return;
  }

  for (size_t i = 0; i < this->event_update_count_; i++) {
    const auto &update = this->storage_->event_updates[i];
    if (runtime_name_equal(update.event, name)) {
      event_known = true;
      changed |= update.activity_index != INVALID_ACTIVITY
                     ? this->apply_activity_update_by_index_(update.activity_index, update.active)
                     : this->apply_activity_update_(update.activity, update.active);
    }
  }
  if (changed) {
    changed |= this->apply_derived_activities_();
    this->apply_generic_outputs_();
    this->commit_outputs_(name != nullptr ? name : "event", old_mask, old_policies);
  }
  int action_index = this->find_action_(name);
  if (action_index >= 0) {
    this->run_named_action_(this->storage_->actions[action_index].name);
  }
  const bool has_event_trigger = this->find_event_trigger_(name) >= 0;
  if (has_event_trigger) {
    this->run_event_trigger_(name);
  } else if (action_index < 0 && !event_known && !changed) {
    ESP_LOGW(TAG, "Ignoring unknown event '%s'", name != nullptr ? name : "-");
  }
}

void RuntimeController::set_activity(const char *name, bool active) {
  if (this->storage_ == nullptr || this->config_error_)
    return;
  if (this->dispatching_ || (!this->storage_->pending_events.empty() && !this->draining_pending_events_)) {
    (void) this->enqueue_activity_update_(name, active);
    if (!this->dispatching_)
      this->drain_pending_events_();
    return;
  }
  Transaction transaction(*this);
  const uint32_t old_mask = this->generic_activity_mask_;
  const ResolvedPolicies old_policies = this->resolved_policies_;
  bool changed = this->apply_activity_update_(name, active);
  changed |= this->apply_derived_activities_();
  if (!changed)
    return;

  this->apply_generic_outputs_();
  this->commit_outputs_(name != nullptr ? name : "set_activity", old_mask, old_policies);
}

template<typename Update>
void RuntimeController::commit_activity_updates_(const Update *updates, size_t count) {
  Transaction transaction(*this);
  const uint32_t old_mask = this->generic_activity_mask_;
  const ResolvedPolicies old_policies = this->resolved_policies_;
  bool changed = false;
  for (size_t i = 0; i < count; i++)
    changed |= this->apply_activity_update_(updates[i]);
  changed |= this->apply_derived_activities_();
  if (!changed)
    return;

  this->apply_generic_outputs_();
  this->commit_outputs_("set_activities", old_mask, old_policies);
}

void RuntimeController::set_activities(const ActivityUpdate *updates, size_t count) {
  if (this->storage_ == nullptr || this->config_error_ || updates == nullptr || count == 0)
    return;
  if (this->dispatching_ || (!this->storage_->pending_events.empty() && !this->draining_pending_events_)) {
    (void) this->enqueue_activity_updates_(updates, count);
    if (!this->dispatching_)
      this->drain_pending_events_();
    return;
  }

  this->commit_activity_updates_(updates, count);
}

void RuntimeController::request_action(const char *name) {
  if (this->storage_ == nullptr || this->config_error_)
    return;
  this->run_named_action_(name);
}

void RuntimeController::dump_state(const char *reason) {
  if (this->storage_ == nullptr)
    return;
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  ESP_LOGI(TAG, "SNAPSHOT reason=%s seq=%" PRIu32 " mask=0x%08" PRIx32,
           reason != nullptr ? reason : "-", this->sequence_, this->generic_activity_mask_);
  for (size_t i = 0; i < this->activity_count_; i++) {
    const auto &activity = this->storage_->activities[i];
    if (activity.active) {
      ESP_LOGI(TAG, "  activity %s priority=%d group=%s", activity.name != nullptr ? activity.name : "-",
               static_cast<int>(activity.priority), activity.group != nullptr ? activity.group : "-");
    }
  }
  for (size_t i = 0; i < this->resolved_policies_.value_count; i++) {
    const auto &policy = this->resolved_policies_.values[i];
    ESP_LOGI(TAG, "  policy %s=%s source=%s output=%" PRId32, policy.policy != nullptr ? policy.policy : "-",
             policy.value != nullptr ? policy.value : "-",
             policy.source_activity != nullptr ? policy.source_activity : "-",
             this->resolve_policy_output_(policy.policy, policy.value));
  }
#ifdef USE_RUNTIME_CONTROLLER_VOIP
  if (this->voip_ != nullptr) {
    ESP_LOGI(TAG, "  observed voip=%s activity=%s", this->voip_->get_call_state_str(),
             this->last_voip_activity_index_ != INVALID_ACTIVITY && this->last_voip_activity_index_ < this->activity_count_
                 ? this->storage_->activities[this->last_voip_activity_index_].name : "-");
  }
#endif
#else
  (void) reason;
#endif
}

bool RuntimeController::is_activity_active(const char *name) const {
  const int index = this->find_activity_(name);
  if (index < 0)
    return false;
  return this->storage_->activities[index].active;
}

bool RuntimeController::is_activity_active_(const char *name, uint8_t index) const {
  if (index != INVALID_ACTIVITY && static_cast<size_t>(index) < this->activity_count_)
    return this->storage_->activities[index].active;
  return this->is_activity_active(name);
}

bool RuntimeController::set_activity_value_(const char *name, bool active) {
  int index = this->find_activity_(name);
  if (index < 0) {
    ESP_LOGW(TAG, "Ignoring unknown activity '%s'", name != nullptr ? name : "-");
    return false;
  }

  return this->set_activity_value_by_index_(index, active);
}

bool RuntimeController::set_activity_value_by_index_(int index, bool active) {
  if (index < 0 || static_cast<size_t>(index) >= this->activity_count_)
    return false;
  ActivityConfig &activity = this->storage_->activities[index];
  if (activity.active == active)
    return false;
  activity.active = active;
  return true;
}

bool RuntimeController::apply_activity_update_(const char *name, bool active) {
  int index = this->find_activity_(name);
  if (index < 0) {
    ESP_LOGW(TAG, "Ignoring unknown activity '%s'", name != nullptr ? name : "-");
    return false;
  }

  return this->apply_activity_update_by_index_(index, active);
}

bool RuntimeController::apply_activity_update_(const ActivityUpdate &update) {
  if (update.index != INVALID_ACTIVITY)
    return this->apply_activity_update_by_index_(update.index, update.active);
  return this->apply_activity_update_(update.name, update.active);
}

bool RuntimeController::apply_activity_update_by_index_(int index, bool active) {
  if (index < 0 || static_cast<size_t>(index) >= this->activity_count_)
    return false;

  bool changed = false;
  ActivityConfig &activity = this->storage_->activities[index];
  if (active && activity.group != nullptr && activity.group[0] != '\0') {
    for (size_t i = 0; i < this->activity_count_; i++) {
      if (i == static_cast<size_t>(index))
        continue;
      ActivityConfig &peer = this->storage_->activities[i];
      if (runtime_name_equal(peer.group, activity.group) && peer.active) {
        peer.active = false;
        changed = true;
      }
    }
  }
  changed |= this->set_activity_value_by_index_(index, active);
  return changed;
}

void RuntimeController::commit_outputs_(const char *reason, uint32_t old_mask, const ResolvedPolicies &old_policies) {
#ifndef USE_RUNTIME_CONTROLLER_DEBUG
  (void) reason;
#endif
  if (old_mask == this->generic_activity_mask_) {
    bool policy_changed = old_policies.value_count != this->resolved_policies_.value_count;
    for (size_t i = 0; !policy_changed && i < this->resolved_policies_.value_count; i++) {
      const char *policy = this->resolved_policies_.values[i].policy;
      const char *old_value = find_policy_value(old_policies, policy, nullptr);
      const char *new_value = this->resolved_policies_.values[i].value;
      policy_changed = old_value == nullptr || new_value == nullptr || !runtime_name_equal(old_value, new_value);
    }
    if (!policy_changed)
      return;
  }

  this->sequence_++;
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_) {
    ESP_LOGI(TAG, "REDUCE seq=%" PRIu32 " reason=%s mask=0x%08" PRIx32 "->0x%08" PRIx32, this->sequence_,
             reason != nullptr ? reason : "-", old_mask, this->generic_activity_mask_);
  }
#endif
  // The enclosing transaction keeps this snapshot immutable until its effects,
  // output script and event.then finish. Nested inputs only append to the queue.
  const ResolvedPolicies new_policies = this->resolved_policies_;
  this->publish_state_outputs_();
  this->run_policy_actions_(old_policies, new_policies);
  this->publish_outputs_();
}

#ifdef USE_RUNTIME_CONTROLLER_VOIP
uint8_t RuntimeController::capture_voip_activity_() {
  if (this->storage_ == nullptr || this->voip_ == nullptr || this->voip_activity_prefix_ == nullptr ||
      this->voip_activity_prefix_[0] == '\0')
    return INVALID_ACTIVITY;
  const char *state = this->voip_->get_call_state_str();
  if (state == nullptr || state[0] == '\0')
    return INVALID_ACTIVITY;
  const size_t prefix_size = std::strlen(this->voip_activity_prefix_);
  const size_t state_size = std::strlen(state);
  if (prefix_size > 63 || state_size > 63 - prefix_size) {
    ESP_LOGE(TAG, "VoIP activity name is too long; ignoring state '%s'", state);
    return INVALID_ACTIVITY;
  }
  for (size_t index = 0; index < this->activity_count_; ++index) {
    const char *name = this->storage_->activities[index].name;
    if (name != nullptr && std::strncmp(name, this->voip_activity_prefix_, prefix_size) == 0 &&
        std::strcmp(name + prefix_size, state) == 0)
      return static_cast<uint8_t>(index);
  }
  return INVALID_ACTIVITY;
}

bool RuntimeController::sync_voip_activity_(uint8_t index) {
  if (index == this->last_voip_activity_index_)
    return false;
  bool changed = false;
  changed |= this->apply_activity_update_by_index_(this->last_voip_activity_index_, false);
  changed |= this->apply_activity_update_by_index_(index, true);

  this->last_voip_activity_index_ = index;
  return changed;
}

#endif

int RuntimeController::find_activity_(const char *name) const {
  if (this->storage_ == nullptr || name == nullptr)
    return -1;
  for (size_t i = 0; i < this->activity_count_; i++) {
    if (runtime_name_equal(this->storage_->activities[i].name, name))
      return static_cast<int>(i);
  }
  return -1;
}

int RuntimeController::find_action_(const char *name) const {
  if (this->storage_ == nullptr || name == nullptr)
    return -1;
  for (size_t i = 0; i < this->action_count_; i++) {
    if (runtime_name_equal(this->storage_->actions[i].name, name))
      return static_cast<int>(i);
  }
  return -1;
}

int RuntimeController::find_event_trigger_(const char *name) const {
  if (this->storage_ == nullptr || name == nullptr)
    return -1;
  for (size_t i = 0; i < this->event_trigger_count_; i++) {
    if (runtime_name_equal(this->storage_->event_triggers[i].name, name))
      return static_cast<int>(i);
  }
  return -1;
}

bool RuntimeController::enqueue_event_(const char *name) {
  if (name == nullptr || name[0] == '\0')
    return false;
  PendingEvent event;
  event.reset_name();
  event.update_count = 0;
  event.kind = PendingEventKind::EVENT;
  const int written = std::snprintf(event.name, sizeof(event.name), "%s", name);
  if (written < 0 || static_cast<size_t>(written) >= sizeof(event.name)) {
    ESP_LOGE(TAG, "Cannot queue event: name exceeds %u bytes", static_cast<unsigned>(sizeof(event.name) - 1));
    event.name[0] = '\0';
    return false;
  }
  if (!this->storage_->pending_events.push(event)) {
    ESP_LOGE(TAG, "Cannot queue event '%s': queue full", name);
    return false;
  }
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_)
    ESP_LOGI(TAG, "EVENT_QUEUE seq=%" PRIu32 " name=%s", this->sequence_, event.name);
#endif
  this->enable_loop_soon_any_context();
  return true;
}

bool RuntimeController::enqueue_activity_update_(const char *name, bool active) {
  ActivityUpdate update{name, active};
  return this->enqueue_activity_updates_(&update, 1);
}

bool RuntimeController::enqueue_activity_updates_(const ActivityUpdate *updates, size_t count) {
  if (updates == nullptr || count == 0)
    return false;
  PendingEvent event;
  event.reset_updates();
  event.update_count = 0;
  event.kind = PendingEventKind::SET_ACTIVITIES;
  const size_t bounded_count = count > std::size(event.updates) ? std::size(event.updates) : count;
  if (bounded_count != count) {
    ESP_LOGW(TAG, "Queued activity update truncated from %u to %u entries", static_cast<unsigned>(count),
             static_cast<unsigned>(bounded_count));
  }
  for (size_t i = 0; i < bounded_count; i++) {
    int index = updates[i].index != INVALID_ACTIVITY ? static_cast<int>(updates[i].index)
                                                     : this->find_activity_(updates[i].name);
    if (index < 0 || static_cast<size_t>(index) >= this->activity_count_) {
      ESP_LOGW(TAG, "Ignoring unknown queued activity '%s'", updates[i].name != nullptr ? updates[i].name : "-");
      continue;
    }
    // Name resolution is complete before admission. Queue only the stable
    // index; a templatable action's temporary string never escapes this call.
    event.updates[event.update_count++] = IndexedUpdate{static_cast<uint8_t>(index), updates[i].active};
  }
  if (event.update_count == 0) {
    return false;
  }
  if (!this->storage_->pending_events.push(event)) {
    ESP_LOGE(TAG, "Cannot queue activity update: queue full");
    return false;
  }
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_)
    ESP_LOGI(TAG, "SET_QUEUE seq=%" PRIu32 " count=%u", this->sequence_, static_cast<unsigned>(event.update_count));
#endif
  this->enable_loop_soon_any_context();
  return true;
}

#ifdef USE_RUNTIME_CONTROLLER_VOIP
bool RuntimeController::enqueue_voip_activity_(uint8_t index) {
  PendingEvent event;
  event.kind = PendingEventKind::VOIP_ACTIVITY;
  event.update_count = 0;
  event.voip_activity_index = index;
  if (!this->storage_->pending_events.push(event)) {
    ESP_LOGE(TAG, "Cannot queue VoIP observation: queue full");
    // Reconcile the latest phone state after draining; intermediate transitions are lost.
    this->enable_loop_soon_any_context();
    return false;
  }
  this->enable_loop_soon_any_context();
  return true;
}

#endif

void RuntimeController::drain_pending_events_() {
  if (this->storage_ == nullptr || this->config_error_ || this->dispatching_ || this->draining_pending_events_)
    return;
  this->draining_pending_events_ = true;
  // Process only the batch present on entry. Events emitted by that batch stay
  // queued for the next main-loop turn, preventing recursive or cyclic rules
  // from monopolising the scheduler.
  size_t remaining = this->storage_->pending_events.size();
  while (!this->dispatching_ && !this->storage_->pending_events.empty() && remaining-- > 0) {
    PendingEvent event = this->storage_->pending_events.front();
    this->storage_->pending_events.pop();

    if (event.kind == PendingEventKind::EVENT) {
      this->event(event.name);
    } else if (event.kind == PendingEventKind::SET_ACTIVITIES) {
      this->commit_activity_updates_(event.updates.data(), event.update_count);
    }
#ifdef USE_RUNTIME_CONTROLLER_VOIP
    else {
      this->process_voip_activity_(event.voip_activity_index);
    }
#endif
  }
  this->draining_pending_events_ = false;
}

void RuntimeController::run_named_action_(const char *name, const char *source_event) {
#ifndef USE_RUNTIME_CONTROLLER_VOICE_MEDIA
  (void) source_event;
#endif
  if (name == nullptr || name[0] == '\0')
    return;
  const int action_index = this->find_action_(name);
  if (action_index < 0) {
    ESP_LOGW(TAG, "Ignoring unknown action '%s'", name);
    return;
  }
  // Always retain the stable code-generated name. A request_action template
  // passes a temporary std::string whose c_str() expires after play().
  name = this->storage_->actions[action_index].name;
#ifdef USE_RUNTIME_CONTROLLER_VOICE_MEDIA
  if (runtime_name_equal(name, "stop_announcement")) {
    // Only the profile's rejection is conditional. An explicit user action
    // keeps its normal meaning, including when it replaces a queued rejection.
    bool explicit_pending = false;
    if (this->announcement_stop_.reason == AnnouncementStopReason::NONE) {
      for (const char *pending : this->storage_->pending_actions)
        explicit_pending |= runtime_name_equal(pending, name);
    }
    if (!explicit_pending) {
      this->announcement_stop_ = AnnouncementStopContext{};
      if (runtime_name_equal(source_event, "announcement_started")) {
        this->announcement_stop_.run = this->voice_run_generation_;
        this->announcement_stop_.playback = this->announcement_generation_;
        this->announcement_stop_.reason = this->is_activity_active("va_stopping")
                                              ? AnnouncementStopReason::STOPPING
                                              : AnnouncementStopReason::PIPELINE_BUSY;
      }
    }
  }
#endif
  for (const char *pending : this->storage_->pending_actions) {
    if (runtime_name_equal(pending, name)) {
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
      if (this->debug_)
        ESP_LOGI(TAG, "ACTION_SKIP_DUP seq=%" PRIu32 " name=%s", this->sequence_, name);
#endif
      return;
    }
  }
  if (!this->storage_->pending_actions.push(name)) {
    ESP_LOGE(TAG, "Cannot queue action '%s': queue full", name);
    return;
  }
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_)
    ESP_LOGI(TAG, "ACTION_QUEUE seq=%" PRIu32 " name=%s", this->sequence_, name);
#endif
  this->enable_loop_soon_any_context();
}

void RuntimeController::execute_named_action_(const char *name) {
#ifdef USE_RUNTIME_CONTROLLER_VOICE_MEDIA
  if (runtime_name_equal(name, "stop_announcement")) {
    if (!this->announcement_stop_is_current_()) {
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
      if (this->debug_)
        ESP_LOGI(TAG, "ACTION_SKIP_STALE seq=%" PRIu32 " name=%s run=%" PRIu32 " playback=%" PRIu32,
                 this->sequence_, name, this->announcement_stop_.run, this->announcement_stop_.playback);
#endif
      return;
    }
    this->announcement_stop_.reason = AnnouncementStopReason::NONE;
  }
#endif
  int index = this->find_action_(name);
  if (index < 0) {
    ESP_LOGW(TAG, "Ignoring unknown queued action '%s'", name != nullptr ? name : "-");
    return;
  }
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_)
    ESP_LOGI(TAG, "ACTION_RUN seq=%" PRIu32 " name=%s", this->sequence_, this->storage_->actions[index].name);
#endif
  this->storage_->actions[index].trigger->trigger();
}

#ifdef USE_RUNTIME_CONTROLLER_VOICE_MEDIA
bool RuntimeController::update_announcement_context_(const char *event) {
  auto &stop = this->announcement_stop_;
  if (runtime_name_equal(event, "va_start") || runtime_name_equal(event, "announcement_started")) {
    if (runtime_name_equal(event, "va_start"))
      ++this->voice_run_generation_;
    else
      ++this->announcement_generation_;
    if (stop.reason != AnnouncementStopReason::NONE)
      stop.reason = AnnouncementStopReason::INVALID;
    return false;
  }
  if (stop.run != this->voice_run_generation_ || stop.playback != this->announcement_generation_)
    return false;
  if ((runtime_name_equal(event, "media_idle") || runtime_name_equal(event, "media_paused") || runtime_name_equal(event, "media_playing")) &&
      this->is_activity_active("announcement"))
    stop.drained = true;
  if (runtime_name_equal(event, "va_responding") && stop.reason == AnnouncementStopReason::PIPELINE_BUSY &&
      !this->is_activity_active("va_barging") && !this->is_activity_active("va_stopping")) {
    // Playback can precede the deferred public VA phase. Adopt its observed
    // completion too, even if a very short response has already drained.
    stop.reason = AnnouncementStopReason::ADOPTED;
    if (stop.drained)
      return this->apply_activity_update_("va_response_drained", true);
  }
  return false;
}

bool RuntimeController::announcement_stop_is_current_() const {
  const auto &stop = this->announcement_stop_;
  if (stop.reason == AnnouncementStopReason::NONE)
    return true;
  if (stop.reason == AnnouncementStopReason::ADOPTED || stop.reason == AnnouncementStopReason::INVALID ||
      stop.run != this->voice_run_generation_ || stop.playback != this->announcement_generation_ ||
      !this->is_activity_active("announcement"))
    return false;
  const bool stopping = this->is_activity_active("va_stopping");
  const bool barging = this->is_activity_active("va_barging");
  if (stop.reason == AnnouncementStopReason::STOPPING && !stopping)
    return false;
  if (stop.reason == AnnouncementStopReason::PIPELINE_BUSY &&
      !this->is_activity_active("va_start_requested") && !this->is_activity_active("va_starting") &&
      !this->is_activity_active("va_listening") && !this->is_activity_active("va_thinking") && !barging)
    return false;
  // Source automations intentionally defer reduction until their synchronous
  // user actions finish. Inspect only observations that supersede this stop;
  // do not reorder the two queues or execute unrelated events early.
  for (const auto &pending : this->storage_->pending_events) {
    if (pending.kind != PendingEventKind::EVENT)
      continue;
    const char *event = pending.name;
    if (runtime_name_equal(event, "va_start") || runtime_name_equal(event, "announcement_started") || runtime_name_equal(event, "media_idle") ||
        runtime_name_equal(event, "media_paused") || runtime_name_equal(event, "media_playing") || runtime_name_equal(event, "va_idle") ||
        runtime_name_equal(event, "va_error") || runtime_name_equal(event, "va_client_disconnected") || runtime_name_equal(event, "voice_stop"))
      return false;
    if (runtime_name_equal(event, "va_responding") && !stopping && !barging)
      return false;
  }
  return true;
}
#endif

void RuntimeController::drain_pending_actions_() {
  // Newly queued actions run on the next loop turn. This preserves FIFO order
  // while ensuring self-referential automations cannot spin forever here.
  size_t remaining = this->storage_->pending_actions.size();
  while (!this->storage_->pending_actions.empty() && remaining-- > 0) {
    const char *name = this->storage_->pending_actions.front();
    this->storage_->pending_actions.pop();
    this->execute_named_action_(name);
  }
}

void RuntimeController::run_event_trigger_(const char *name) {
  const int index = this->find_event_trigger_(name);
  if (index < 0)
    return;
#ifdef USE_RUNTIME_CONTROLLER_DEBUG
  if (this->debug_)
    ESP_LOGI(TAG, "EVENT_THEN seq=%" PRIu32 " name=%s", this->sequence_, this->storage_->event_triggers[index].name);
#endif
  // Called inside the input's transaction. Its named action has already been
  // queued, and nested events cannot run until this trigger has returned.
  this->storage_->event_triggers[index].trigger->trigger();
}

}  // namespace esphome::runtime_controller
