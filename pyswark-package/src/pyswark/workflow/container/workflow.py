"""Workflow container: a workflow definition with its state and frames."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, ClassVar, Self

from pyswark.gluedb.container.base import BaseContainer
from pyswark.workflow.container.frames import FramesContainer
from pyswark.workflow.container.state import StateContainer
from pyswark.workflow.step.model import DEFAULT_STATE_SLOT_EXTENSION
from pyswark.workflow.workflow import StateSchema, Workflow


class WorkflowContainer(BaseContainer):
    """A workflow definition stored with its state and frames.

    .. code-block:: text

        example-workflow.gluedbc/
        ├── example-workflow.db
        ├── workflow.pjson
        ├── state.gluedbc/
        │   ├── state.db
        │   ├── inputs.gluedbc/
        │   └── outputs.gluedbc/
        └── frames.gluedbc/
            ├── frames.db
            ├── 0.pjson
            └── ...

    ``names``, ``extract``, ``post``, and ``slot_path`` act on the state slots.
    """

    _RESERVED: ClassVar[tuple[str, ...]] = ("workflow", "state", "frames")
    _LAYOUT: ClassVar[tuple[str, ...]] = ("state.gluedbc", "frames.gluedbc")

    workflow: Workflow | None = None
    stateContainer: StateContainer | None = None
    framesContainer: FramesContainer | None = None

    @classmethod
    def create(cls, path: str | os.PathLike[str], workflow: Workflow | None = None) -> Self:
        """Create the container at *path*, or open the one already there.

        Pass *workflow* now or store it later with :meth:`set_workflow`.
        """
        container = super().create(path)
        if workflow is not None:
            container.set_workflow(workflow)
        return container

    @classmethod
    def _created(cls, path, created):
        container = cls.model_construct(path=path, ioHub=created)
        container._assemble(require_workflow=False)
        return container

    def validate(self):
        self._assemble(require_workflow=True)

    def _assemble(self, require_workflow: bool) -> None:
        super().validate()
        self.validateContainerName(list(self._RESERVED))
        missing = set(self._RESERVED) - set(self.ioHub.names())
        if missing and (require_workflow or missing != {"workflow"}):
            raise ValueError(f"workflow not found in container: {self.path}")

        self.stateContainer = StateContainer.create(self._root_slot_path("state"))
        self.framesContainer = FramesContainer.create(self._root_slot_path("frames"))
        if not missing:
            self.workflow = self._link("workflow").read()
            self.framesContainer.ensure_frame_slots(self.workflow)

    def set_workflow(self, workflow: Workflow, **settings: Any) -> None:
        """Store *workflow* as this container's definition."""
        self._register({f"workflow.{DEFAULT_STATE_SLOT_EXTENSION}": settings})
        self._link("workflow").write(workflow)
        self.workflow = workflow

    def _children(self):
        return (self.stateContainer, self.framesContainer)

    def names(self) -> list[str]:
        return self.stateContainer.names()

    def extract(self, name: str) -> Any:
        return self.stateContainer.extract(name)

    def post(self, obj: Any, name: str) -> None:
        self.stateContainer.post(obj, name)

    def slot_path(self, name: str) -> Path:
        return self.stateContainer.slot_path(name)

    def __contains__(self, name: str) -> bool:
        return name in self.stateContainer

    def add_input(self, filename: str, obj: Any = None, **settings: Any) -> str:
        """Add an input slot. See :meth:`SimpleContainer.add_slot`."""
        return self.stateContainer.add_input(filename, obj, **settings)

    def add_output(self, filename: str, obj: Any = None, **settings: Any) -> str:
        """Add an output slot. See :meth:`SimpleContainer.add_slot`."""
        return self.stateContainer.add_output(filename, obj, **settings)

    def add_schema_slots(
        self, workflow: Workflow | None = None, *, schema: StateSchema | None = None, **kwargs: Any
    ) -> None:
        """Add state slots for *schema*, or for the schema of *workflow*."""
        if schema is None:
            workflow = workflow if workflow is not None else self.workflow
            if workflow is None:
                raise TypeError("add_schema_slots requires workflow or schema=")
            schema = workflow.getStateSchema()
        self.stateContainer.add_schema_slots(schema, **kwargs)
