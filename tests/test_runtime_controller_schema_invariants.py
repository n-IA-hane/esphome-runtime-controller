"""Reject configurations for which the runtime cannot preserve its invariants."""

import pytest

from test_runtime_controller_contract import _load_component_module, _minimal_config


def test_standalone_controller_requires_esphome_2026_12(monkeypatch):
    module = _load_component_module()
    for version in ("2026.10.0", "2026.11.0", "2026.11.9"):
        monkeypatch.setattr(module.cv, "ESPHOME_VERSION", version)
        with pytest.raises(module.cv.Invalid, match="at least ESPHome version 2026.12.0"):
            module.CONFIG_SCHEMA({})
    for version in ("2026.12.0b3", "2026.12.0", "2027.1.0"):
        monkeypatch.setattr(module.cv, "ESPHOME_VERSION", version)
        value = {}
        assert module.CONFIG_SCHEMA.validators[0](value) is value


def test_group_rejects_multiple_initial_members():
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_ACTIVITIES] = {
        "listening": {module.const.CONF_INITIAL: True},
        "responding": {module.const.CONF_INITIAL: True},
    }
    config[module.const.CONF_GROUPS] = {"voice_phase": ["listening", "responding"]}
    with pytest.raises(module.cv.Invalid, match="multiple initially active members"):
        module.graph.validate_runtime_controller(config)


def test_group_accepts_one_initial_member_and_duplicate_membership():
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_ACTIVITIES] = {
        "listening": {module.const.CONF_INITIAL: True},
        "responding": {module.const.CONF_INITIAL: False},
    }
    config[module.const.CONF_GROUPS] = {
        "voice_phase": ["listening", "listening", "responding"]
    }
    assert module.graph.validate_runtime_controller(config) is config


def test_group_rejects_derived_member():
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_ACTIVITIES] = {"a": {}, "b": {}, "condition": {}}
    config[module.const.CONF_GROUPS] = {"phase": ["a", "b"]}
    config[module.const.CONF_DERIVED_ACTIVITIES] = [
        {
            module.CONF_NAME: "b",
            module.const.CONF_WHEN: {module.const.CONF_ALL_ACTIVE: ["condition"]},
        }
    ]
    with pytest.raises(module.cv.Invalid, match="cannot belong to exclusive groups"):
        module.graph.validate_runtime_controller(config)


def test_ungrouped_derived_activity_remains_supported():
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_ACTIVITIES] = {"a": {}, "b": {}, "condition": {}}
    config[module.const.CONF_GROUPS] = {"phase": ["a"]}
    config[module.const.CONF_DERIVED_ACTIVITIES] = [
        {
            module.CONF_NAME: "b",
            module.const.CONF_WHEN: {module.const.CONF_ALL_ACTIVE: ["condition"]},
        }
    ]
    assert module.graph.validate_runtime_controller(config) is config


def test_observe_voip_without_profile_is_not_ignored():
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_OBSERVE] = {"voip_stack": "phone"}
    with pytest.raises(module.cv.Invalid, match="use the voip block"):
        module.graph.validate_runtime_controller(config)


@pytest.mark.parametrize(
    "features",
    [[], ["media_player"], ["voice_assistant"], ["voice_assistant", "media_player"]],
)
def test_feature_selection_needs_only_selected_actions(features):
    module = _load_component_module()
    config = _minimal_config(module)
    config[module.const.CONF_PROFILE] = module.PROFILE_FULL_VOICE_VOIP
    config[module.const.CONF_FEATURES] = features
    if "voice_assistant" in features:
        config[module.const.CONF_ACTIONS] = {
            key: {}
            for key in (
                "voice_start",
                "voice_cancel_response",
                "voice_cancel_pipeline",
                "voice_stop_all",
                "voice_stop_pipeline",
                "cancel_response_cleanup",
                "stop_announcement",
            )
        }
    module.graph.validate_runtime_controller(config)
    _, activities, _, _, _ = module.profiles._merged_runtime_config(config)
    assert ("va_responding" in activities) == ("voice_assistant" in features)
    assert ("media" in activities) == ("media_player" in features)
    assert "timer_ringing" not in activities
