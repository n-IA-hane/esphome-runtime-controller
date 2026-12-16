# From https://github.com/n-IA-hane/esphome-runtime-controller
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

"""Built-in full_voice_voip profile declarations in their public activity and rule order."""

from esphome.const import CONF_NAME

from .const import (
    CONF_ACTION, CONF_ACTIVATE, CONF_ALL, CONF_ALL_ACTIVE, CONF_ANY, CONF_CASES,
    CONF_DEACTIVATE, CONF_INITIAL, CONF_POLICIES, CONF_PRIORITY, CONF_WHEN,
)


FULL_VOICE_VOIP_GROUPS = {
    "va": [
        "va_start_requested",
        "va_starting",
        "va_listening",
        "va_thinking",
        "va_responding",
        "va_barging",
        "va_stopping",
    ],
}

FULL_VOICE_VOIP_VOIP_STATES = {
    "ringing": {
        CONF_PRIORITY: 975,
        CONF_POLICIES: {
            "led_status": "voip_ringing",
            "display_status": "voip_ringing",
            "audio_policy": "duck",
            "ringtone": "play",
            "va_state": "idle",
        },
    },
    "calling": {
        CONF_PRIORITY: 974,
        CONF_POLICIES: {
            "led_status": "voip_calling",
            "display_status": "voip_calling",
            "audio_policy": "duck",
            "va_state": "idle",
        },
    },
    "remote_ringing": {
        CONF_PRIORITY: 974,
        CONF_POLICIES: {
            "led_status": "voip_remote_ringing",
            "display_status": "voip_calling",
            "audio_policy": "duck",
            "va_state": "idle",
        },
    },
    "in_call": {
        # Established calls are a persistent base state. They must dominate
        # media, but transient voice-assistant activity still needs to be
        # visible so wake/listening/thinking is not hidden by the call LED.
        CONF_PRIORITY: 700,
        CONF_POLICIES: {
            "led_status": "voip_in_call",
            "display_status": "voip_in_call",
            "audio_policy": "duck",
            "va_state": "idle",
        },
    },
}

FULL_VOICE_VOIP_ACTIVITIES = {
    "idle": {
        CONF_PRIORITY: 0,
        CONF_INITIAL: True,
        CONF_POLICIES: {
            "led_status": "idle",
            "display_status": "idle",
            "va_state": "idle",
            "va_response": "inactive",
            "audio_policy": "normal",
            "ringtone": "stop",
            "timer_alarm": "stop",
        },
    },
    "boot": {
        CONF_PRIORITY: 1000,
        CONF_POLICIES: {
            "led_status": "boot",
            "display_status": "boot",
            "va_state": "idle",
        },
    },
    "no_wifi": {
        CONF_PRIORITY: 990,
        CONF_POLICIES: {
            "led_status": "no_wifi",
            "display_status": "no_wifi",
            "va_state": "idle",
        },
    },
    "no_ha": {
        CONF_PRIORITY: 980,
        CONF_POLICIES: {
            "led_status": "no_ha",
            "display_status": "no_ha",
            "va_state": "idle",
        },
    },
    "no_va": {
        CONF_PRIORITY: 970,
        CONF_POLICIES: {
            "led_status": "no_va",
            "display_status": "no_va",
            "va_state": "idle",
        },
    },
    "both_muted": {
        CONF_PRIORITY: 660,
        CONF_POLICIES: {
            "led_status": "muted",
            "display_status": "muted",
            "va_state": "idle",
        },
    },
    "mic_muted": {
        CONF_PRIORITY: 650,
        CONF_POLICIES: {
            "led_status": "mic_muted",
            "display_status": "muted",
            "va_state": "idle",
        },
    },
    "speaker_muted": {
        CONF_PRIORITY: 640,
        CONF_POLICIES: {
            "led_status": "speaker_muted",
            "display_status": "muted",
            "va_state": "idle",
        },
    },
    "media": {
        CONF_PRIORITY: 100,
        CONF_POLICIES: {
            "led_status": "media",
            "display_status": "media",
            "audio_policy": "normal",
            "va_state": "idle",
        },
    },
    "announcement": {
        CONF_PRIORITY: 200,
        CONF_POLICIES: {
            "led_status": "media",
            "display_status": "media",
            "audio_policy": "duck",
            "va_state": "idle",
        },
    },
    "timer": {CONF_PRIORITY: 0, CONF_POLICIES: {}},
    "timer_ringing": {
        CONF_PRIORITY: 900,
        CONF_POLICIES: {
            "led_status": "timer_ringing",
            "display_status": "timer_ringing",
            "audio_policy": "duck",
            "timer_alarm": "play",
            "va_state": "idle",
        },
    },
    "va_start_requested": {
        CONF_PRIORITY: 810,
        CONF_POLICIES: {
            "led_status": "wake",
            "display_status": "wake",
            "audio_policy": "duck",
            "va_state": "idle",
            "va_response": "inactive",
        },
    },
    "va_starting": {
        CONF_PRIORITY: 810,
        CONF_POLICIES: {
            "led_status": "wake",
            "display_status": "wake",
            "audio_policy": "duck",
            "va_state": "idle",
            "va_response": "inactive",
        },
    },
    "va_barging": {
        CONF_PRIORITY: 825,
        CONF_POLICIES: {
            "led_status": "listening",
            "display_status": "listening",
            "audio_policy": "duck",
            "va_state": "listening",
            "va_response": "inactive",
        },
    },
    "va_stopping": {CONF_PRIORITY: 0, CONF_POLICIES: {}},
    "va_run_ended": {CONF_PRIORITY: 0, CONF_POLICIES: {}},
    "va_response_drained": {CONF_PRIORITY: 0, CONF_POLICIES: {}},
    "va_listening": {
        CONF_PRIORITY: 820,
        CONF_POLICIES: {
            "led_status": "listening",
            "display_status": "listening",
            "audio_policy": "duck",
            "va_state": "listening",
            "va_response": "inactive",
        },
    },
    "va_thinking": {
        CONF_PRIORITY: 830,
        CONF_POLICIES: {
            "led_status": "thinking",
            "display_status": "thinking",
            "audio_policy": "duck",
            "va_state": "thinking",
            "va_response": "inactive",
        },
    },
    "va_responding": {
        CONF_PRIORITY: 840,
        CONF_POLICIES: {
            "led_status": "responding",
            "display_status": "responding",
            "audio_policy": "duck",
            "va_state": "responding",
            "va_response": "active",
        },
    },
}

FULL_VOICE_VOIP_DERIVED = [
    {
        CONF_NAME: "both_muted",
        CONF_WHEN: {CONF_ALL_ACTIVE: ["mic_muted", "speaker_muted"]},
    },
]


def _media_completion_event(playing):
    """Leaving an announcement preserves music state and completes the VA join."""
    event = {
        (CONF_ACTIVATE if playing else CONF_DEACTIVATE): "media",
        CONF_CASES: [
            {CONF_ALL: ["va_stopping"], CONF_DEACTIVATE: ["announcement"]},
            {CONF_ALL: ["va_barging"], CONF_DEACTIVATE: ["announcement"]},
            {
                CONF_ALL: ["va_responding", "announcement", "va_run_ended"],
                CONF_DEACTIVATE: [
                    "va_responding",
                    "announcement",
                    "va_run_ended",
                    "va_response_drained",
                ],
            },
            {
                CONF_ALL: ["va_responding", "announcement"],
                CONF_ACTIVATE: "va_response_drained",
                CONF_DEACTIVATE: ["announcement"],
            },
            {CONF_ALL: ["announcement"], CONF_DEACTIVATE: ["announcement"]},
        ],
    }

    # Cases are alternatives to the default rule, not appended updates.
    key = CONF_ACTIVATE if playing else CONF_DEACTIVATE
    for case in event[CONF_CASES]:
        case[key] = (
            case.get(key, []) if isinstance(case.get(key, []), list) else [case[key]]
        ) + ["media"]
    return event


FULL_VOICE_VOIP_EVENTS = {
    "boot_start": {CONF_ACTIVATE: ["boot", "no_wifi", "no_ha"]},
    "boot_ready": {CONF_DEACTIVATE: "boot"},
    "wifi_connected": {CONF_DEACTIVATE: "no_wifi"},
    "wifi_disconnected": {CONF_ACTIVATE: "no_wifi"},
    "ha_connected": {CONF_DEACTIVATE: "no_ha"},
    "ha_disconnected": {CONF_ACTIVATE: "no_ha"},
    "va_client_connected": {CONF_DEACTIVATE: "no_va"},
    "va_client_disconnected": {
        CONF_ACTIVATE: "no_va",
        CONF_DEACTIVATE: [
            "va_start_requested",
            "va_starting",
            "va_listening",
            "va_thinking",
            "va_responding",
            "va_barging",
            "va_stopping",
            "va_run_ended",
            "va_response_drained",
        ],
    },
    "mic_muted": {CONF_ACTIVATE: "mic_muted"},
    "mic_unmuted": {CONF_DEACTIVATE: "mic_muted"},
    "speaker_muted": {CONF_ACTIVATE: "speaker_muted"},
    "speaker_unmuted": {CONF_DEACTIVATE: "speaker_muted"},
    "timer_started": {CONF_ACTIVATE: "timer"},
    "timer_stopped": {CONF_DEACTIVATE: "timer_ringing"},
    "timer_finished": {CONF_ACTIVATE: "timer_ringing"},
    "media_idle": _media_completion_event(False),
    "media_paused": _media_completion_event(False),
    "media_playing": _media_completion_event(True),
    "announcement_started": {
        CONF_ACTIVATE: "announcement",
        CONF_DEACTIVATE: "va_response_drained",
        CONF_CASES: [
            {
                CONF_ANY: [
                    "va_start_requested",
                    "va_starting",
                    "va_barging",
                    "va_listening",
                    "va_thinking",
                    "va_stopping",
                ],
                # Keep physical player truth until the stop actually drains.
                # A deferred VA phase can still adopt this response playback.
                CONF_ACTIVATE: "announcement",
                CONF_DEACTIVATE: "va_response_drained",
                CONF_ACTION: "stop_announcement",
            },
        ],
    },
    "wake_word": {
        CONF_ACTIVATE: "va_start_requested",
        CONF_ACTION: "voice_start",
        CONF_CASES: [
            {CONF_ANY: "va_start_requested"},
            {
                CONF_ALL: ["va_responding", "announcement"],
                CONF_ACTIVATE: ["va_start_requested", "va_barging"],
                CONF_DEACTIVATE: [
                    "announcement",
                    "va_responding",
                ],
                CONF_ACTION: "voice_cancel_response",
            },
            {
                CONF_ALL: ["va_responding", "va_run_ended"],
                CONF_ACTIVATE: "va_start_requested",
                CONF_DEACTIVATE: [
                    "va_responding",
                    "va_run_ended",
                    "va_response_drained",
                ],
                CONF_ACTION: "voice_cancel_pipeline",
            },
            {
                CONF_ANY: [
                    "va_starting",
                    "va_listening",
                    "va_thinking",
                    "va_responding",
                ],
                CONF_ACTIVATE: ["va_start_requested", "va_barging"],
                CONF_DEACTIVATE: [
                    "va_starting",
                    "va_listening",
                    "va_thinking",
                    "va_responding",
                ],
                CONF_ACTION: "voice_cancel_pipeline",
            },
            {CONF_ANY: ["va_barging", "va_stopping"]},
        ],
    },
    "voice_stop": {
        CONF_ACTIVATE: "va_stopping",
        CONF_DEACTIVATE: [
            "va_start_requested",
            "va_starting",
            "va_barging",
            "va_listening",
            "va_thinking",
            "va_responding",
            "announcement",
            "va_run_ended",
            "va_response_drained",
        ],
        CONF_ACTION: "voice_stop_all",
    },
    "manual_voice_toggle": {
        CONF_ACTIVATE: "va_start_requested",
        CONF_ACTION: "voice_start",
        CONF_CASES: [
            {CONF_ANY: "va_stopping"},
            {
                CONF_ALL: ["va_responding", "announcement"],
                CONF_ACTIVATE: "va_stopping",
                CONF_DEACTIVATE: [
                    "va_start_requested",
                    "va_starting",
                    "va_barging",
                    "va_listening",
                    "va_thinking",
                    "va_responding",
                    "announcement",
                ],
                CONF_ACTION: "voice_stop_all",
            },
            {
                CONF_ANY: "va_responding",
                CONF_ACTIVATE: "va_stopping",
                CONF_DEACTIVATE: [
                    "va_start_requested",
                    "va_starting",
                    "va_barging",
                    "va_listening",
                    "va_thinking",
                    "va_responding",
                ],
                CONF_ACTION: "voice_stop_pipeline",
            },
            {
                CONF_ANY: [
                    "va_start_requested",
                    "va_starting",
                    "va_barging",
                    "va_listening",
                    "va_thinking",
                ],
                CONF_ACTIVATE: "va_stopping",
                CONF_DEACTIVATE: [
                    "va_start_requested",
                    "va_starting",
                    "va_barging",
                    "va_listening",
                    "va_thinking",
                    "va_responding",
                    "announcement",
                ],
                CONF_ACTION: "voice_stop_pipeline",
            },
        ],
    },
    "va_start": {
        CONF_ACTIVATE: "va_starting",
        # A real new run cannot inherit either half of the previous response join.
        CONF_DEACTIVATE: ["va_run_ended", "va_response_drained"],
        CONF_ACTION: "cancel_response_cleanup",
        CONF_CASES: [
            {
                CONF_ANY: "va_barging",
                CONF_ACTIVATE: "va_listening",
                CONF_DEACTIVATE: ["va_barging", "va_run_ended", "va_response_drained"],
                CONF_ACTION: "cancel_response_cleanup",
            },
        ],
    },
    "va_responding": {
        CONF_ACTIVATE: "va_responding",
        CONF_CASES: [{CONF_ANY: ["va_barging", "va_stopping"]}],
    },
    "va_end": {
        CONF_DEACTIVATE: [
            "va_start_requested",
            "va_starting",
            "va_listening",
            "va_thinking",
        ],
        CONF_CASES: [
            {
                CONF_ANY: "va_barging",
                CONF_ACTIVATE: "va_start_requested",
                CONF_DEACTIVATE: [
                    "va_barging",
                    "va_responding",
                    "announcement",
                    "va_run_ended",
                    "va_response_drained",
                ],
            },
            {
                CONF_ALL: ["va_responding", "va_response_drained"],
                CONF_DEACTIVATE: [
                    "va_responding",
                    "va_run_ended",
                    "va_response_drained",
                    "announcement",
                ],
            },
            {
                CONF_ANY: "va_responding",
                CONF_ACTIVATE: ["va_responding", "va_run_ended"],
            },
        ],
    },
    "va_idle": {
        CONF_DEACTIVATE: [
            "va_start_requested",
            "va_starting",
            "va_listening",
            "va_thinking",
            "va_responding",
            "announcement",
            "va_stopping",
            "va_run_ended",
            "va_response_drained",
        ],
        CONF_CASES: [
            {
                CONF_ANY: "va_barging",
                CONF_ACTIVATE: "va_start_requested",
                CONF_DEACTIVATE: "va_barging",
            },
        ],
    },
    "va_response_done": {
        CONF_DEACTIVATE: [
            "va_responding",
            "announcement",
            "va_run_ended",
            "va_response_drained",
        ]
    },
    "va_stop_complete": {CONF_DEACTIVATE: "va_stopping"},
    "va_start_rejected": {
        CONF_DEACTIVATE: ["va_start_requested", "va_starting", "va_barging"]
    },
    "va_stop_timeout": {CONF_DEACTIVATE: ["va_barging", "va_start_requested"]},
    "va_error": {
        CONF_DEACTIVATE: [
            "va_start_requested",
            "va_starting",
            "va_listening",
            "va_thinking",
            "va_responding",
            "va_barging",
            "va_stopping",
            "va_run_ended",
            "va_response_drained",
        ]
    },
}
