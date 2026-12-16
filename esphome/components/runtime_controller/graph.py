# From https://github.com/n-IA-hane/esphome-runtime-controller
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

"""Validate activity dependencies and calculate the storage layout used by the emitter."""

from typing import NamedTuple

import esphome.config_validation as cv
from esphome.const import CONF_NAME, CONF_THEN

from .const import (
    CONF_ACTION, CONF_ACTIONS, CONF_ACTIVATE, CONF_ACTIVITY_PREFIX, CONF_ALL, CONF_ALL_ACTIVE,
    CONF_ANY, CONF_ANY_ACTIVE, CONF_AUTO_EVENTS, CONF_CASES, CONF_DEACTIVATE, CONF_FEATURES,
    CONF_INITIAL, CONF_LED, CONF_NONE, CONF_NONE_ACTIVE, CONF_OBSERVE, CONF_ON_CHANGE,
    CONF_OUTPUT, CONF_OUTPUTS, CONF_POLICIES, CONF_PRESENTATION, CONF_PRIORITIES, CONF_STATES,
    CONF_VALUE, CONF_VALUES, CONF_VOIP, CONF_VOIP_STACK, CONF_WHEN,
)
from .profiles import (
    _as_list, _has_presentation, _merged_led_states, _merged_runtime_config, _voip_states,
)


class StorageCapacities(NamedTuple):
    activities: int
    actions: int
    event_triggers: int
    auto_events: int
    derived: int
    policy_value_actions: int
    policy_outputs: int
    policy_change_triggers: int
    policy_global_outputs: int
    led_states: int


def event_rules(event):
    """Explicit cases run first, followed by the event's own assignments or action."""
    yield from event.get(CONF_CASES, ())
    if event.get(CONF_ACTIVATE) or event.get(CONF_DEACTIVATE) or event.get(CONF_ACTION):
        yield event


def voip_activities(config, profile_full):
    if profile_full and CONF_VOIP_STACK in config[CONF_OBSERVE]:
        yield from ((f"voip:{name}", activity) for name, activity in _voip_states(config).items())
    if CONF_VOIP in config:
        voip = config[CONF_VOIP]
        yield from ((voip[CONF_ACTIVITY_PREFIX] + name, activity) for name, activity in voip[CONF_STATES].items())


def ordered_activities(voip_rows, activities):
    """One index order for emitted activities and immutable rule references."""
    return [*voip_rows, *activities.items()]


def storage_capacities(config, ordered, activities, derived, events):
    policies = config[CONF_POLICIES]
    values = [value for policy in policies.values() for value in policy[CONF_VALUES].values()]
    led = config[CONF_OUTPUTS].get(CONF_LED)
    return StorageCapacities(
        len(ordered), len(config[CONF_ACTIONS]),
        sum(CONF_THEN in event for event in events.values()),
        len(activities) if config[CONF_AUTO_EVENTS] else 0, len(derived),
        sum(isinstance(value, dict) and CONF_THEN in value for value in values),
        sum(isinstance(value, int) or CONF_VALUE in value for value in values),
        sum(CONF_ON_CHANGE in policy for policy in policies.values()),
        sum(CONF_OUTPUT in policy for policy in policies.values()),
        len(_merged_led_states(led)) if led is not None else 0,
    )


def _validate_activity_names(config, profile_full, activities, generated_voip_names):
    if not profile_full and CONF_FEATURES in config:
        raise cv.Invalid(
            "runtime_controller features requires profile: full_voice_voip"
        )
    if not profile_full and CONF_VOIP_STACK in config[CONF_OBSERVE]:
        raise cv.Invalid(
            "observe.voip_stack requires profile: full_voice_voip; use the voip block for custom state mappings"
        )
    if CONF_VOIP in config:
        if profile_full and CONF_VOIP_STACK in config[CONF_OBSERVE]:
            raise cv.Invalid(
                "runtime_controller cannot configure both profile observe.voip_stack and voip"
            )
        voip_conf = config[CONF_VOIP]
        if voip_conf[CONF_STATES] and not voip_conf[CONF_ACTIVITY_PREFIX]:
            raise cv.Invalid(
                "runtime_controller voip activity_prefix must not be empty"
            )
    oversized_voip_names = [
        name for name in generated_voip_names if len(name.encode("utf-8")) > 63
    ]
    if oversized_voip_names:
        raise cv.Invalid(
            "runtime_controller VoIP activity names must fit in 63 UTF-8 bytes: "
            + ", ".join(sorted(oversized_voip_names))
        )
    collisions = generated_voip_names & set(activities)
    if collisions:
        raise cv.Invalid(
            "runtime_controller duplicate VoIP activities: "
            + ", ".join(sorted(collisions))
        )

    activity_names = set(activities) | generated_voip_names
    if len(activity_names) > 32:
        raise cv.Invalid(
            f"runtime_controller supports at most 32 activities, got {len(activity_names)}"
        )
    if any(not str(name).strip() for name in activity_names):
        raise cv.Invalid("runtime_controller activity names must not be empty")
    return activity_names


def _validate_groups_and_derived(activities, groups, derived, activity_names):
    group_owner: dict[str, str] = {}
    for group, members in groups.items():
        if not group.strip():
            raise cv.Invalid("runtime_controller group names must not be empty")
        for activity in members:
            if activity not in activity_names:
                raise cv.Invalid(
                    f"runtime_controller group '{group}' references unknown activity '{activity}'"
                )
            previous = group_owner.setdefault(activity, group)
            if previous != group:
                raise cv.Invalid(
                    f"runtime_controller activity '{activity}' belongs to multiple groups: '{previous}', '{group}'"
                )

    for group, members in groups.items():
        initial = [
            name
            for name in set(members)
            if activities.get(name, {}).get(CONF_INITIAL, False)
        ]
        if len(initial) > 1:
            raise cv.Invalid(
                f"runtime_controller group '{group}' has multiple initially active members"
            )
    if len(derived) > 16:
        raise cv.Invalid(
            f"runtime_controller supports at most 16 derived activities, got {len(derived)}"
        )
    derived_names = [item[CONF_NAME] for item in derived]
    if len(set(derived_names)) != len(derived_names):
        raise cv.Invalid("runtime_controller derived activity targets must be unique")
    grouped_derived = set(derived_names) & set(group_owner)
    if grouped_derived:
        raise cv.Invalid(
            "runtime_controller derived activities cannot belong to exclusive groups: "
            + ", ".join(sorted(grouped_derived))
        )
    unknown_targets = set(derived_names) - activity_names
    if unknown_targets:
        raise cv.Invalid(
            "runtime_controller derived targets are unknown: "
            + ", ".join(sorted(unknown_targets))
        )
    derived_graph: dict[str, set[str]] = {}
    for item in derived:
        when = item.get(CONF_WHEN, {})
        refs = (
            list(when.get(CONF_ANY_ACTIVE, []))
            + list(when.get(CONF_ALL_ACTIVE, []))
            + list(when.get(CONF_NONE_ACTIVE, []))
        )
        if any(
            len(when.get(key, [])) > 8
            for key in (CONF_ANY_ACTIVE, CONF_ALL_ACTIVE, CONF_NONE_ACTIVE)
        ):
            raise cv.Invalid(
                f"runtime_controller derived activity '{item[CONF_NAME]}' has more than 8 conditions"
            )
        unknown = set(refs) - activity_names
        if unknown:
            raise cv.Invalid(
                f"runtime_controller derived activity '{item[CONF_NAME]}' references unknown activities: "
                + ", ".join(sorted(unknown))
            )
        derived_graph[item[CONF_NAME]] = set(refs) & set(derived_names)

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(name: str) -> None:
        if name in visiting:
            raise cv.Invalid(
                f"runtime_controller derived activity cycle includes '{name}'"
            )
        if name in visited:
            return
        visiting.add(name)
        for dependency in derived_graph.get(
            name, ()
        ):  # pragma: no branch - bounded graph
            visit(dependency)
        visiting.remove(name)
        visited.add(name)

    for name in derived_graph:
        visit(name)


def _validate_events(config, events, activity_names, capacities):
    action_names = set(config[CONF_ACTIONS])
    if any(not name.strip() for name in action_names):
        raise cv.Invalid("runtime_controller action names must not be empty")
    if any(not name.strip() for name in events):
        raise cv.Invalid("runtime_controller event names must not be empty")
    oversized_event_names = [name for name in events if len(name.encode("utf-8")) > 47]
    if oversized_event_names:
        raise cv.Invalid(
            "runtime_controller event names must fit in 47 UTF-8 bytes: "
            + ", ".join(sorted(oversized_event_names))
        )
    event_then_names = {
        name for name, event_conf in events.items() if CONF_THEN in event_conf
    }
    action_collisions = event_then_names & action_names
    if action_collisions:
        raise cv.Invalid(
            "runtime_controller event 'then' names must not collide with top-level actions: "
            + ", ".join(sorted(action_collisions))
        )
    event_rule_count = 0
    for event_name, event_conf in events.items():
        for rule in event_rules(event_conf):
            event_rule_count += 1
            refs = (
                _as_list(rule.get(CONF_ANY, []))
                + _as_list(rule.get(CONF_ALL, []))
                + _as_list(rule.get(CONF_NONE, []))
                + _as_list(rule.get(CONF_ACTIVATE, []))
                + _as_list(rule.get(CONF_DEACTIVATE, []))
            )
            unknown = set(refs) - activity_names
            if unknown:
                raise cv.Invalid(
                    f"runtime_controller event '{event_name}' references unknown activities: "
                    + ", ".join(sorted(unknown))
                )
            if any(
                len(_as_list(rule.get(key, []))) > 8
                for key in (CONF_ANY, CONF_ALL, CONF_NONE)
            ):
                raise cv.Invalid(
                    f"runtime_controller event '{event_name}' has more than 8 conditions"
                )
            if (
                len(_as_list(rule.get(CONF_ACTIVATE, [])))
                + len(_as_list(rule.get(CONF_DEACTIVATE, [])))
                > 16
            ):
                raise cv.Invalid(
                    f"runtime_controller event '{event_name}' has more than 16 updates in one rule"
                )
            action = rule.get(CONF_ACTION, "")
            if action and action not in action_names:
                raise cv.Invalid(
                    f"runtime_controller event '{event_name}' references unknown action '{action}'"
                )
    if event_rule_count > 64:
        raise cv.Invalid(
            f"runtime_controller supports at most 64 event rules, got {event_rule_count}"
        )
    if capacities.actions > 16:
        raise cv.Invalid(
            f"runtime_controller supports at most 16 actions, got {len(action_names)}"
        )
    event_triggers = capacities.event_triggers
    if event_triggers > 16:
        raise cv.Invalid(
            f"runtime_controller supports at most 16 event triggers, got {event_triggers}"
        )


def _validate_policies(config, all_activity_configs, capacities):
    policy_names: set[str] = set()
    for activity in all_activity_configs:
        policies = activity.get(CONF_POLICIES, {})
        if len(policies) > 8:
            raise cv.Invalid(
                "runtime_controller supports at most 8 policies per activity"
            )
        empty_policy = next((name for name in policies if not name.strip()), None)
        if empty_policy is not None:
            raise cv.Invalid("runtime_controller policy names must not be empty")
        empty_value = next(
            (value for value in policies.values() if not value.strip()), None
        )
        if empty_value is not None:
            raise cv.Invalid("runtime_controller policy values must not be empty")
        policy_names.update(policies)
    if len(policy_names) > 8:
        raise cv.Invalid(
            f"runtime_controller supports at most 8 resolved policies, got {len(policy_names)}"
        )

    configured_policies = config[CONF_POLICIES]
    if _has_presentation(config):
        available = {item.get(CONF_POLICIES, {}).get(CONF_PRESENTATION) for item in all_activity_configs}
        requested = set(config.get(CONF_PRESENTATION, {}).get(CONF_PRIORITIES, {}))
        requested.update(configured_policies.get(CONF_PRESENTATION, {}).get(CONF_VALUES, {}))
        missing = requested - available
        if missing:
            raise cv.Invalid("Presentation states have no observed or configured activity: "
                             + ", ".join(sorted(missing)))
    if any(not policy.strip() for policy in configured_policies):
        raise cv.Invalid("runtime_controller configured policy names must not be empty")
    if any(
        not value.strip()
        for policy_conf in configured_policies.values()
        for value in policy_conf[CONF_VALUES]
    ):
        raise cv.Invalid(
            "runtime_controller configured policy values must not be empty"
        )
    if capacities.policy_global_outputs > 8:
        raise cv.Invalid(
            "runtime_controller supports at most 8 policy global outputs, "
            f"got {capacities.policy_global_outputs}"
        )
    if capacities.policy_change_triggers > 8:
        raise cv.Invalid(
            "runtime_controller supports at most 8 policy change triggers, "
            f"got {capacities.policy_change_triggers}"
        )
    if capacities.policy_outputs > 64:
        raise cv.Invalid(
            f"runtime_controller supports at most 64 policy value outputs, got {capacities.policy_outputs}"
        )
    if capacities.policy_value_actions > 32:
        raise cv.Invalid(
            f"runtime_controller supports at most 32 policy value actions, got {capacities.policy_value_actions}"
        )
    if capacities.led_states > 32:
        raise cv.Invalid("runtime_controller supports at most 32 LED states")

def validate_runtime_controller(config):
    profile_full, activities, groups, derived, events = _merged_runtime_config(config)
    voip_rows = list(voip_activities(config, profile_full))
    ordered = ordered_activities(voip_rows, activities)
    names = _validate_activity_names(config, profile_full, activities, {name for name, _ in voip_rows})
    _validate_groups_and_derived(activities, groups, derived, names)
    capacities = storage_capacities(config, ordered, activities, derived, events)
    _validate_events(config, events, names, capacities)
    _validate_policies(config, [*activities.values(), *(value for _, value in voip_rows)], capacities)
    return config
