# Runtime Controller YAML reference

Start with the [practical guide](../../../README.md) for an introduction and a
small observer/trigger example. This reference explains configuration fragments
that you merge into a device YAML. IDs such as `phone`, `speaker_media_player`
and `status_led` refer to components you must supply.

Requires ESPHome 2026.12.0 or newer for standalone and packaged configurations.

## Controller options

| Option | Default | Meaning |
|---|---|---|
| `id` | Generated | Use an explicit ID, such as `runtime`, when sending actions. |
| `debug` | `false` | Compile detailed event and state logging. Required for detailed dumps. |
| `storage_in_psram` | `false` | Put the controller's mutable tables and queues in PSRAM. Requires `psram:`. |
| `profile` | Inferred `presentation` for a simple observer-only configuration | `presentation` supplies observation rules; `full_voice_voip` retains the maintained coordination rules. Explicit custom graphs remain supported. |
| `features` | Inferred from observers in `presentation`; all three in `full_voice_voip` | Select voice, playback and timer rules. Full packages continue to supply their required actions. |
| `activities` | `{}` | Facts, priorities and desired policy values. |
| `groups` | `{}` | Lists of activities that cannot be active together. |
| `derived_activities` | `[]` | Activities calculated from other activities. |
| `events` | `{}` | Named inputs and the changes they make. |
| `auto_events` | `true` | Add an activation event with the same name as each declared activity. It does not add a matching stop event. |
| `actions` | `{}` | Named ESPHome automations requested by events. |
| `policies` | `{}` | Map resolved policy values to globals and automations. |
| `observe` | `{}` | Connect existing components to the controller. See below. |
| `voip` | None | Custom mapping from SIP call states to activities, instead of the profile's mapping. |
| `outputs.led` | None | Compatible preset renderer for `led_status`. Natural triggers can instead call ordinary light/display actions. |
| `presentation.priorities` | Existing priorities | Optional priorities by presentation name, affecting presentation/LED/display only. |
| `on_<state>` | None | Run an ordinary ESPHome automation when that presentation becomes selected. |
| `on_state_change` | None | Automation with string arguments `previous` and `current`. |
| `output_script` | None | Run an existing parameterless script after a committed change. |
| `state_outputs` | `{}` | Read-only global projections: `activity_mask`, `sequence`, and optional `api_clients` (requires `observe.api`). |

The profile is a set of rules, not a hardware preset. Enabling voice rules does
not create Voice Assistant, its microphone or its action scripts. The
[package guide](../../../MIGRATION.md#choose-packages) lists those requirements.

## Natural presentation triggers

With existing sources declared under `observe`, a configuration without an
explicit graph uses the `presentation` profile. Activities and lifecycle event
mapping are supplied automatically; no audio/control commands are requested.

| Triggers | Selected presentation |
|---|---|
| `on_idle`, `on_music`, `on_announcement` | Idle, music or the player's announcement state |
| `on_ringing`, `on_calling`, `on_remote_ringing`, `on_call` | Incoming ring, outbound setup, remote ringing, established call |
| `on_wake`, `on_listening`, `on_thinking`, `on_responding`, `on_error` | Assistant phases available in the configured profile |
| `on_timer` | Timer alarm, not merely the existence of a timer |
| `on_no_wifi`, `on_no_ha`, `on_no_va` | Connectivity/availability of observed sources |
| `on_mic_muted`, `on_speaker_muted`, `on_muted` | One or both observed mute switches |
| `on_boot` | Boot activity when explicitly provided by the Full/custom profile |

Use the ordinary `then:` action syntax. Effects must already exist on the light;
the light owns their execution. A state that has no observed/configured producer
is rejected. Define `on_idle` if the output must clear when the activity ends.

```yaml
runtime_controller:
  observe:
    media_player: player
  presentation:
    priorities:
      music: 50
  on_music:
    then:
      - light.turn_on:
          id: status_led
          effect: Pulse
  on_idle:
    then:
      - light.turn_off: status_led
  on_state_change:
    then:
      - logger.log:
          format: "%s -> %s"
          args: [previous.c_str(), current.c_str()]
```

A trigger fires on a change of selected presentation, not every source update.
Music becomes selected again after a higher-priority call ends even when the
player has not restarted. Priority overrides do not affect ducking or voice/call
control. Equal-priority ordering remains the existing declaration-order rule.

The shorthand uses the existing policy-value actions, not another state machine.
Do not configure both `on_music` and an advanced `policies.presentation.values.music`
handler. `on_state_change` runs before the selected state's named automation.
Actions keep normal ESPHome delay/script semantics; explicitly stop long-running
user scripts where needed. Raw source actions remain available through the
source component or `events.<event>.then` in a custom graph.

## Activities and priorities

```yaml
runtime_controller:
  id: runtime
  activities:
    idle:
      initial: true
      priority: 0
      policies:
        status: idle
        ringtone: stop
    ringing:
      priority: 700
      policies:
        status: ringing
        ringtone: play
```

An activity has `priority` (default `0`, range -32768 to 32767), `initial`
(default `false`) and a `policies` map. Each policy independently chooses the
value from the highest-priority active activity that defines it. Equal priority
is resolved in favor of the activity declared later.

Keep an idle activity with explicit stop/normal values for outputs that must
be reset. If the last activity requesting `ringtone: play` disappears and no
activity requests `ringtone: stop`, no stop-value automation can run.

### Mutually exclusive activities

Use a top-level `groups` map. Activating one member deactivates the other members:

```yaml
runtime_controller:
  groups:
    call_phase: [ringing, talking]
```

Declare both activities under `activities`. A member can belong to only one
group, and a group can have at most one initially active member. Derived
activities cannot be group members. Music and a call usually belong outside
such a group because both can be active together.

### Calculated activities

A derived activity is calculated from other facts, for example both mute
switches being on:

```yaml
runtime_controller:
  activities:
    mic_muted: {}
    speaker_muted: {}
    both_muted:
      priority: 660
      policies:
        status: muted
  derived_activities:
    - name: both_muted
      when:
        all_active: [mic_muted, speaker_muted]
```

`when` accepts `any_active`, `all_active` and `none_active`. These conditions
are combined: at least one `any_active` item, every `all_active` item, and no
`none_active` item must be active. Empty condition lists add no restriction.
Dependencies may be declared in any order. Cycles are rejected during validation.

## Events and named actions

An event can activate and deactivate activities together, then request an action:

```yaml
runtime_controller:
  events:
    answer:
      deactivate: ringing
      activate: talking
      action: accept_call
  actions:
    accept_call:
      - logger.log: "Run the configured answer action here"
```

This is a generic example: replace the log with the action for your component.
The built-in VoIP observer already receives real call states from `voip_stack`.

### Conditional events

Cases are checked from top to bottom. Only the first matching case is applied;
the event's outer effects are the fallback, not extra effects added to a case.

```yaml
runtime_controller:
  events:
    button_pressed:
      cases:
        - all: [ringing]
          deactivate: ringing
          activate: talking
        - all: [talking]
          deactivate: talking
      activate: ringing
```

`any`, `all` and `none` accept one activity name or a list. Together they mean
"at least one of these, all of these, and none of these". Every referenced
activity and named action must exist.

An event may also have `then:`. This runs after its state changes and output
callbacks, including when no policy changed. A top-level named action is queued
for the main loop. Do not use the same name for an event with `then:` and a named
action.

Events raised while another event is being processed are queued. This prevents
a callback from changing half of the current state while another callback is
still reading it. Queue draining processes a bounded batch; new work generated
by that batch waits for a later loop turn.

## Policy outputs

Policy values are strings such as `idle` or `ringing`. Map them to integers for
globals or to actions for hardware:

```yaml
globals:
  - id: display_mode
    type: int
    restore_value: false
    initial_value: "0"

runtime_controller:
  policies:
    status:
      output: display_mode
      values:
        idle: 0
        ringing:
          value: 1
          then:
            - logger.log: "Show incoming call"
        talking: 2
      on_change:
        - logger.log:
            format: "Display mode: %d"
            args: [value]
```

`output` receives the mapped integer. `on_change` receives that integer as
`value`. A value's `then` automation runs when the policy changes to that string.
Policy callbacks run only when the resolved string changes. All bound globals
and the sequence number are updated before these callbacks run. A missing
integer mapping resolves to `0`; provide explicit mappings when the distinction
matters.

### LED output

```yaml
runtime_controller:
  outputs:
    led:
      id: status_led
      preset: rgb_single
      states:
        voip_in_call:
          color: [0%, 100%, 0%]
          brightness: 30%
          effect: None
```

The renderer consumes the `led_status` policy. Presets are `ws2812_ring`,
`rgb_single`, `spotpear_rgb` and `none`. State overrides accept a supported color name
or three RGB percentages, a brightness percentage, and an effect name available
on the target light. Hexadecimal color strings are not accepted. The renderer
does not define light effects for you.

Use `preset: none` when you want only your own LED state mappings. It is
case-insensitive, so `NONE` is also accepted. Existing presets and their default
values are unchanged. For example, with a light whose ID is `status_led` and that already
defines the effect `Custom listening`:

```yaml
runtime_controller:
  activities:
    idle:
      initial: true
      policies:
        led_status: idle
    listening:
      priority: 10
      policies:
        led_status: listening
  events:
    stop_listening:
      deactivate: [listening]
  outputs:
    led:
      id: status_led
      preset: none
      states:
        idle:
          color: off
          brightness: 0%
          effect: None
        listening:
          color: [0%, 100%, 0%]
          brightness: 30%
          effect: Custom listening
```

The automatically generated `listening` event activates that state;
`stop_listening` returns to the explicit idle mapping. No built-in LED states
are added by the `none` preset. A state without a mapping logs a warning and
leaves the previous light state or effect running. If the `led_status` policy
itself disappears, the existing renderer turns the light off.

Set color and brightness as well as the effect: omitted color defaults to
`off`, omitted brightness to `0%`, and omitted effect to `None`. Naming an
effect alone therefore does not turn on the light. This option removes preset
defaults; it is not a diagnosis or a fix for problems inside a custom effect.
Thanks to [Gafielt](https://github.com/Gafielt) for proposing it in
[PR #1](https://github.com/n-IA-hane/esphome-runtime-controller/pull/1).

### Shared display script and diagnostic globals

```yaml
globals:
  - id: runtime_mask
    type: uint32_t
    restore_value: false
    initial_value: "0"
  - id: runtime_sequence
    type: uint32_t
    restore_value: false
    initial_value: "0"

script:
  - id: render_runtime
    then:
      - logger.log: "Read the resolved globals and update the display here"

runtime_controller:
  output_script: render_runtime
  state_outputs:
    activity_mask: runtime_mask
    sequence: runtime_sequence
```

The bitmask shows which activity slots are active; the sequence counts committed
changes. Slot numbers follow configuration order and are not permanent IDs.
`output_script` has no parameters and runs after a committed change. LED and
output-script code are included only when their bindings are configured.

## Component observation

For a device using the full profile and its supporting packages:

```yaml
runtime_controller:
  id: runtime
  profile: full_voice_voip
  observe:
    voip_stack: phone
    media_player: speaker_media_player
    voice_assistant: va
    micro_wake_word: mww
    timers: va
    api: true
    wifi: true
    microphone_mute: mute
    speaker_mute: speaker_mute
```

The `observe.voip_stack` value can be left empty to select the single configured
VoIP stack automatically. An explicit ID remains valid. To disable this observer,
omit its key entirely; an empty value enables automatic binding.

| Binding | Notifications delivered |
|---|---|
| `wifi` | `wifi_connected`, `wifi_disconnected` |
| `media_player` | `media_playing`, `media_paused`, `announcement_started`, `media_idle` |
| `microphone_mute` | `mic_muted`, `mic_unmuted` |
| `speaker_mute` | `speaker_muted`, `speaker_unmuted` |
| `voip_stack` | Synchronizes the profile's `voip:<state>` activities |
| `voice_assistant` | Official VA start/listening/STT/TTS/end/error/client triggers |
| `micro_wake_word` | Official wake-word detection trigger |
| `timers` | Started/cancelled/finished events plus the existing VA timer collection |
| `api` | Filtered API client presence, with 250 ms disconnect grace |

Media states `NONE`, `IDLE`, `OFF` and `ON` map to `media_idle`. Switch on means
muted. These listeners read the initial state and preserve other component
callbacks. They do not execute hardware mute operations.

The presentation and Full profiles provide event rules. A fully custom graph
continues to provide its own rules. Unknown events produce warnings.

Voice, wake-word, timer and API adapters compose one validated observer action
into the source's existing automation chain. They preserve user actions and
delays, rather than replacing the trigger's Automation parent. The observation
is queued in the existing reducer so synchronous text/keyword updates complete
first. Duplicate manual forwarding to that same controller is rejected.

API presence retains the existing diagnostic-client filter and reconnect grace.
It also reports initial absence after the grace interval. Public idle, connection
and timer state are replayed at setup; unobservable active VA phases and previous
wake-word detections are not invented. Timer lists remain owned by VA.

VoIP-only maintained firmware uses direct VoIP Stack callbacks, without this
controller. Selecting an observer does not add or configure its source component.

### Custom VoIP state mapping

Use `voip:` instead of `observe.voip_stack` for a controller without the built-in
profile:

```yaml
runtime_controller:
  id: runtime
  voip:
    id: phone
    activity_prefix: "voip:"
    states:
      ringing:
        priority: 700
        policies:
          status: ringing
      in_call:
        priority: 600
        policies:
          status: talking
```

This creates `voip:ringing` and `voip:in_call` activities and follows the phone's
state callbacks. Supply your idle policy and output mappings separately.
Do not configure this block and `observe.voip_stack` together.

## Built-in voice and intercom rules

`profile: full_voice_voip` supplies rules for calls, voice, media, connectivity,
mute and timers. `features` selects the `voice_assistant`, `media_player` and
`timers` portions. Omit `features` to select all three; use `[]` for the base
rules alone. This setting requires the built-in profile.

The modular base package explicitly starts with `features: []`. Each optional
feature package contributes its selection and the actions required by its rules.
Your `activities`, `events` and `policies` declarations override profile entries
with the same names. Review the complete resulting rule when overriding an event.

The main policy channels are `led_status`, `display_status`, `va_state`,
`va_response`, `audio_policy`, `ringtone` and `timer_alarm`. With an observed
Voice Assistant, response completion follows its configured output. An observed
MediaPlayer supplies playback completion through its state callbacks. Direct
speaker output supplies `on_tts_stream_end`, after the speaker has drained. Both
paths wait for the assistant run and playback, in either order. If Runtime has
no observable output for that assistant, its run end completes the response.
User automations remain in the same upstream triggers.

An announcement may begin before the deferred Voice Assistant response callback.
Runtime retains that playback observation and adopts it when the response arrives.
The profile's queued rejection stop is checked against the current run, playback
and pending source events before it executes. A completed or superseded playback
cannot be stopped by that old request; an unrelated announcement is still stopped
while the voice pipeline is busy. Explicit `stop_announcement` action requests
retain their meaning.

The main default priorities are:

| Activity | Priority |
|---|---:|
| Boot | 1000 |
| Wi-Fi / HA / Voice Assistant client unavailable | 990 / 980 / 970 |
| Incoming call ringing | 975 |
| Outgoing call, including remote ringing | 974 |
| Timer alarm | 900 |
| Assistant responding / thinking / listening | 840 / 830 / 820 |
| Established call | 700 |
| Announcement | 200 |
| Music | 100 |
| Idle | 0 |

These priorities apply only to the policies each activity defines. For example,
a voice phase can temporarily take over the display during an established call;
it does not terminate the call. Custom priorities should be chosen per output,
with explicit idle/stop values for ongoing effects.

Use the automatic source observers to deliver voice, timer and HA connection
events. The complete built-in event definitions are in
[`__init__.py`](__init__.py), under `FULL_VOICE_VOIP_EVENTS`; the package
[selection guide](../../../MIGRATION.md#choose-packages) explains how to connect
them to components.

## Actions and conditions

Each action below identifies the controller with `id: runtime`.

| Action | Other fields | Behavior |
|---|---|---|
| `runtime_controller.event` | `event`, optional `reason` and `dump` | Apply a named event. `dump: true` requests debug output after processing. |
| `runtime_controller.set_activity` | `activity`, `active` | Set one activity directly. |
| `runtime_controller.set_activities` | `set` map | Change several activities in one update. |
| `runtime_controller.request_action` | `action` | Queue a configured named action. |
| `runtime_controller.dump` | Optional `reason`, default `manual` | Request a debug snapshot. Requires debug-enabled firmware for detailed output. |

Use events for normal component input so the rules decide what to change.
Direct setters are useful for a custom aggregate input, for example:

```yaml
- runtime_controller.set_activities:
    id: runtime
    set:
      ringing: false
      talking: true
```

The `set` map uses fixed names and booleans. The singular `set_activity` supports
templated `activity` and `active` values. `event`, `reason` and requested `action`
names can also be templated.

The condition checks one current activity:

```yaml
- if:
    condition:
      runtime_controller.is_active:
        id: runtime
        activity: talking
    then:
      - logger.log: "A call is active"
```

In lambdas, `id(runtime).is_activity_active("talking")` checks a fact;
`id(runtime).get_policy("status", "idle")` returns the resolved string or the
fallback. `get_sequence()` and `get_activity_mask()` expose diagnostic counters.

## Debugging and limits

Set `debug: true` and rebuild to enable detailed event and snapshot logging.
For maintained presets, use `runtime_controller_debug: "true"` in substitutions.
The dump action is an ESPHome automation action; it is not automatically a Home
Assistant service. Expose it through a template button or an API action if needed.
See the [button example](../../../README.md#diagnosing-a-stuck-state).

If the runtime says `responding`, examine which voice/announcement activities
are still active. If the runtime says idle but a display still shows responding,
examine the display binding. This separates missing completion events from
rendering problems.

| Configuration or queue capacity | Limit |
|---|---:|
| Activities | 32 |
| Resolved policies / policies per activity | 8 / 8 |
| Derived activities | 16 |
| Conditions in each condition list | 8 |
| Activity updates per event rule | 16 |
| Direct event updates / event rules | 64 / 64 |
| Named actions / event `then` triggers | 16 / 16 |
| Policy integer mappings / value actions | 64 / 32 |
| LED state mappings | 32 |
| Queued events or update batches / named actions | 16 / 16 |

Event names must fit in 47 UTF-8 bytes. Generated VoIP activity names, including
the prefix, must fit in 63 bytes. Invalid references, cyclic derived rules and
schema capacity violations are rejected before compilation.

Generated event rules use immutable, indexed tables. The remaining configuration
tables are allocated once at their generated capacities, using internal memory
by default. Both runtime queues use ESPHome's native `StaticRingBuffer` and
retain all 16 entries without separate head/count bookkeeping. FIFO order,
action deduplication and the initial-batch drain budget are unchanged; dispatch
does not grow these tables. Direct C++ configurations keep the historical
capacity defaults.
`set_event_rule_capacity()` and `set_storage_capacities()` must precede the first
configuration operation. A later rule-builder call materializes generated rules
into mutable storage, preserving the C++ builder API.

`storage_in_psram: true` moves mutable tables and queues to PSRAM; it does not
move audio buffers or task stacks. Constant tables follow the SDK's rodata
placement, which can itself use PSRAM on some targets. Templated action parameters
may allocate temporary strings. A failed state allocation stops configuration
rather than leaving a partially configured controller.

Optional VoIP, LED and output-script fields are removed when their build flags
are absent. Wi-Fi, media and each mute listener have independent gates. No
observer object is generated when none is selected. See the
[feature cost table](../../../README.md#what-an-unused-feature-costs) for the
difference between feature-specific memory and the common configuration tables.

An overflow is logged. A VoIP observation lost because the queue is full is
followed by reconciliation with the latest call state after queued work drains;
this does not recover every intermediate transition. Review event loops and
callback ownership if overflows occur.

## Running the tests

From the repository root, with Python, ESPHome, pytest and a C++20-capable `g++`
installed:

```bash
python -m pytest -q
```

The CI versions are recorded in [ci.yml](../../../.github/workflows/ci.yml).
The suite executes the production C++ controller with host adapters, tests the
built-in voice rules and checks schema/listener behavior. It covers nested
events, complete output publication, queue bounds, allocation failure and voice
completion in different media states. Real audio, radio behavior and physical
LED/display output still require device tests.

## Application packages and diagnostic ownership

Maintained Intercom profiles select firmware capabilities with `firmware_features`.
Their device package selects component bindings and the required rules together.
The controller's own `features` field selects only built-in rule families; it does
not create a microphone, player or SIP phone. Custom rule definitions remain
available for custom applications.

With debug support compiled in, `runtime_controller.dump` prints the source
activity that won each policy, alongside its value. The resolver records that
source while choosing the value. Production builds without debug support do not
store the extra source pointers, and the diagnostic does not add polling.
