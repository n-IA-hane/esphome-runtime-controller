# From https://github.com/n-IA-hane/esphome-runtime-controller
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

"""Native ESPHome Runtime Controller configuration, actions and conditions."""

from esphome import automation
import esphome.codegen as cg
import esphome.config_validation as cv
import esphome.final_validate as fv
from esphome.components import globals as globals_component, light, media_player, script, switch
from esphome.const import CONF_ID, CONF_NAME, CONF_THEN

from .codegen import emit_runtime
from .const import (
    CONF_ACTION, CONF_ACTIONS, CONF_ACTIVATE, CONF_ACTIVE, CONF_ACTIVITIES, CONF_ACTIVITY,
    CONF_ACTIVITY_MASK, CONF_ACTIVITY_PREFIX, CONF_ALL, CONF_ALL_ACTIVE, CONF_ANY,
    CONF_ANY_ACTIVE, CONF_API, CONF_AUTO_EVENTS, CONF_BRIGHTNESS, CONF_CASES, CONF_COLOR,
    CONF_DEACTIVATE, CONF_DEBUG, CONF_DERIVED_ACTIVITIES, CONF_DUMP, CONF_EFFECT, CONF_EVENT,
    CONF_EVENTS, CONF_FEATURES, CONF_GROUPS, CONF_INITIAL, CONF_LED, CONF_MEDIA_PLAYER,
    CONF_MICROPHONE_MUTE, CONF_MICRO_WAKE_WORD, CONF_NONE, CONF_NONE_ACTIVE, CONF_OBSERVE,
    CONF_OBSERVER_BINDINGS, CONF_ON_CHANGE, CONF_OUTPUT, CONF_OUTPUTS, CONF_OUTPUT_SCRIPT,
    CONF_POLICIES, CONF_PRESENTATION, CONF_PRESET, CONF_PRIORITIES, CONF_PRIORITY, CONF_PROFILE,
    CONF_REASON, CONF_SEQUENCE, CONF_SET, CONF_SPEAKER_MUTE, CONF_STATES, CONF_STATE_OUTPUTS,
    CONF_STORAGE_IN_PSRAM, CONF_TIMERS, CONF_VALUE, CONF_VALUES, CONF_VOICE_ASSISTANT,
    CONF_VOICE_PLAYBACK, CONF_VOIP, CONF_VOIP_STACK, CONF_WHEN, CONF_WIFI,
    PROFILE_FULL_VOICE_VOIP, PROFILE_PRESENTATION,
)
from .profiles import (
    COLOR_NAMES, LED_PRESETS, PRESENTATION_NAMES, PROFILE_FEATURES, SOURCE_HOOKS,
    _prepare_presentation,
)
from .graph import validate_runtime_controller


CODEOWNERS = ["@n-IA-hane"]
DEPENDENCIES = []

runtime_controller_ns = cg.esphome_ns.namespace("runtime_controller")
RuntimeController = runtime_controller_ns.class_("RuntimeController", cg.Component)
RuntimeNetworkObservers = runtime_controller_ns.class_(
    "RuntimeNetworkObservers", cg.Component
)
SourceEventAction = runtime_controller_ns.class_(
    "SourceEventAction", automation.Action, cg.Parented.template(RuntimeNetworkObservers)
)
VoiceAssistant = cg.esphome_ns.namespace("voice_assistant").class_("VoiceAssistant", cg.Component)
MicroWakeWord = cg.esphome_ns.namespace("micro_wake_word").class_("MicroWakeWord", cg.Component)
VoipStack = cg.esphome_ns.namespace("voip_stack").class_("VoipStack", cg.Component)
EventAction = runtime_controller_ns.class_(
    "EventAction", automation.Action, cg.Parented.template(RuntimeController)
)
SetActivityAction = runtime_controller_ns.class_(
    "SetActivityAction", automation.Action, cg.Parented.template(RuntimeController)
)
SetActivitiesAction = runtime_controller_ns.class_(
    "SetActivitiesAction", automation.Action, cg.Parented.template(RuntimeController)
)
RequestActionAction = runtime_controller_ns.class_(
    "RequestActionAction", automation.Action, cg.Parented.template(RuntimeController)
)
DumpAction = runtime_controller_ns.class_(
    "DumpAction", automation.Action, cg.Parented.template(RuntimeController)
)
IsActiveCondition = runtime_controller_ns.class_(
    "IsActiveCondition", automation.Condition, cg.Parented.template(RuntimeController)
)


def _validate_storage_in_psram(value):
    value = cv.boolean(value)
    if value:
        return cv.requires_component("psram")(value)
    return value


def _list_or_one(value_schema):
    return cv.Any(value_schema, cv.ensure_list(value_schema))


def _validate_color(value):
    if isinstance(value, str):
        key = value.lower().replace(" ", "_")
        if key not in COLOR_NAMES:
            raise cv.Invalid(f"Unknown LED color '{value}'")
        return key
    value = cv.ensure_list(cv.percentage)(value)
    if len(value) != 3:
        raise cv.Invalid("LED color list must contain red, green and blue")
    return value


LED_STATE_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_COLOR): _validate_color,
        cv.Optional(CONF_EFFECT): cv.string_strict,
        cv.Optional(CONF_BRIGHTNESS): cv.percentage,
    }
)

LED_OUTPUT_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_ID): cv.use_id(light.LightState),
        cv.Optional(CONF_PRESET, default="ws2812_ring"): cv.one_of(
            *LED_PRESETS.keys(), lower=True
        ),
        cv.Optional(CONF_STATES, default={}): cv.Schema(
            {cv.string_strict: LED_STATE_SCHEMA}
        ),
    }
)

ACTIVITY_BODY_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_PRIORITY, default=0): cv.int_range(min=-32768, max=32767),
        cv.Optional(CONF_INITIAL, default=False): cv.boolean,
        cv.Optional(CONF_POLICIES, default={}): cv.Schema(
            {cv.string_strict: cv.string_strict}
        ),
    }
)
ACTIVITIES_SCHEMA = cv.Schema({cv.string_strict: ACTIVITY_BODY_SCHEMA})
GROUPS_SCHEMA = cv.Schema({cv.string_strict: cv.ensure_list(cv.string_strict)})

ACTION_TRIGGER_SCHEMA = automation.validate_automation(single=True)
POLICY_VALUE_SCHEMA = cv.Any(
    cv.int_,
    automation.validate_automation({cv.Optional(CONF_VALUE): cv.int_}, single=True),
)
POLICY_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_OUTPUT): cv.use_id(globals_component.GlobalsComponent),
        cv.Optional(CONF_VALUES, default={}): cv.Schema(
            {cv.string_strict: POLICY_VALUE_SCHEMA}
        ),
        cv.Optional(CONF_ON_CHANGE): ACTION_TRIGGER_SCHEMA,
    }
)

EVENT_CASE_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_ANY, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_ALL, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_NONE, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_ACTIVATE, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_DEACTIVATE, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_ACTION): cv.string_strict,
    }
)
EVENT_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_ACTIVATE, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_DEACTIVATE, default=[]): _list_or_one(cv.string_strict),
        cv.Optional(CONF_ACTION): cv.string_strict,
        cv.Optional(CONF_CASES, default=[]): cv.ensure_list(EVENT_CASE_SCHEMA),
        cv.Optional(CONF_THEN): ACTION_TRIGGER_SCHEMA,
    }
)

DERIVED_ACTIVITY_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_NAME): cv.string_strict,
        cv.Optional(CONF_WHEN, default={}): cv.Schema(
            {
                cv.Optional(CONF_ANY_ACTIVE, default=[]): cv.ensure_list(
                    cv.string_strict
                ),
                cv.Optional(CONF_ALL_ACTIVE, default=[]): cv.ensure_list(
                    cv.string_strict
                ),
                cv.Optional(CONF_NONE_ACTIVE, default=[]): cv.ensure_list(
                    cv.string_strict
                ),
            }
        ),
    }
)


def _attach_source_observers(config):
    """Compose validated actions into one official Automation per source trigger.

    IDs are reserved and resolved in this component's schema before final
    validation. Source codegen then builds the combined chain exactly once.
    """
    full = fv.full_config.get()
    attachments = full.data.setdefault("runtime_controller.observer_bindings", set())
    observed = config[CONF_OBSERVE]
    if observed.get(CONF_WIFI) and CONF_WIFI not in full:
        raise cv.Invalid("observe.wifi requires the wifi component")
    if (observed.get(CONF_VOICE_ASSISTANT) and observed.get(CONF_TIMERS)
            and observed[CONF_VOICE_ASSISTANT] != observed[CONF_TIMERS]):
        raise cv.Invalid("Voice Assistant and timer observers must refer to the same component")
    if config[CONF_STATE_OUTPUTS].get("api_clients") and not observed.get(CONF_API):
        raise cv.Invalid("state_outputs.api_clients requires observe.api")
    if observed.get(CONF_VOICE_ASSISTANT):
        path = full.get_path_for_id(observed[CONF_VOICE_ASSISTANT])[:-1]
        voice = full.get_config_for_path(path)
        if "speaker" in voice:
            config[CONF_VOICE_PLAYBACK] = "speaker"
        elif (CONF_MEDIA_PLAYER in voice and observed.get(CONF_MEDIA_PLAYER) == voice[CONF_MEDIA_PLAYER]
              and "media_player" in config.get(CONF_FEATURES, PROFILE_FEATURES)):
            config[CONF_VOICE_PLAYBACK] = "media_player"
        else:
            config[CONF_VOICE_PLAYBACK] = "none"
    for binding in config.pop(CONF_OBSERVER_BINDINGS, []):
        source, hook = binding["source"], binding["hook"]
        if source == CONF_API:
            if CONF_API not in full:
                raise cv.Invalid("observe.api requires the api component")
            target = full[CONF_API]
        else:
            path = full.get_path_for_id(observed[source])[:-1]
            target = full.get_config_for_path(path)
        # Upstream explicitly rejects TTS stream hooks without speaker. The
        # target is known only after IDs have resolved in final validation.
        if hook == "on_tts_stream_end" and "speaker" not in target:
            continue
        key = (str(config[CONF_ID]), source, hook)
        if key in attachments:
            continue
        addition = binding["automation"]
        if hook in target:
            expected = SOURCE_HOOKS[source][hook]
            existing = [item.get("runtime_controller.source_event") for item in target[hook][CONF_THEN]]
            if any(isinstance(item, dict) and item.get(CONF_EVENT) == expected
                   and str(item.get(CONF_ID)) == str(config["observers_id"]) for item in existing):
                attachments.add(key)
                continue
            for item in target[hook][CONF_THEN]:
                forwarded = item.get("runtime_controller.event")
                if (isinstance(forwarded, dict)
                        and str(forwarded.get(CONF_ID)) == str(config[CONF_ID])
                        and forwarded.get(CONF_EVENT) == expected):
                    raise cv.Invalid(
                        f"{source}.{hook} already forwards {expected}; remove that forwarding "
                        f"when enabling observe.{source}"
                    )
            target[hook][CONF_THEN] = addition[CONF_THEN] + target[hook][CONF_THEN]
        else:
            target[hook] = addition
        attachments.add(key)
    # Backend selection can add completion rules after the initial validation.
    # Recheck the same bounded graph before code generation uses its capacities.
    return validate_runtime_controller(config)


CONFIG_SCHEMA = cv.All(
    cv.require_esphome_version(2026, 12, 0),
    _prepare_presentation,
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(RuntimeController),
            cv.GenerateID("observers_id"): cv.declare_id(RuntimeNetworkObservers),
            cv.Optional(CONF_DEBUG, default=False): cv.boolean,
            cv.Optional(
                CONF_STORAGE_IN_PSRAM, default=False
            ): _validate_storage_in_psram,
            cv.Optional(CONF_PROFILE): cv.one_of(PROFILE_FULL_VOICE_VOIP, PROFILE_PRESENTATION, lower=True),
            cv.Optional(CONF_PRESENTATION): cv.Schema({
                cv.Optional(CONF_PRIORITIES, default={}): cv.Schema({
                    cv.one_of(*PRESENTATION_NAMES): cv.int_range(min=-32768, max=32767),
                }),
                cv.Optional(CONF_ON_CHANGE): ACTION_TRIGGER_SCHEMA,
            }),
            cv.Optional(CONF_FEATURES): cv.ensure_list(cv.one_of(*PROFILE_FEATURES)),
            cv.Optional(CONF_OBSERVE, default={}): cv.Schema(
                {
                    cv.Optional(CONF_VOIP_STACK): cv.use_id(VoipStack),
                    cv.Optional(CONF_MEDIA_PLAYER): cv.use_id(media_player.MediaPlayer),
                    cv.Optional(CONF_VOICE_ASSISTANT): cv.use_id(VoiceAssistant),
                    cv.Optional(CONF_MICRO_WAKE_WORD): cv.use_id(MicroWakeWord),
                    cv.Optional(CONF_TIMERS): cv.use_id(VoiceAssistant),
                    cv.Optional(CONF_API, default=False): cv.boolean,
                    cv.Optional(CONF_WIFI, default=False): cv.boolean,
                    cv.Optional(CONF_MICROPHONE_MUTE): cv.use_id(switch.Switch),
                    cv.Optional(CONF_SPEAKER_MUTE): cv.use_id(switch.Switch),
                }
            ),
            cv.Optional(CONF_OBSERVER_BINDINGS, default=[]): cv.ensure_list(cv.Schema({
                cv.Required("source"): cv.one_of(*SOURCE_HOOKS),
                cv.Required("hook"): cv.string_strict,
                cv.Required("automation"): ACTION_TRIGGER_SCHEMA,
            })),
            cv.Optional(CONF_OUTPUTS, default={}): cv.Schema(
                {
                    cv.Optional(CONF_LED): LED_OUTPUT_SCHEMA,
                },
                extra=cv.ALLOW_EXTRA,
            ),
            cv.Optional(CONF_OUTPUT_SCRIPT): cv.use_id(script.Script),
            cv.Optional(CONF_STATE_OUTPUTS, default={}): cv.Schema(
                {
                    cv.Optional(CONF_ACTIVITY_MASK): cv.use_id(
                        globals_component.GlobalsComponent
                    ),
                    cv.Optional(CONF_SEQUENCE): cv.use_id(
                        globals_component.GlobalsComponent
                    ),
                    cv.Optional("api_clients"): cv.use_id(globals_component.GlobalsComponent),
                }
            ),
            cv.Optional(CONF_VOIP): cv.Schema(
                {
                    cv.Required(CONF_ID): cv.use_id(VoipStack),
                    cv.Optional(
                        CONF_ACTIVITY_PREFIX, default="voip:"
                    ): cv.string_strict,
                    cv.Optional(CONF_STATES, default={}): cv.Schema(
                        {cv.string_strict: ACTIVITY_BODY_SCHEMA}
                    ),
                }
            ),
            cv.Optional(CONF_ACTIVITIES, default={}): ACTIVITIES_SCHEMA,
            cv.Optional(CONF_GROUPS, default={}): GROUPS_SCHEMA,
            cv.Optional(CONF_AUTO_EVENTS, default=True): cv.boolean,
            cv.Optional(CONF_DERIVED_ACTIVITIES, default=[]): cv.ensure_list(
                DERIVED_ACTIVITY_SCHEMA
            ),
            cv.Optional(CONF_EVENTS, default={}): cv.Schema(
                {cv.string_strict: EVENT_SCHEMA}
            ),
            cv.Optional(CONF_ACTIONS, default={}): cv.Schema(
                {cv.string_strict: ACTION_TRIGGER_SCHEMA}
            ),
            cv.Optional(CONF_POLICIES, default={}): cv.Schema(
                {cv.string_strict: POLICY_SCHEMA}
            ),
        }
    ).extend(cv.COMPONENT_SCHEMA),
    validate_runtime_controller,
)

FINAL_VALIDATE_SCHEMA = _attach_source_observers


async def _new_component(component_id, config):
    # ESPHome uses the registering module for its public component-source label.
    var = cg.new_Pvariable(component_id)
    await cg.register_component(var, config)
    return var


async def to_code(config):
    await emit_runtime(config, _new_component)


async def _new_parented_action(config, action_id, template_arg):
    var = cg.new_Pvariable(action_id, template_arg)
    await cg.register_parented(var, config[CONF_ID])
    return var


@automation.register_action(
    "runtime_controller.source_event", SourceEventAction,
    cv.Schema({
        cv.GenerateID(): cv.use_id(RuntimeNetworkObservers),
        cv.Required("event"): cv.string_strict,
        cv.Optional("text", default=""): cv.templatable(cv.string),
        cv.Optional("enabled", default=True): cv.templatable(cv.boolean),
    }), synchronous=True,
)
async def source_event_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg)
    await cg.register_parented(var, config[CONF_ID])
    cg.add(var.set_event(config["event"]))
    cg.add(var.set_text(await cg.templatable(config["text"], args, cg.std_string)))
    cg.add(var.set_enabled(await cg.templatable(config["enabled"], args, cg.bool_)))
    return var


@automation.register_action(
    "runtime_controller.event",
    EventAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Required(CONF_EVENT): cv.templatable(cv.string),
            cv.Optional(CONF_DUMP, default=False): cv.boolean,
            cv.Optional(CONF_REASON, default=""): cv.templatable(cv.string),
        }
    ),
    synchronous=True,
)
async def event_action_to_code(config, action_id, template_arg, args):
    var = await _new_parented_action(config, action_id, template_arg)
    templ = await cg.templatable(config[CONF_EVENT], args, cg.std_string)
    cg.add(var.set_event(templ))
    cg.add(var.set_dump(config[CONF_DUMP]))
    reason = await cg.templatable(config[CONF_REASON], args, cg.std_string)
    cg.add(var.set_reason(reason))
    return var


@automation.register_action(
    "runtime_controller.set_activity",
    SetActivityAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Required(CONF_ACTIVITY): cv.templatable(cv.string),
            cv.Required(CONF_ACTIVE): cv.templatable(cv.boolean),
        }
    ),
    synchronous=True,
)
async def set_activity_action_to_code(config, action_id, template_arg, args):
    var = await _new_parented_action(config, action_id, template_arg)
    activity = await cg.templatable(config[CONF_ACTIVITY], args, cg.std_string)
    active = await cg.templatable(config[CONF_ACTIVE], args, cg.bool_)
    cg.add(var.set_activity(activity))
    cg.add(var.set_active(active))
    return var


@automation.register_action(
    "runtime_controller.set_activities",
    SetActivitiesAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Required(CONF_SET): cv.Schema({cv.string_strict: cv.boolean}),
        }
    ),
    synchronous=True,
)
async def set_activities_action_to_code(config, action_id, template_arg, args):
    var = await _new_parented_action(config, action_id, template_arg)
    for activity, active in config[CONF_SET].items():
        cg.add(var.add_activity_state(activity, active))
    return var


@automation.register_action(
    "runtime_controller.request_action",
    RequestActionAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Required(CONF_ACTION): cv.templatable(cv.string),
        }
    ),
    synchronous=True,
)
async def request_action_action_to_code(config, action_id, template_arg, args):
    var = await _new_parented_action(config, action_id, template_arg)
    action = await cg.templatable(config[CONF_ACTION], args, cg.std_string)
    cg.add(var.set_action(action))
    return var


@automation.register_action(
    "runtime_controller.dump",
    DumpAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Optional(CONF_REASON, default="manual"): cv.templatable(cv.string),
        }
    ),
    synchronous=True,
)
async def dump_action_to_code(config, action_id, template_arg, args):
    var = await _new_parented_action(config, action_id, template_arg)
    reason = await cg.templatable(config[CONF_REASON], args, cg.std_string)
    cg.add(var.set_reason(reason))
    return var


@automation.register_condition(
    "runtime_controller.is_active",
    IsActiveCondition,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(RuntimeController),
            cv.Required(CONF_ACTIVITY): cv.templatable(cv.string),
        }
    ),
)
async def is_active_condition_to_code(config, condition_id, template_arg, args):
    var = cg.new_Pvariable(condition_id, template_arg)
    await cg.register_parented(var, config[CONF_ID])
    activity = await cg.templatable(config[CONF_ACTIVITY], args, cg.std_string)
    cg.add(var.set_activity(activity))
    return var
