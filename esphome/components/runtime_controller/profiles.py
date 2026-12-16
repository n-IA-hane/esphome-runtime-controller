# From https://github.com/n-IA-hane/esphome-runtime-controller
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

"""Built-in runtime profiles, presentation shorthand and ordered configuration overrides."""

from copy import deepcopy

import esphome.config_validation as cv
from esphome.const import CONF_NAME, CONF_THEN
from esphome.core import Lambda

from .const import (
    CONF_ACTION, CONF_ACTIONS, CONF_ACTIVATE, CONF_ACTIVITIES, CONF_ALL, CONF_ANY, CONF_API,
    CONF_CASES, CONF_DEACTIVATE, CONF_DERIVED_ACTIVITIES, CONF_EVENTS, CONF_FEATURES,
    CONF_GROUPS, CONF_MICROPHONE_MUTE, CONF_MICRO_WAKE_WORD, CONF_NONE,
    CONF_OBSERVE, CONF_OBSERVER_BINDINGS, CONF_ON_CHANGE, CONF_POLICIES, CONF_PRESENTATION,
    CONF_PRESET, CONF_PROFILE, CONF_SPEAKER_MUTE, CONF_STATES, CONF_TIMERS,
    CONF_VALUES, CONF_VOICE_ASSISTANT, CONF_VOICE_PLAYBACK, CONF_WIFI,
    PROFILE_FULL_VOICE_VOIP, PROFILE_PRESENTATION,
)

from .full_voice_voip import (
    FULL_VOICE_VOIP_ACTIVITIES, FULL_VOICE_VOIP_DERIVED, FULL_VOICE_VOIP_EVENTS,
    FULL_VOICE_VOIP_GROUPS, FULL_VOICE_VOIP_VOIP_STATES,
)


PRESENTATION_NAMES = (
    "idle", "music", "announcement", "ringing", "calling", "remote_ringing",
    "call", "wake", "listening", "thinking", "responding", "timer", "error",
    "boot", "no_wifi", "no_ha", "no_va", "muted", "mic_muted", "speaker_muted",
)
PRESENTATION_ALIASES = {
    "media": "music", "voip_ringing": "ringing", "voip_calling": "calling",
    "voip_remote_ringing": "remote_ringing", "voip_in_call": "call",
    "timer_ringing": "timer",
}

# Public ESPHome trigger names and the existing reducer events they represent.
SOURCE_HOOKS = {
    CONF_VOICE_ASSISTANT: {
        "on_start": "va_start", "on_listening": "va_listening",
        "on_stt_vad_end": "va_thinking", "on_intent_progress": "va_responding",
        "on_tts_start": "va_responding", "on_end": "va_end", "on_idle": "va_idle",
        "on_tts_stream_end": "va_tts_stream_end",
        "on_error": "va_error", "on_client_connected": "va_client_connected",
        "on_client_disconnected": "va_client_disconnected",
    },
    CONF_MICRO_WAKE_WORD: {"on_wake_word_detected": "wake_word"},
    CONF_TIMERS: {
        "on_timer_started": "timer_started", "on_timer_cancelled": "timer_cancelled",
        "on_timer_finished": "timer_finished", "on_timer_updated": "timer_updated",
    },
    CONF_API: {"on_client_connected": "api_connected", "on_client_disconnected": "api_disconnected"},
}

LED_POLICY = "led_status"


COLOR_NAMES = {
    "off": (0.0, 0.0, 0.0),
    "black": (0.0, 0.0, 0.0),
    "red": (1.0, 0.0, 0.0),
    "orange": (1.0, 0.5, 0.0),
    "yellow": (1.0, 1.0, 0.0),
    "green": (0.0, 1.0, 0.0),
    "blue": (0.0, 0.0, 1.0),
    "violet": (0.55, 0.15, 1.0),
}

LED_PRESETS = {
    "none": {},
    "ws2812_ring": {
        "idle": {"color": "off", "effect": "None", "brightness": 0.0},
        "muted": {"color": "red", "effect": "Slow Pulse", "brightness": 0.4},
        "mic_muted": {"color": "red", "effect": "None", "brightness": 0.3},
        "speaker_muted": {"color": "orange", "effect": "None", "brightness": 0.3},
        "wake": {"color": "red", "effect": "Spin", "brightness": 0.7},
        "listening": {"color": "red", "effect": "Spin", "brightness": 0.7},
        "thinking": {"color": "yellow", "effect": "Spin", "brightness": 0.7},
        "responding": {"color": "blue", "effect": "None", "brightness": 1.0},
        "voip_ringing": {"color": "red", "effect": "Ringing", "brightness": 1.0},
        "voip_calling": {"color": "orange", "effect": "Calling", "brightness": 1.0},
        "voip_remote_ringing": {
            "color": "orange",
            "effect": "Ringing",
            "brightness": 1.0,
        },
        "voip_in_call": {
            "color": [0.3, 0.69, 0.31],
            "effect": "None",
            "brightness": 1.0,
        },
        "error": {"color": "red", "effect": "None", "brightness": 0.7},
        "media": {"color": "green", "effect": "Spin", "brightness": 1.0},
        "boot": {"color": "red", "effect": "None", "brightness": 0.6},
        "no_wifi": {"color": "orange", "effect": "Blink", "brightness": 0.7},
        "no_ha": {"color": "blue", "effect": "Blink", "brightness": 0.6},
        "no_va": {"color": "violet", "effect": "Blink", "brightness": 0.6},
        "timer_ringing": {"color": "yellow", "effect": "Fast Pulse", "brightness": 1.0},
    },
    "rgb_single": {
        "idle": {"color": "off", "effect": "None", "brightness": 0.0},
        "muted": {"color": "red", "effect": "Slow Pulse", "brightness": 0.4},
        "mic_muted": {"color": "red", "effect": "None", "brightness": 0.3},
        "speaker_muted": {"color": "orange", "effect": "None", "brightness": 0.3},
        "wake": {"color": "red", "effect": "None", "brightness": 0.7},
        "listening": {"color": "red", "effect": "None", "brightness": 0.7},
        "thinking": {"color": "yellow", "effect": "Fast Pulse", "brightness": 1.0},
        "responding": {"color": [0.3, 0.3, 0.7], "effect": "None", "brightness": 0.6},
        "voip_ringing": {"color": "red", "effect": "Ringing", "brightness": 1.0},
        "voip_calling": {"color": "orange", "effect": "Calling", "brightness": 1.0},
        "voip_remote_ringing": {
            "color": "orange",
            "effect": "Ringing",
            "brightness": 1.0,
        },
        "voip_in_call": {"color": "green", "effect": "None", "brightness": 1.0},
        "error": {"color": "red", "effect": "None", "brightness": 0.7},
        "media": {"color": "green", "effect": "Slow Pulse", "brightness": 1.0},
        "boot": {"color": "red", "effect": "None", "brightness": 0.6},
        "no_wifi": {"color": "orange", "effect": "Blink", "brightness": 0.7},
        "no_ha": {"color": "blue", "effect": "Blink", "brightness": 0.6},
        "no_va": {"color": "violet", "effect": "Blink", "brightness": 0.6},
        "timer_ringing": {"color": "yellow", "effect": "Fast Pulse", "brightness": 1.0},
    },
}

LED_PRESETS["spotpear_rgb"] = {
    **LED_PRESETS["rgb_single"],
    "wake": {"color": "red", "effect": "Slow Pulse", "brightness": 0.7},
    "listening": {"color": "red", "effect": "Slow Pulse", "brightness": 0.7},
    "thinking": {"color": "yellow", "effect": "Fast Pulse", "brightness": 0.7},
    "responding": {"color": "blue", "effect": "None", "brightness": 1.0},
    "media": {"color": "green", "effect": "Slow Pulse", "brightness": 1.0},
}

def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _resolve_color(value):
    if isinstance(value, str):
        return COLOR_NAMES[value]
    return tuple(value)


def _merged_led_states(led_conf):
    states = {
        name: dict(values)
        for name, values in LED_PRESETS[led_conf[CONF_PRESET]].items()
    }
    for name, override in led_conf[CONF_STATES].items():
        merged = states.get(name, {}).copy()
        merged.update(override)
        states[name] = merged
    return states


PROFILE_FEATURES = ("voice_assistant", "media_player", "timers")


def _selected_profile(config):
    """Select declarative rules only; adapters and hardware remain package-owned."""
    features = set(config.get(CONF_FEATURES, PROFILE_FEATURES))
    activities = dict(FULL_VOICE_VOIP_ACTIVITIES)
    if "voice_assistant" not in features:
        activities = {
            k: v
            for k, v in activities.items()
            if not k.startswith("va_") and k != "no_va"
        }
    if "media_player" not in features:
        activities = {
            k: v for k, v in activities.items() if k not in ("media", "announcement")
        }
    if "timers" not in features:
        activities = {
            k: v for k, v in activities.items() if k not in ("timer", "timer_ringing")
        }
    names = set(activities)
    events = {}
    for name, event in FULL_VOICE_VOIP_EVENTS.items():
        if "voice_assistant" not in features and (
            name.startswith("va_")
            or name in ("wake_word", "manual_voice_toggle", "voice_stop", "voice_quiet")
        ):
            continue
        if "media_player" not in features and (
            name.startswith("media_") or name == "announcement_started"
        ):
            continue
        if "timers" not in features and name.startswith("timer_"):
            continue

        def select_rule(rule):
            if set(_as_list(rule.get(CONF_ALL, []))) - names:
                return None
            selected = dict(rule)
            for key in (CONF_ANY, CONF_ALL, CONF_NONE, CONF_ACTIVATE, CONF_DEACTIVATE):
                if key in selected:
                    selected[key] = [x for x in _as_list(selected[key]) if x in names]
            if CONF_ANY in rule and not selected[CONF_ANY]:
                return None
            return selected

        selected = select_rule(event)
        if selected is not None:
            if CONF_CASES in event:
                selected[CONF_CASES] = [
                    r
                    for case in event[CONF_CASES]
                    if (r := select_rule(case)) is not None
                ]
            # An optional wake-only start action leaves manual controls silent.
            if (name == "wake_word" and selected.get(CONF_ACTION) == "voice_start"
                    and "wake_voice_start" in config.get(CONF_ACTIONS, {})):
                selected[CONF_ACTION] = "wake_voice_start"
            events[name] = selected
    playback = config.get(CONF_VOICE_PLAYBACK)
    if playback == "none" and "va_end" in events:
        # No source can report output completion. The public pipeline end is
        # sufficient; waiting for player/stream callbacks would never finish.
        events["va_end"] = deepcopy(events["va_end"])
        for case in events["va_end"].get(CONF_CASES, []):
            if case.get(CONF_ANY) == ["va_responding"]:
                case.pop(CONF_ACTIVATE, None)
                case[CONF_DEACTIVATE] = ["va_responding", "va_run_ended", "va_response_drained"]
    if playback in ("speaker", "none"):
        # An independently observed player still owns its music/announcement
        # state, but cannot complete direct-speaker VA output.
        for name, playing in (("media_idle", False), ("media_paused", False), ("media_playing", True)):
            if name in events:
                events[name] = {CONF_DEACTIVATE: ["announcement"]}
                if playing:
                    events[name][CONF_ACTIVATE] = "media"
                else:
                    events[name][CONF_DEACTIVATE].append("media")
    if playback == "speaker" and "va_responding" in names:
        events["va_tts_stream_end"] = {
            CONF_CASES: [
                {CONF_ANY: ["va_barging", "va_stopping"]},
                {
                    CONF_ALL: ["va_responding", "va_run_ended"],
                    CONF_DEACTIVATE: ["va_responding", "va_run_ended", "va_response_drained"],
                },
                {CONF_ANY: "va_responding", CONF_ACTIVATE: "va_response_drained"},
            ],
        }
    groups = {
        k: [x for x in v if x in names] for k, v in FULL_VOICE_VOIP_GROUPS.items()
    }
    return activities, groups, list(FULL_VOICE_VOIP_DERIVED), events


def _prepare_presentation(config):
    """Expand natural triggers into existing policy actions before validation."""
    if not isinstance(config, dict):
        return config
    config = deepcopy(config)
    triggers = {name: config.pop(f"on_{name}") for name in PRESENTATION_NAMES
                if f"on_{name}" in config}
    if triggers:
        policy = config.setdefault(CONF_POLICIES, {}).setdefault(CONF_PRESENTATION, {})
        values = policy.setdefault(CONF_VALUES, {})
        for name, actions in triggers.items():
            if name in values:
                raise cv.Invalid(f"Duplicate presentation binding for {name}")
            values[name] = actions
        config.setdefault(CONF_PRESENTATION, {})
    if "on_state_change" in config:
        presentation = config.setdefault(CONF_PRESENTATION, {})
        if CONF_ON_CHANGE in presentation:
            raise cv.Invalid("Duplicate presentation on_state_change binding")
        presentation[CONF_ON_CHANGE] = config.pop("on_state_change")
    if (CONF_PROFILE not in config and config.get(CONF_OBSERVE)
            and not any(config.get(key) for key in (
                CONF_ACTIVITIES, CONF_GROUPS, CONF_DERIVED_ACTIVITIES, CONF_EVENTS,
            ))):
        config[CONF_PROFILE] = PROFILE_PRESENTATION
    if config.get(CONF_PROFILE) == PROFILE_PRESENTATION and CONF_FEATURES not in config:
        observed = config.get(CONF_OBSERVE, {})
        config[CONF_FEATURES] = [name for name in PROFILE_FEATURES if observed.get(name)]
    bindings = []
    for source, hooks in SOURCE_HOOKS.items():
        if not config.get(CONF_OBSERVE, {}).get(source):
            continue
        for hook, event in hooks.items():
            action = {"event": event}
            if source == CONF_API:
                action["text"] = Lambda("return client_info;")
            elif source == CONF_TIMERS:
                action["text"] = Lambda("return timer.id;")
            if hook == "on_intent_progress":
                action["enabled"] = Lambda("return !x.empty();")
            bindings.append({"source": source, "hook": hook,
                             "automation": {CONF_THEN: [{"runtime_controller.source_event": action}]}})
    if bindings:
        config[CONF_OBSERVER_BINDINGS] = bindings
    return config


def _has_presentation(config):
    return config.get(CONF_PROFILE) == PROFILE_PRESENTATION or CONF_PRESENTATION in config


def _with_presentation(activities, *, simple=False):
    result = deepcopy(activities)
    for name, activity in result.items():
        policies = activity.setdefault(CONF_POLICIES, {})
        value = policies.get(LED_POLICY)
        if value is not None:
            policies[CONF_PRESENTATION] = (
                "announcement" if name == "announcement"
                else PRESENTATION_ALIASES.get(value, value)
            )
        if simple:
            activity[CONF_POLICIES] = {
                key: value for key, value in policies.items()
                if key in (CONF_PRESENTATION, LED_POLICY, "display_status")
            }
    return result


def _presentation_profile(config):
    """Observe facts without requesting voice/media control operations."""
    activities, groups, derived, events = _selected_profile(config)
    observed = config[CONF_OBSERVE]
    remove = {"boot"}
    for source, activity in ((CONF_WIFI, "no_wifi"), ("api", "no_ha"),
                             (CONF_MICROPHONE_MUTE, "mic_muted"),
                             (CONF_SPEAKER_MUTE, "speaker_muted")):
        if not observed.get(source):
            remove.add(activity)
    if not (observed.get(CONF_MICROPHONE_MUTE) and observed.get(CONF_SPEAKER_MUTE)):
        remove.add("both_muted")
    activities = {k: v for k, v in activities.items() if k not in remove}
    names = set(activities)
    groups = {k: [v for v in values if v in names] for k, values in groups.items()}
    derived = [v for v in derived if v[CONF_NAME] in names]
    filtered = {}
    for name, event in events.items():
        if name in ("wake_word", "manual_voice_toggle", "voice_stop", "voice_quiet"):
            continue
        event = deepcopy(event)
        for rule in [event, *event.get(CONF_CASES, [])]:
            rule.pop(CONF_ACTION, None)
            for key in (CONF_ANY, CONF_ALL, CONF_NONE, CONF_ACTIVATE, CONF_DEACTIVATE):
                if key in rule:
                    rule[key] = [v for v in _as_list(rule[key]) if v in names]
        filtered[name] = event
    return _with_presentation(activities, simple=True), groups, derived, filtered


def _voip_states(config):
    if _has_presentation(config):
        return _with_presentation(FULL_VOICE_VOIP_VOIP_STATES,
                                  simple=config.get(CONF_PROFILE) == PROFILE_PRESENTATION)
    return FULL_VOICE_VOIP_VOIP_STATES


def _merged_runtime_config(config):
    profile_full = config.get(CONF_PROFILE) in (PROFILE_FULL_VOICE_VOIP, PROFILE_PRESENTATION)
    base_activities, base_groups, base_derived, base_events = (
        _presentation_profile(config) if config.get(CONF_PROFILE) == PROFILE_PRESENTATION
        else _selected_profile(config) if profile_full else ({}, {}, [], {})
    )
    activities = dict(base_activities)
    activities.update(config[CONF_ACTIVITIES])
    groups = {key: list(value) for key, value in base_groups.items()}
    for group, values in config[CONF_GROUPS].items():
        groups.setdefault(group, []).extend(values)
    derived = list(base_derived) + list(config[CONF_DERIVED_ACTIVITIES])
    events = dict(base_events)
    events.update(config[CONF_EVENTS])
    if _has_presentation(config):
        activities = _with_presentation(activities)
    return profile_full, activities, groups, derived, events
