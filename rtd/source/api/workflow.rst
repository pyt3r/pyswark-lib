workflow - Orchestration
========================

The ``workflow`` module provides orchestration of multi-step computations.
This is Layer 2 of the architecture.

Key Concepts
------------

- **StepModel**: Compute unit. ``execute()`` returns ``self.Return({...})``.
- **Step**: Wires a model path to state input and output names.
- **Workflow**: An ordered list of ``Step`` instances plus schema helpers.
- **State**: A shared, named key-value store. Backends include ``State`` and ``StateWithGlueDb``.
- **Executable**: Runs a persisted workflow container, including optional frame-cache reuse.
- **Containers**: GlueDb trees for the workflow definition, state slots, and frame records.

StepModel
---------

.. automodule:: pyswark.workflow.step.model
   :members: StepModel, IODef, Return
   :undoc-members:
   :show-inheritance:

Step Class
----------

.. automodule:: pyswark.workflow.step.step
   :members: Step, StepFrame
   :undoc-members:
   :show-inheritance:

Workflow Class
--------------

.. automodule:: pyswark.workflow.workflow
   :members: Workflow
   :undoc-members:
   :show-inheritance:

State Classes
-------------

.. automodule:: pyswark.workflow.state
   :members: Interface, State, StateWithGlueDb
   :undoc-members:
   :show-inheritance:

Executable
----------

.. automodule:: pyswark.workflow.executable.executable
   :members: Executable
   :undoc-members:
   :show-inheritance:

Usage Examples
--------------

Basic Workflow
^^^^^^^^^^^^^^

.. code-block:: python

   from pyswark.workflow.step.model import StepModel
   from pyswark.workflow.step import Step
   from pyswark.workflow.workflow import Workflow

   class AddModel(StepModel):
       a: int
       b: int

       def execute(self):
           return self.Return({'c': self.a + self.b})

The persisted output of a step should be a serializable model or primitive,
for example ``primitive.Int``.

   workflow = Workflow(steps=[
       Step(
           model=AddModel,
           inputs={'x': 'a', 'y': 'b'},
           outputs={'c': 'sum'},
       ),
   ])

Creating a Model for Workflow Steps
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Models used in workflows subclass
``pyswark.workflow.step.model.StepModel`` and implement ``execute()``.
The ``Step`` then references the model by class or fully-qualified path
and maps state names to model field names.

Versioned families declare ``__VERSION__`` on each implementation.
``Step.modelVersion`` selects a registered version; ``None`` uses the latest.

Containers
----------

``WorkflowContainer.create`` builds the directory layout for a workflow run.

.. autoclass:: pyswark.workflow.container.workflow.WorkflowContainer
   :members: create, set_workflow, add_input, add_output, add_schema_slots

.. autoclass:: pyswark.workflow.container.state.StateContainer
   :members: add_input, add_output, add_schema_slots, ensure_output_slots

.. autoclass:: pyswark.workflow.container.frames.FramesContainer
   :members: ensure_frame_slots
