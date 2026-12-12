Runtime Controller
==================

.. seo::
    :description: Deterministic state arbitration for composite ESPHome voice, media and VoIP devices.

The ``runtime_controller`` component is a reducer for ESPHome devices where
Voice Assistant, media playback, announcements, timers, mute state,
connectivity and VoIP can overlap.

Native observers or explicit callbacks report facts such as ``media_playing``
or ``voip:in_call``. The controller keeps those facts, resolves each output
policy by priority and invokes existing ESPHome automations. Light and display
components own their effects and rendering.

Use ESPHome **2026.12.0 or newer**, including standalone installations.
The following fragment assumes an existing
media player named ``speaker_media_player``. Its simple observer configuration
infers the presentation profile; no manual event-forwarding callbacks are needed.

.. code-block:: yaml

    external_components:
      - source: github://n-IA-hane/esphome-runtime-controller@main
        components: [runtime_controller]

    runtime_controller:
      id: runtime
      observe:
        media_player: speaker_media_player
      on_music:
        then:
          - logger.log: Music is the selected presentation
      on_idle:
        then:
          - logger.log: The selected presentation is idle

Configuration variables:
------------------------

- **id** (*Optional*, :ref:`config-id`): Manually specify the controller ID.
- **debug** (*Optional*, boolean): Log every processed event and activity mask.
  Defaults to ``false``.
- **profile** (*Optional*, string): Simple observers infer ``presentation``.
  ``full_voice_voip`` installs the maintained coordination model and requires
  its feature actions/bindings. Custom activity graphs remain supported.
- **features** (*Optional*, list): Select rule families for the Full profile;
  enabling rules does not instantiate their audio or UI components.
- **observe** (*Optional*, mapping): Bind existing media, Wi-Fi, mute,
  Voice Assistant, Micro Wake Word, API, timer and VoIP sources.
- **observe.voip_stack** (*Optional*, :ref:`config-id`): VoIP Stack instance to
  observe when using the built-in profile.
- **activities** (*Optional*, mapping): Named facts with priority, initial
  state and policy values.
- **events** (*Optional*, mapping): Named inputs with ``activate``,
  ``deactivate``, ``action``, ordered ``cases`` and optional post-reducer
  ``then`` automation.
- **actions** (*Optional*, mapping): Top-level named one-shot automations.
- **policies** (*Optional*, mapping): Output channels, integer globals,
  per-value automations and optional ``on_change`` triggers.
- **derived_activities** (*Optional*, list): Facts computed from other active
  facts. Dependencies resolve to a fixed point independent of declaration
  order; cycles are rejected during validation.
- **groups** (*Optional*, mapping): Mutually exclusive activity groups.
- **auto_events** (*Optional*, boolean): Create an implicit same-name activation
  event for every explicitly declared activity. Defaults to ``true``; set it to
  ``false`` when all event names must be declared under ``events``.
- **outputs.led** (*Optional*): Built-in LED renderer.
- **presentation.priorities** (*Optional*, mapping): Override selected
  presentation priorities without changing call control or music ducking.
- **on_<state>** (*Optional*, automation): Invoke normal ESPHome actions when
  a presentation such as ``music``, ``call`` or ``idle`` becomes selected.
- **on_state_change** (*Optional*, automation): Selected-presentation transition
  with string arguments ``previous`` and ``current``.
- **output_script** (*Optional*, :ref:`config-id`): Script executed after each
  committed snapshot.
- **state_outputs.activity_mask** / **state_outputs.sequence** (*Optional*):
  Globals receiving the active bitmask and change counter.

Event ``then``
--------------

An event-level ``then`` automation runs after the matched case/default rule has
updated activities and outputs. The automation therefore sees the resolved
state. Event ``then`` names are separate from top-level ``actions:``, and the
validator rejects name collisions.

Actions
-------

``runtime_controller.event`` Action
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Delivers an event.

.. code-block:: yaml

    on_...:
      - runtime_controller.event:
          id: runtime
          event: media_playing
          reason: media_player

``runtime_controller.set_activity`` Action
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Sets one activity directly.

``runtime_controller.set_activities`` Action
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Sets several activities atomically.

``runtime_controller.request_action`` Action
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Runs a top-level named action.

``runtime_controller.dump`` Action
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Logs the active set and resolved policy table.
Detailed event and policy-source dumps require ``debug: true`` at compile time.
The action is not automatically a Home Assistant service; expose it through a
template button or an explicit API action when needed.

``runtime_controller.is_active`` Condition
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Returns true when a named activity is active.

Limits
------

Configuration limits are 32 activities, 16 derived activities, 8 policy channels,
8 policy entries per activity, 64 event rules, 16 named actions and 16 queued
reentrant event/update batches. Rules allow 8 conditions per
``any``/``all``/``none`` list and 16 updates. Generated event rules are immutable
indexed tables; mutable configuration tables are allocated once at their emitted
sizes. Both runtime queues use ESPHome's native ``StaticRingBuffer``, retaining
all 16 entries without separate head/count bookkeeping. Direct C++ builders
retain the full documented defaults. Dispatch does not grow the tables. Templatable ESPHome
string actions can still create temporary strings.

Events raised while dispatch is active are queued after the current commit. A
drain processes only the batch present at entry; work generated by that batch
stays queued for the next main-loop turn, bounding cyclic automations without a
delay loop.

See Also
--------

- :doc:`/components/voice_assistant`
- :doc:`/components/micro_wake_word`
- :apiref:`runtime_controller/runtime_controller.h`
- :ghedit:`Edit`
