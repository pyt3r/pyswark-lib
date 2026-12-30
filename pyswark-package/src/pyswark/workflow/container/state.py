"""State container: separate input and output slots for a workflow."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from pyswark.gluedb.container.base import BaseContainer, _stem
from pyswark.gluedb.container.simple import SimpleContainer
from pyswark.workflow.step.model import DEFAULT_STATE_SLOT_EXTENSION
from pyswark.workflow.workflow import StateSchema


def _suffix(suffix: str | None) -> str:
    return (suffix or "").lstrip(".").strip() or DEFAULT_STATE_SLOT_EXTENSION


def _schema_slots(
    schema: StateSchema,
    names: list[str],
    suffix: str,
    forced: str | None,
    uris: Mapping[str, str] | None,
    settings: Mapping[str, Any],
) -> dict[str, tuple[str, dict[str, Any]]]:
    """Return ``{slot: (filename, settings)}`` for slots named in *schema*."""
    slots = {}
    for name in names:
        iodef = schema.ioBySlot.get(name) if schema.ioBySlot else None
        filename = (uris or {}).get(name)
        if filename is None:
            extension = iodef.extension if iodef and forced is None else (
                forced if forced is not None else suffix
            )
            filename = f"{name}.{_suffix(extension)}"
        merged = {"format": iodef.datahandler} if iodef and iodef.datahandler else {}
        slots[name] = (filename, {**merged, **settings})
    return slots


def _fill(side: SimpleContainer, slots, objects: Mapping[str, Any] | None) -> None:
    side._register(dict(slots.values()))
    for name, (filename, _) in slots.items():
        obj = (objects or {}).get(name)
        if obj is not None:
            side.post(obj, _stem(filename))


class StateContainer(BaseContainer):
    """Input and output slots, each side in its own directory.

    .. code-block:: text

        state.gluedbc/
        ├── state.db
        ├── inputs.gluedbc/
        │   ├── inputs.db
        │   └── ...
        └── outputs.gluedbc/
            ├── outputs.db
            └── ...
    """

    _RESERVED: ClassVar[tuple[str, ...]] = ("inputs", "outputs")
    _LAYOUT: ClassVar[tuple[str, ...]] = ("inputs.gluedbc", "outputs.gluedbc")

    inputs: SimpleContainer | None = None
    outputs: SimpleContainer | None = None

    def validate(self):
        super().validate()
        self.validateContainerName(list(self._RESERVED))
        inputs = SimpleContainer.create(self._root_slot_path("inputs"))
        outputs = SimpleContainer.create(self._root_slot_path("outputs"))
        common = set(inputs.names()) & set(outputs.names())
        if common:
            raise ValueError(f"inputs and outputs have common names: {common}")
        self.inputs, self.outputs = inputs, outputs

    def _children(self):
        return (self.inputs, self.outputs)

    def _side(self, name: str) -> SimpleContainer:
        for side in (self.inputs, self.outputs):
            if name in side:
                return side
        raise ValueError(f"name not found in inputs or outputs: {name}")

    def names(self) -> list[str]:
        return self.inputs.names() + self.outputs.names()

    def extract(self, name: str) -> Any:
        return self._side(name).extract(name)

    def post(self, obj: Any, name: str) -> None:
        self._side(name).post(obj, name)

    def slot_path(self, name: str) -> Path:
        return self._side(name).slot_path(name)

    def __contains__(self, name: str) -> bool:
        return name in self.inputs or name in self.outputs

    def add_input(self, filename: str, obj: Any = None, **settings: Any) -> str:
        """Add an input slot. See :meth:`SimpleContainer.add_slot`."""
        return self.inputs.add_slot(filename, obj, **settings)

    def add_output(self, filename: str, obj: Any = None, **settings: Any) -> str:
        """Add an output slot. See :meth:`SimpleContainer.add_slot`."""
        return self.outputs.add_slot(filename, obj, **settings)

    def add_schema_slots(
        self,
        schema: StateSchema,
        *,
        suffix: str = DEFAULT_STATE_SLOT_EXTENSION,
        input_suffix: str | None = None,
        output_suffix: str | None = None,
        input_uris: Mapping[str, str] | None = None,
        output_uris: Mapping[str, str] | None = None,
        input_objects: Mapping[str, Any] | None = None,
        output_objects: Mapping[str, Any] | None = None,
        **settings: Any,
    ) -> None:
        """Add a slot for every input and output in *schema*.

        Files are named ``<slot>.<extension>``, using each step's ``ioDefs``.
        *input_suffix* and *output_suffix* force one extension for a side, and
        *input_uris* and *output_uris* override single files.
        """
        _fill(self.inputs, _schema_slots(
            schema, schema.requiredInputs, suffix, input_suffix, input_uris, settings
        ), input_objects)
        _fill(self.outputs, _schema_slots(
            schema, schema.producesOutputs, suffix, output_suffix, output_uris, settings
        ), output_objects)

    def ensure_output_slots(
        self,
        schema: StateSchema,
        *,
        suffix: str = DEFAULT_STATE_SLOT_EXTENSION,
        output_suffix: str | None = None,
        **settings: Any,
    ) -> None:
        """Add the output slots in *schema* that are missing."""
        existing = set(self.outputs.names())
        missing = [name for name in schema.producesOutputs if name not in existing]
        _fill(self.outputs, _schema_slots(
            schema, missing, suffix, output_suffix, None, settings
        ), None)
