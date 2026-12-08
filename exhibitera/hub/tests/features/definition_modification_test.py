"""Verify that setting a component's definition to its current value leaves the change in place.

Regression: a component whose definition was changed by hand, and then changed again to the same definition
by a scheduled action, reverted to the exhibition's definition while the modifications still listed the change.
"""

# Third-party modules
import pytest

# Exhibitera modules
import exhibitera.hub.config as hub_config
import exhibitera.hub.features.components as hub_components
import exhibitera.hub.features.exhibitions as hub_exhibitions


@pytest.fixture
def component(monkeypatch):
    """A dynamic component whose exhibition sets the definition 'baseline'."""

    monkeypatch.setattr(hub_components.BaseComponent, "poll_latency", lambda self: None)
    monkeypatch.setattr(hub_config, "exhibit_configuration",
                        {"components": [{"uuid": "c1", "definition": "baseline"}]})
    monkeypatch.setattr(hub_config, "exhibit_modifications", {"components": []})
    monkeypatch.setattr(hub_config, "componentList", [])

    this_component = hub_components.ExhibitComponent("Test", ["G1"], category="dynamic", uuid_str="c1")
    hub_config.componentList.append(this_component)
    monkeypatch.setattr(hub_exhibitions.hub_components, "get_exhibit_component",
                        lambda uuid_str: this_component if uuid_str == "c1" else None)
    assert this_component.config["definition"] == "baseline"
    return this_component


def _set_definition_action(value):
    hub_exhibitions.execute_action("set_definition", [{"type": "component", "uuid": "c1"}], value)


def test_scheduled_change_to_the_current_definition_keeps_it(component):
    # Changed by hand first, then by the scheduled action
    hub_exhibitions.add_exhibition_modification("c1", {"definition": "new"})
    assert component.config["definition"] == "new"

    _set_definition_action("new")

    assert component.config["definition"] == "new"
    assert hub_config.exhibit_modifications == {"components": [{"uuid": "c1", "definition": "new"}]}


def test_updating_components_keeps_modifications(component):
    hub_exhibitions.add_exhibition_modification("c1", {"definition": "new"})

    # Any later refresh of all components (e.g. removing another component's modification) must not revert it
    for _ in range(2):
        hub_exhibitions.update_components()
        assert component.config["definition"] == "new"


def test_setting_the_baseline_definition_removes_the_modification(component):
    hub_exhibitions.add_exhibition_modification("c1", {"definition": "new"})
    _set_definition_action("baseline")

    assert component.config["definition"] == "baseline"
    assert hub_config.exhibit_modifications == {"components": []}


def test_clearing_modifications_restores_the_baseline(component):
    hub_exhibitions.add_exhibition_modification("c1", {"definition": "new"})
    hub_exhibitions.clear_modifications()

    assert component.config["definition"] == "baseline"
