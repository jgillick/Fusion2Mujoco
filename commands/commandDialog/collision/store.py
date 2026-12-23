"""
Persistence for the per-component collision settings.

The settings are stored in a single attribute on the exported (root) design.
They can't be stored on the components themselves, because everything inside an
external component is replaced when it is updated to a newer version.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass

import adsk.fusion

from ..constants import (
    ATTR_COMPONENT_SETTINGS,
    ATTR_COMPONENT_SETTINGS_BACKUP,
    ATTR_GROUP_NAMESPACE,
)
from .components import read_legacy_component_settings
from .config import THRESHOLD_MAX, THRESHOLD_MIN

# Fusion appends the version to the name of external components. This matches it in
# names ("Arm v12") and in each segment of occurrence paths ("Arm v12:1+Link:1").
VERSION_SUFFIX = re.compile(r" v\d+(?=$|:\d+(?:\+|$))")


@dataclass(frozen=True)
class ComponentSettings:
    """Collision settings for one component, and what identifies that component."""

    id: str
    name: str
    path: str
    enabled: bool = True
    threshold: float | None = None

    @property
    def base_name(self) -> str:
        """Name without the version."""
        return VERSION_SUFFIX.sub("", self.name)

    @property
    def base_path(self) -> str:
        """Occurrence path without any versions."""
        return VERSION_SUFFIX.sub("", self.path)


# How saved settings are matched to components with the same ID, best match first.
# The ID alone isn't enough, because it's shared by all copies of a design.
MATCHERS: list[Callable[[ComponentSettings], str]] = [
    lambda entry: entry.path,
    lambda entry: entry.base_path,
    lambda entry: entry.name,
    lambda entry: entry.base_name,
    lambda entry: "",  # Renamed or moved
]


class ComponentSettingsStore:
    """Loads and saves the collision settings for all the components in a design."""

    def __init__(self, design: adsk.fusion.Design):
        self.design = design
        self.unreadable: str | None = None  # Saved data which couldn't be read
        self.saved = self._load()

        # All components (including hidden ones) by entity token
        self.components: dict[str, ComponentSettings] = {}
        legacy: dict[str, tuple[bool, float | None]] = {}
        for occ in design.rootComponent.allOccurrences:
            comp = occ.component
            token = comp.entityToken
            if token in self.components:
                continue
            self.components[token] = ComponentSettings(
                id=comp.id, name=comp.name, path=occ.fullPathName
            )
            legacy_settings = read_legacy_component_settings(comp)
            if legacy_settings is not None:
                legacy[token] = legacy_settings

        # Each component's own settings
        self.settings = {**legacy, **self._match()}

    def get(self, token: str) -> tuple[bool, float | None]:
        """Get the enabled state and threshold for a component."""
        if token in self.settings:
            return self.settings[token]

        # Default to the settings of another copy of the same component
        component = self.components[token]
        for entry in self.saved:
            if entry.id == component.id:
                return (entry.enabled, entry.threshold)
        return (True, None)

    def save(self, settings: dict[str, tuple[bool, float | None]]) -> None:
        """
        Save component settings, by entity token.

        Components which aren't included (e.g. because they are hidden) keep the
        settings they already have.
        """
        self.settings.update(settings)
        entries = [
            ComponentSettings(
                id=component.id,
                name=component.name,
                path=component.path,
                enabled=self.settings[token][0],
                threshold=self.settings[token][1],
            )
            for token, component in self.components.items()
            if token in self.settings
        ]

        # Retain settings for components which are not in the design at the moment
        current_ids = {component.id for component in self.components.values()}
        entries += [entry for entry in self.saved if entry.id not in current_ids]

        # Keep a copy of unreadable data, instead of overwriting it
        if self.unreadable is not None:
            self.design.attributes.add(
                ATTR_GROUP_NAMESPACE, ATTR_COMPONENT_SETTINGS_BACKUP, self.unreadable
            )
            self.unreadable = None

        self.design.attributes.add(
            ATTR_GROUP_NAMESPACE,
            ATTR_COMPONENT_SETTINGS,
            json.dumps([asdict(entry) for entry in entries]),
        )
        self.saved = entries

    def _match(self) -> dict[str, tuple[bool, float | None]]:
        """
        Match the saved settings to the components in the design.

        Every saved entry belongs to one component at most, and better matches for
        any component take priority over weaker matches for another.
        """
        matched: dict[str, tuple[bool, float | None]] = {}
        unclaimed = list(self.saved)
        for matcher in MATCHERS:
            for token, component in self.components.items():
                if token in matched:
                    continue
                for entry in unclaimed:
                    if entry.id == component.id and matcher(entry) == matcher(
                        component
                    ):
                        matched[token] = (entry.enabled, entry.threshold)
                        unclaimed.remove(entry)
                        break
        return matched

    def _load(self) -> list[ComponentSettings]:
        """Read the saved settings, skipping any invalid entries."""
        attr = self.design.attributes.itemByName(
            ATTR_GROUP_NAMESPACE, ATTR_COMPONENT_SETTINGS
        )
        if attr is None:
            return []
        try:
            data = json.loads(attr.value)
        except ValueError:
            data = None
        if not isinstance(data, list):
            self.unreadable = attr.value
            return []
        entries = (parse_entry(item) for item in data)
        return [entry for entry in entries if entry is not None]


def parse_entry(data: object) -> ComponentSettings | None:
    """Parse one saved entry. Unknown fields are ignored."""
    if not isinstance(data, dict):
        return None
    id, name, path = data.get("id"), data.get("name"), data.get("path", "")
    enabled, threshold = data.get("enabled"), data.get("threshold")
    if not all(isinstance(value, str) for value in (id, name, path)):
        return None
    if not isinstance(enabled, bool):
        return None
    if (
        not isinstance(threshold, (int, float))
        or not THRESHOLD_MIN <= threshold <= THRESHOLD_MAX
    ):
        threshold = None
    return ComponentSettings(id, name, path, enabled, threshold)
