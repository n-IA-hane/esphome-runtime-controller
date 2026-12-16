# From https://github.com/n-IA-hane/esphome-runtime-controller
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

"""Emit ESPHome bindings and immutable indexed rule tables from the validated graph."""

from esphome import automation
import esphome.codegen as cg
from esphome.components import wifi
from esphome.const import CONF_ID, CONF_NAME, CONF_THEN

from .const import (
    CONF_ACTION, CONF_ACTIONS, CONF_ACTIVATE, CONF_ACTIVITY_MASK, CONF_ACTIVITY_PREFIX,
    CONF_ALL, CONF_ALL_ACTIVE, CONF_ANY, CONF_ANY_ACTIVE, CONF_API, CONF_AUTO_EVENTS,
    CONF_BRIGHTNESS, CONF_COLOR, CONF_DEACTIVATE, CONF_DEBUG, CONF_EFFECT, CONF_INITIAL,
    CONF_LED, CONF_MEDIA_PLAYER, CONF_MICROPHONE_MUTE, CONF_NONE, CONF_NONE_ACTIVE,
    CONF_OBSERVE, CONF_ON_CHANGE, CONF_OUTPUT, CONF_OUTPUTS, CONF_OUTPUT_SCRIPT, CONF_POLICIES,
    CONF_PRESENTATION, CONF_PRIORITIES, CONF_PRIORITY, CONF_SEQUENCE, CONF_SPEAKER_MUTE,
    CONF_STATE_OUTPUTS, CONF_STORAGE_IN_PSRAM, CONF_TIMERS, CONF_VALUE, CONF_VALUES,
    CONF_VOICE_ASSISTANT, CONF_VOICE_PLAYBACK, CONF_VOIP, CONF_VOIP_STACK, CONF_WHEN, CONF_WIFI,
)
from .profiles import (
    SOURCE_HOOKS, _as_list, _merged_led_states, _merged_runtime_config, _resolve_color,
)
from .graph import event_rules, ordered_activities, storage_capacities, voip_activities


def _emit_static_rules(var, config, ordered, events):
    """Emit constant, indexed rules; update order preserves exclusive-group semantics."""
    prefix = f"{config[CONF_ID].id}_rules"
    indices = {name: index for index, (name, _) in enumerate(ordered)}
    rows = []
    for name, event in events.items():
        for rule in event_rules(event):
            updates = [(indices[activity], True) for activity in _as_list(rule.get(CONF_ACTIVATE, []))]
            updates += [(indices[activity], False) for activity in _as_list(rule.get(CONF_DEACTIVATE, []))]
            conditions = [_as_list(rule.get(key, [])) for key in (CONF_ANY, CONF_ALL, CONF_NONE)]
            suffix = str(len(rows))
            update_name = f"{prefix}_updates_{suffix}" if updates else "nullptr"
            condition_name = f"{prefix}_conditions_{suffix}" if any(conditions) else "nullptr"
            if updates:
                content = ", ".join(f"{{{index}, {'true' if active else 'false'}}}" for index, active in updates)
                cg.add_global(cg.RawStatement(
                    f"static constexpr runtime_controller::RuntimeController::IndexedUpdate {update_name}[] = {{{content}}};"))
            if any(conditions):
                content = ", ".join(str(indices[activity]) for group in conditions for activity in group)
                cg.add_global(cg.RawStatement(f"static constexpr uint8_t {condition_name}[] = {{{content}}};"))
            rows.append("{" + ", ".join((str(cg.safe_exp(name)), str(cg.safe_exp(rule.get(CONF_ACTION, ""))),
                         update_name, condition_name, str(len(updates)), *(str(len(group)) for group in conditions))) + "}")
    if rows:
        cg.add_global(cg.RawStatement(
            f"static constexpr runtime_controller::RuntimeController::StaticEventRule {prefix}[] = {{" + ", ".join(rows) + "};"))
        cg.add(var.set_static_event_rules(cg.RawExpression(prefix), len(rows)))


async def _configure_outputs(var, config):
    presentation = config.get(CONF_PRESENTATION, {})
    if presentation.get(CONF_PRIORITIES):
        cg.add_define("USE_RUNTIME_CONTROLLER_PRESENTATION_PRIORITY")
    if CONF_ON_CHANGE in presentation:
        cg.add_define("USE_RUNTIME_CONTROLLER_PRESENTATION_TRIGGER")
        action = presentation[CONF_ON_CHANGE]
        trigger = cg.new_Pvariable(action[automation.CONF_TRIGGER_ID],
                                   cg.TemplateArguments(cg.std_string, cg.std_string))
        cg.add(var.set_presentation_trigger(trigger))
        await automation.build_automation(
            trigger, [(cg.std_string, "previous"), (cg.std_string, "current")], action
        )
    if CONF_OUTPUT_SCRIPT in config:
        cg.add_define("USE_RUNTIME_CONTROLLER_OUTPUT_SCRIPT")
        output_script = await cg.get_variable(config[CONF_OUTPUT_SCRIPT])
        cg.add(var.set_output_script(output_script))

    state_outputs = config[CONF_STATE_OUTPUTS]
    if CONF_ACTIVITY_MASK in state_outputs:
        full_id, output = await cg.get_variable_with_full_id(
            state_outputs[CONF_ACTIVITY_MASK]
        )
        template_arg = cg.TemplateArguments(full_id.type)
        cg.add(var.set_activity_mask_output.template(template_arg)(output))
    if CONF_SEQUENCE in state_outputs:
        full_id, output = await cg.get_variable_with_full_id(
            state_outputs[CONF_SEQUENCE]
        )
        template_arg = cg.TemplateArguments(full_id.type)
        cg.add(var.set_sequence_output.template(template_arg)(output))

    outputs = config[CONF_OUTPUTS]
    if CONF_LED in outputs:
        cg.add_define("USE_RUNTIME_CONTROLLER_LED")
        led_conf = outputs[CONF_LED]
        led = await cg.get_variable(led_conf[CONF_ID])
        cg.add(var.set_led_light(led))
        for state, values in _merged_led_states(led_conf).items():
            red, green, blue = _resolve_color(values.get(CONF_COLOR, "off"))
            brightness = values.get(CONF_BRIGHTNESS, 0.0)
            effect = values.get(CONF_EFFECT, "None")
            cg.add(var.add_led_state(state, red, green, blue, brightness, effect))


async def _configure_observers(var, config, profile_full, new_component):
    if profile_full and CONF_VOIP_STACK in config[CONF_OBSERVE]:
        voip = await cg.get_variable(config[CONF_OBSERVE][CONF_VOIP_STACK])
        cg.add(var.set_voip(voip))
        cg.add(var.set_voip_activity_prefix("voip:"))
        cg.add_define("USE_RUNTIME_CONTROLLER_VOIP")

    observed = config[CONF_OBSERVE]
    source_events = any(observed.get(key) for key in SOURCE_HOOKS)
    if source_events or observed.get(CONF_WIFI) or any(
        key in observed
        for key in (CONF_MICROPHONE_MUTE, CONF_SPEAKER_MUTE, CONF_MEDIA_PLAYER)
    ):
        observer = await new_component(config["observers_id"], config)
        cg.add(observer.set_runtime(var))
        if source_events:
            cg.add_define("USE_RUNTIME_CONTROLLER_SOURCE_EVENTS")
        if observed.get(CONF_VOICE_ASSISTANT) or observed.get(CONF_TIMERS):
            cg.add_define("USE_RUNTIME_CONTROLLER_VOICE_ASSISTANT")
            source = observed.get(CONF_VOICE_ASSISTANT) or observed[CONF_TIMERS]
            cg.add(observer.set_voice_assistant(await cg.get_variable(source),
                                                CONF_VOICE_ASSISTANT in observed, CONF_TIMERS in observed))
        if observed.get(CONF_API):
            cg.add_define("USE_RUNTIME_CONTROLLER_API")
            if "api_clients" in config[CONF_STATE_OUTPUTS]:
                cg.add_define("USE_RUNTIME_CONTROLLER_API_CLIENT_OUTPUT")
                cg.add(observer.set_api_clients_output(await cg.get_variable(config[CONF_STATE_OUTPUTS]["api_clients"])))
        if observed.get(CONF_WIFI):
            wifi.request_wifi_connect_state_listener()
            cg.add_define("USE_RUNTIME_CONTROLLER_WIFI")
            cg.add(observer.set_wifi(wifi.wifi_ns.global_wifi_component))
        for key, setter in (
            (CONF_MICROPHONE_MUTE, "set_microphone_mute"),
            (CONF_SPEAKER_MUTE, "set_speaker_mute"),
            (CONF_MEDIA_PLAYER, "set_media_player"),
        ):
            if key in observed:
                cg.add_define(
                    "USE_RUNTIME_CONTROLLER_MEDIA_PLAYER"
                    if key == CONF_MEDIA_PLAYER
                    else f"USE_RUNTIME_CONTROLLER_{key.upper()}"
                )
                cg.add(getattr(observer, setter)(await cg.get_variable(observed[key])))

    if CONF_VOIP in config:
        voip_conf = config[CONF_VOIP]
        voip = await cg.get_variable(voip_conf[CONF_ID])
        cg.add(var.set_voip(voip))
        cg.add(var.set_voip_activity_prefix(voip_conf[CONF_ACTIVITY_PREFIX]))
        cg.add_define("USE_RUNTIME_CONTROLLER_VOIP")


def _configure_activities(var, config, activities, voip_rows, ordered, groups, derived_activities):
    for name, activity in ordered:
        cg.add(
            var.add_activity(
                name,
                activity.get(CONF_PRIORITY, 0),
                activity.get(CONF_INITIAL, False),
            )
        )
        for policy, value in activity.get(CONF_POLICIES, {}).items():
            cg.add(var.add_activity_policy(name, policy, value))

    for group, group_activities in groups.items():
        for activity in group_activities:
            cg.add(var.set_activity_group(activity, group))

    presentation = config.get(CONF_PRESENTATION, {})
    if presentation.get(CONF_PRIORITIES):
        candidates = dict(activities)
        candidates.update(voip_rows)
        for name, activity in candidates.items():
            state = activity.get(CONF_POLICIES, {}).get(CONF_PRESENTATION)
            if state in presentation[CONF_PRIORITIES]:
                cg.add(var.set_activity_presentation_priority(name, presentation[CONF_PRIORITIES][state]))

    if config[CONF_AUTO_EVENTS]:
        for name in activities:
            cg.add(var.add_event_activity(name, name, True))

    for derived in derived_activities:
        cg.add(var.add_derived_activity(derived[CONF_NAME]))
        when = derived.get(CONF_WHEN, {})
        for activity in when.get(CONF_ANY_ACTIVE, []):
            cg.add(var.add_derived_any_active(activity))
        for activity in when.get(CONF_ALL_ACTIVE, []):
            cg.add(var.add_derived_all_active(activity))
        for activity in when.get(CONF_NONE_ACTIVE, []):
            cg.add(var.add_derived_none_active(activity))


async def _bind_triggers(var, config, events):
    for name, event_conf in events.items():
        if CONF_THEN in event_conf:
            trigger = cg.new_Pvariable(
                event_conf[CONF_THEN][automation.CONF_TRIGGER_ID],
                cg.TemplateArguments(),
            )
            cg.add(var.add_event_trigger(name, trigger))
            await automation.build_automation(trigger, [], event_conf[CONF_THEN])

    for name, action_conf in config[CONF_ACTIONS].items():
        trigger = cg.new_Pvariable(
            action_conf[automation.CONF_TRIGGER_ID], cg.TemplateArguments()
        )
        cg.add(var.add_action_trigger(name, trigger))
        await automation.build_automation(trigger, [], action_conf)

    for policy, policy_conf in config[CONF_POLICIES].items():
        if CONF_OUTPUT in policy_conf:
            full_id, output = await cg.get_variable_with_full_id(
                policy_conf[CONF_OUTPUT]
            )
            template_arg = cg.TemplateArguments(full_id.type)
            cg.add(var.add_policy_global_output.template(template_arg)(policy, output))
        if CONF_ON_CHANGE in policy_conf:
            trigger = cg.new_Pvariable(
                policy_conf[CONF_ON_CHANGE][automation.CONF_TRIGGER_ID],
                cg.TemplateArguments(cg.int32),
            )
            cg.add(var.set_policy_change_trigger(policy, trigger))
            await automation.build_automation(
                trigger, [(cg.int32, "value")], policy_conf[CONF_ON_CHANGE]
            )
        for value, action_conf in policy_conf[CONF_VALUES].items():
            if isinstance(action_conf, int):
                cg.add(var.add_policy_output(policy, value, action_conf))
                continue
            if CONF_VALUE in action_conf:
                cg.add(var.add_policy_output(policy, value, action_conf[CONF_VALUE]))
            if CONF_THEN in action_conf:
                trigger = cg.new_Pvariable(
                    action_conf[automation.CONF_TRIGGER_ID], cg.TemplateArguments()
                )
                cg.add(var.add_policy_value_trigger(policy, value, trigger))
                await automation.build_automation(trigger, [], action_conf)


async def emit_runtime(config, new_component):
    var = await new_component(config[CONF_ID], config)
    profile_full, activities, groups, derived_activities, events = _merged_runtime_config(config)
    if ("stop_announcement" in config[CONF_ACTIONS]
            and "va_responding" in activities and "announcement" in activities
            and config.get(CONF_VOICE_PLAYBACK, "media_player") == "media_player"):
        cg.add_define("USE_RUNTIME_CONTROLLER_VOICE_MEDIA")
    voip_rows = list(voip_activities(config, profile_full))
    ordered = ordered_activities(voip_rows, activities)
    capacities = storage_capacities(config, ordered, activities, derived_activities, events)
    cg.add(var.set_event_rule_capacity(0))
    cg.add(var.set_storage_capacities(cg.RawExpression(
        "runtime_controller::RuntimeController::StorageCapacities{" + ", ".join(map(str, capacities)) + "}")))
    cg.add(var.set_storage_in_psram(config[CONF_STORAGE_IN_PSRAM]))
    cg.add(var.set_debug(config[CONF_DEBUG]))
    if config[CONF_DEBUG]:
        cg.add_define("USE_RUNTIME_CONTROLLER_DEBUG")
    await _configure_outputs(var, config)
    await _configure_observers(var, config, profile_full, new_component)
    _configure_activities(var, config, activities, voip_rows, ordered, groups, derived_activities)
    _emit_static_rules(var, config, ordered, events)
    await _bind_triggers(var, config, events)
