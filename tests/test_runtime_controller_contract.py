#!/usr/bin/env python3
"""Contracts for deterministic bounded runtime reduction."""

from functools import cache
import importlib.util
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "esphome" / "components" / "runtime_controller"


@cache
def _load_component_module():
    spec = importlib.util.spec_from_file_location(
        "runtime_controller_external", COMPONENT / "__init__.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _minimal_config(module):
    return {
        module.const.CONF_ACTIVITIES: {},
        module.const.CONF_GROUPS: {},
        module.const.CONF_DERIVED_ACTIVITIES: [],
        module.const.CONF_EVENTS: {},
        module.const.CONF_ACTIONS: {},
        module.const.CONF_POLICIES: {},
        module.const.CONF_OBSERVE: {},
        module.const.CONF_OUTPUTS: {},
        module.const.CONF_AUTO_EVENTS: True,
    }


def test_derived_activities_resolve_to_a_fixed_point() -> None:
    cpp = (COMPONENT / "runtime_controller.cpp").read_text(encoding="utf-8")
    body = cpp[
        cpp.index("bool RuntimeController::apply_derived_activities_()") : cpp.index(
            "\nvoid RuntimeController::publish_outputs_()"
        )
    ]
    assert "for (size_t pass = 0; pass < this->derived_activity_count_; pass++)" in body
    assert "if (!pass_changed)" in body


def test_removed_policies_reset_outputs() -> None:
    cpp = (COMPONENT / "runtime_controller.cpp").read_text(encoding="utf-8")
    body = cpp[
        cpp.index("void RuntimeController::run_policy_actions_(") : cpp.index(
            "\nvoid RuntimeController::apply_led_state_"
        )
    ]
    assert "find_policy_value(new_policies, policy, nullptr) == nullptr" in body
    assert "apply_change(policy, nullptr);" in body
    assert 'value != nullptr ? value : "(unset)"' in body


@pytest.mark.parametrize(("changes", "message"), [
    ({"activities": {"a": {}, "b": {}}, "derived_activities": [
        {"name": "a", "when": {"all_active": ["b"]}},
        {"name": "b", "when": {"all_active": ["a"]}},
    ]}, "derived activity cycle"),
    ({"events": {"go": {"activate": ["absent"]}}}, "references unknown activities"),
    ({"activities": {str(i): {} for i in range(33)}}, "at most 32 activities"),
    ({"activities": {str(i): {"policies": {str(i): "on"}} for i in range(9)}}, "8 resolved policies"),
    ({"policies": {"p": {"values": {str(i): i for i in range(65)}}}}, "64 policy value outputs"),
    ({"policies": {"p": {"values": {str(i): {"then": {}} for i in range(33)}}}}, "32 policy value actions"),
])
def test_schema_rejects_unknown_overflowing_and_cyclic_graphs(changes, message):
    module = _load_component_module()
    config = {**_minimal_config(module), **changes}
    with pytest.raises(module.cv.Invalid, match=message):
        module.graph.validate_runtime_controller(config)


def test_policy_table_validation_counts_only_bounded_bindings() -> None:
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_POLICIES] = {
        f"policy_{index}": {module.const.CONF_VALUES: {}} for index in range(9)
    }

    # Policy declarations without a global output or on_change trigger do not
    # consume either of the two eight-entry C++ binding arrays.
    assert module.graph.validate_runtime_controller(config) is config

    config[module.const.CONF_POLICIES] = {
        f"policy_{index}": {module.const.CONF_VALUES: {}, module.const.CONF_OUTPUT: object()}
        for index in range(9)
    }
    with pytest.raises(module.cv.Invalid, match="policy global outputs"):
        module.graph.validate_runtime_controller(config)

    config[module.const.CONF_POLICIES] = {
        f"policy_{index}": {module.const.CONF_VALUES: {}, module.const.CONF_ON_CHANGE: object()}
        for index in range(9)
    }
    with pytest.raises(module.cv.Invalid, match="policy change triggers"):
        module.graph.validate_runtime_controller(config)


def test_queued_templates_are_canonicalized_and_drained_in_bounded_batches() -> None:
    cpp = (COMPONENT / "runtime_controller.cpp").read_text(encoding="utf-8")
    header = (COMPONENT / "runtime_controller.h").read_text(encoding="utf-8")

    assert "changed |= this->apply_activity_update_(updates[i]);" in cpp
    # Names have already been resolved before admission; retaining their
    # pointers in every payload defeats the compact queue's memory contract.
    assert "std::array<IndexedUpdate, 16> updates;" in header
    assert "IndexedUpdate{static_cast<uint8_t>(index), updates[i].active}" in cpp
    assert "name = this->storage_->actions[action_index].name;" in cpp
    assert "bool draining_pending_events_{false};" in header
    assert (
        "this->drain_pending_events_();"
        in cpp[cpp.index("void RuntimeController::loop()") :]
    )


def test_schema_rejects_names_that_cannot_fit_runtime_buffers() -> None:
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_EVENTS] = {"e" * 48: {}}
    with pytest.raises(module.cv.Invalid, match="47 UTF-8 bytes"):
        module.graph.validate_runtime_controller(config)

    config = _minimal_config(module)
    config[module.const.CONF_VOIP] = {
        module.const.CONF_ACTIVITY_PREFIX: "p" * 63,
        module.const.CONF_STATES: {"state": {}},
    }
    with pytest.raises(module.cv.Invalid, match="63 UTF-8 bytes"):
        module.graph.validate_runtime_controller(config)


@pytest.mark.parametrize(
    ("policies", "message"),
    [({"": "normal"}, "policy names"), ({"audio": ""}, "policy values")],
)
def test_schema_rejects_empty_policy_names_and_values(policies, message) -> None:
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_ACTIVITIES] = {
        "idle": {
            module.const.CONF_PRIORITY: 0,
            module.const.CONF_INITIAL: True,
            module.const.CONF_POLICIES: policies,
        }
    }
    with pytest.raises(module.cv.Invalid, match=message):
        module.graph.validate_runtime_controller(config)


@pytest.mark.parametrize(
    ("policies", "message"),
    [
        ({"": {"values": {}}}, "configured policy names"),
        ({"audio": {"values": {"": 0}}}, "configured policy values"),
    ],
)
def test_schema_rejects_empty_configured_policy_bindings(policies, message) -> None:
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_POLICIES] = policies
    with pytest.raises(module.cv.Invalid, match=message):
        module.graph.validate_runtime_controller(config)


def test_no_second_dead_reducer_implementation_is_shipped() -> None:
    header = (COMPONENT / "runtime_controller_state.h").read_text(encoding="utf-8")
    state_cpp = (COMPONENT / "runtime_controller_state.cpp").read_text(encoding="utf-8")
    runtime_cpp = (COMPONENT / "runtime_controller.cpp").read_text(encoding="utf-8")

    assert "GenericActivity" not in header
    assert "reduce_generic_activities" not in state_cpp
    assert runtime_cpp.count("struct PolicyWinner") == 1


def test_manual_stop_blocks_restart_until_va_end() -> None:
    module = _load_component_module()
    toggle = module.profiles.FULL_VOICE_VOIP_EVENTS["manual_voice_toggle"]
    active_pipeline_case = next(
        case
        for case in toggle[module.const.CONF_CASES]
        if "va_listening" in case.get(module.const.CONF_ANY, [])
    )
    assert active_pipeline_case[module.const.CONF_ACTIVATE] == "va_stopping"
    assert active_pipeline_case[module.const.CONF_ACTION] == "voice_stop_pipeline"

    va_end = module.profiles.FULL_VOICE_VOIP_EVENTS["va_end"]
    assert "va_stopping" not in va_end[module.const.CONF_DEACTIVATE]
    assert (
        module.profiles.FULL_VOICE_VOIP_EVENTS["va_stop_complete"][module.const.CONF_DEACTIVATE]
        == "va_stopping"
    )

    # A second toggle while teardown is pending is deliberately a no-op.
    stopping_case = next(
        case
        for case in toggle[module.const.CONF_CASES]
        if "va_stopping" in case.get(module.const.CONF_ANY, [])
    )
    assert module.const.CONF_ACTION not in stopping_case

    for package_name in ("voice.yaml",):
        package = (ROOT / "packages" / "runtime_controller" / package_name).read_text(
            encoding="utf-8"
        )
        assert "github://n-IA-hane/esphome-intercom/packages/features/voice/runtime.yaml@main" in package
        assert "runtime_voice_transition" not in package  # No second adapter implementation.


def test_remote_ringing_keeps_outgoing_call_outputs_active() -> None:
    module = _load_component_module()
    calling = module.profiles.FULL_VOICE_VOIP_VOIP_STATES["calling"][module.const.CONF_POLICIES]
    remote = module.profiles.FULL_VOICE_VOIP_VOIP_STATES["remote_ringing"][module.const.CONF_POLICIES]

    assert remote["display_status"] == calling["display_status"] == "voip_calling"
    assert remote["audio_policy"] == calling["audio_policy"] == "duck"
    assert remote["led_status"] == "voip_remote_ringing"

    for preset in ("ws2812_ring", "rgb_single"):
        led = module.profiles.LED_PRESETS[preset][remote["led_status"]]
        assert led["color"] == "orange"
        assert led["effect"] == "Ringing"


def test_explicit_voice_stop_uses_existing_stop_acknowledgement():
    module = _load_component_module()
    event = module.profiles.FULL_VOICE_VOIP_EVENTS['voice_stop']
    assert event[module.const.CONF_ACTIVATE] == 'va_stopping'
    assert event[module.const.CONF_ACTION] == 'voice_stop_all'
    assert {'va_listening', 'va_thinking', 'va_responding', 'va_run_ended',
            'va_response_drained', 'announcement'} <= set(event[module.const.CONF_DEACTIVATE])
    done = module.profiles.FULL_VOICE_VOIP_EVENTS['va_stop_complete']
    assert 'va_stopping' in done[module.const.CONF_DEACTIVATE]
