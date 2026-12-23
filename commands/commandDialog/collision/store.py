"""
Persistence for the per-component collision settings.

The settings are stored in a single attribute on the exported (root) design.
They can't be stored on the components themselves, because everything inside an
external component is replaced when it is updated to a newer version.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

import adsk.fusion

from ..constants import ATTR_COMPONENT_SETTINGS, ATTR_GROUP_NAMESPACE

# Fusion appends the version to the name of external components (e.g. "Arm v12")
VERSION_SUFFIX = re.compile(r" v\d+$")


@dataclass(frozen=True)
class ComponentSettings:
    """Saved collision settings for one component."""

    id: str
    name: str
    enabled: bool
    threshold: float | None

    @property
    def key(self) -> tuple[str, str]:
        """Identifies the component, regardless of its version."""
        return (self.id, VERSION_SUFFIX.sub("", self.name))


def load_component_settings(design: adsk.fusion.Design) -> list[ComponentSettings]:
    """Read all the component settings saved in the design."""
    attr = design.attributes.itemByName(ATTR_GROUP_NAMESPACE, ATTR_COMPONENT_SETTINGS)
    if attr is None:
        return []
    try:
        return [ComponentSettings(**entry) for entry in json.loads(attr.value)]
    except (TypeError, ValueError):
        return []


def save_component_settings(
    design: adsk.fusion.Design, settings: list[ComponentSettings]
) -> None:
    """
    Save component settings to the design.

    Existing settings for components which aren't in the list (e.g. because they are
    currently hidden) are retained.
    """
    if not settings:
        return
    keys = {entry.key for entry in settings}
    retained = [e for e in load_component_settings(design) if e.key not in keys]
    value = json.dumps([asdict(entry) for entry in settings + retained])
    design.attributes.add(ATTR_GROUP_NAMESPACE, ATTR_COMPONENT_SETTINGS, value)


def find_component_settings(
    settings: list[ComponentSettings], component: adsk.fusion.Component
) -> ComponentSettings | None:
    """
    Find the saved settings for a component.

    Component IDs don't change between versions, but they're shared by copies of a
    design, so the name is used to choose between multiple matches.
    """
    matches = [entry for entry in settings if entry.id == component.id]
    base_name = VERSION_SUFFIX.sub("", component.name)
    return (
        next((e for e in matches if e.name == component.name), None)
        or next((e for e in matches if e.key[1] == base_name), None)
        or next(iter(matches), None)
    )
