# AGENTS.md — pyswark

> This file is the entry point for agents working in this repository.
> It is a mix of table-of-contents pointers (for cross-cutting topics) and
> in-depth operational guides for areas used frequently enough to belong here
> directly — most notably the **Workflow framework** section near the bottom,
> which is the primary scaffold for every application under `pyswark/apps/`.
> For anything not covered here, see `ARCHITECTURE.md` and the Sphinx docs under `rtd/source/`.

## What is pyswark?

A Python "swiss army knife" library providing unified URI-based I/O, type-preserving
serialization, data catalog management (GlueDb), credential handling (Sekrets),
workflow orchestration, and structured query interfaces. Distributed as the `pyswark`
wheel on PyPI. Packaged with hatchling. Version and dependencies live in
`pyswark-package/pyproject.toml`.

## Repository layout

```
pyswark-lib/
├── pyproject.toml       # uv workspace root (package = false), lockfile, pytest, ruff
├── uv.lock
├── Makefile             # sync, lock, test, lint, fmt, build, docs
├── scripts/stage.py     # stamp MAJOR.MINOR.<UTC stamp> onto build/stage/
├── tests/               # workspace tests (stage.py)
├── pyswark-package/     # distribution name pyswark
│   ├── pyproject.toml   # version, dependencies, console script
│   ├── src/pyswark/     # import package
│   │   ├── lib/         # Layer 0 — Pydantic base, enums, aenum, fsspec wrappers
│   │   ├── core/        # Layer 1 — I/O framework, URI models, fsspec integration, extractors
│   │   ├── gluedb/      # Layer 2 — Data catalog (Db, Hub, models)
│   │   ├── sekrets/     # Layer 2 — Credential hub and protocol models
│   │   ├── workflow/    # Layer 2 — StepModel, Workflow, Executable, containers
│   │   ├── tensor/      # Layer 2 — Validated numpy-oriented types
│   │   ├── ts/          # Layer 2 — Time series and datetime helpers
│   │   ├── query/       # Layer 2 — Structured querying interfaces
│   │   ├── apps/        # Layer 3 — User-facing applications built on the workflow framework
│   │   ├── util/        # Shared helpers (logging)
│   │   ├── infra/       # Package data manifest and test driver
│   │   ├── scripts/     # Console entry points
│   │   └── data/        # Packaged data assets
│   └── tests/           # Unit tests; tests/integration/ is local only
├── .github/workflows/   # ci.yml and release.yml
├── rtd/                 # Sphinx / Read the Docs source (source/, Makefile)
├── examples/            # Runnable examples (sphinx-gallery source)
├── AGENTS.md            # Agent entry point (this file)
└── ARCHITECTURE.md      # Full architecture map
```

## Architecture (quick reference)

See `ARCHITECTURE.md` for the full map. The critical rule:

**lib → core → application packages.** Never import backwards.

- `lib/` may be imported anywhere (foundational extensions)
- `core/` depends on `lib/`, never on application packages
- Application packages (`gluedb`, `sekrets`, `workflow`, etc.) depend on `core/` and `lib/`
- `apps/` sit on top and may import any lower layer. `apps/` must NOT import each other.
- `util/` is side-effect-free and importable from anywhere

## Environment setup

From the repository root, `make sync` creates `.venv` (code and tests) and `.venv-ide`
(that environment plus Jupyter). Imports come from the editable install of
`pyswark-package`. Do not set `PYTHONPATH`. Do not `pip install` into either environment.

```bash
make sync
```

Use `.venv/bin/python` for code and tests. Notebooks use `.venv-ide/bin/python`.
Add a package dependency with `uv add --package pyswark` from the repository root, then `make sync`.

## Development workflow

1. **Read before writing.** Always read the relevant module and its tests before modifying.
2. **Run tests.** `make test` from the repository root. Integration tests are in `pyswark-package/tests/integration/` and stay local (`make test-integration`).
3. **Respect layers.** Do not introduce backward imports. See `ARCHITECTURE.md`.
4. **Update docs.** If you change public API or behavior, update Sphinx docs under `rtd/source/`.
5. **Version.** People set MAJOR.MINOR in `pyswark-package/pyproject.toml` with patch `0`. Release stamps `MAJOR.MINOR.<UTC stamp>` with `scripts/stage.py`.
6. **Packaging.** Runtime dependencies and the console script live in `pyswark-package/pyproject.toml`. The workspace root owns the lockfile, pytest, and ruff.

## Key commands

```bash
make sync           # Create or update .venv and .venv-ide
make test           # Run unit tests
make test-integration
make lint           # Ruff check
make fmt            # Ruff format
make build          # Build the sdist and wheel
make docs-html      # Build Sphinx HTML docs (open in browser)
make clean          # Remove build artifacts
```

## Conventions

- **Pydantic models** are the universal configuration/DTO layer.
- **AliasEnum** registries map string aliases to implementation paths (resolved via `pyswark.lib.locate`).
- **URI polymorphism** — all I/O is addressed by URI; schemes route to handlers.
- **Decorators** for I/O tracing (`Log.decorate`) and kwargs injection.
- **Context managers** for DB persistence (`Db.connect(..., persist=True)`).

---

## Workflow framework

The `pyswark.workflow` package is the engine for multi-step computations.
A workflow is a graph of `Step`s. Each step points at a `StepModel` and maps
state slot names onto model fields. An `Executable` runs that graph against a
GlueDb container tree.

### Building blocks

| Concept | Class(es) | Module | Responsibility |
|---------|-----------|--------|----------------|
| StepModel | `StepModel` | `pyswark.workflow.step.model` | Compute unit. `execute()` returns `self.Return({...})` |
| Step | `Step` | `pyswark.workflow.step.step` | Wires a model path to state input/output names |
| Workflow | `Workflow` | `pyswark.workflow.workflow` | Ordered list of `Step`s plus schema helpers |
| State | `State`, `StateWithGlueDb` | `pyswark.workflow.state` | Named values shared across steps |
| Executable | `Executable` | `pyswark.workflow.executable.executable` | Runs a persisted workflow container |
| Containers | `WorkflowContainer`, `StateContainer`, `FramesContainer` | `pyswark.workflow.container` | GlueDb layout for workflow, state, and frames |

### StepModel

Step models subclass `StepModel` and implement `execute()`. Inputs are model
fields. Outputs are the keys of the dict passed to `self.Return(...)`.

```python
from pyswark.core.models.primitive import Int
from pyswark.workflow.step.model import StepModel

class AddModel(StepModel):
    a: int
    b: int

    def execute(self):
        return self.Return({"c": Int(self.a + self.b)})
```

`Step` stores the model as a URI (`getUri()` / `getModelUri()`). Versioned
families set `__VERSION__` and resolve through `pyswark.lib.pydantic.registry`.

### Workflow and Executable

```python
from pyswark.core.models.primitive import Int
from pyswark.workflow.step import Step
from pyswark.workflow.workflow import Workflow
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.container import builder

workflow = Workflow(steps=[
    Step(model=AddModel, inputs={"x": "a", "y": "b"}, outputs={"c": "sum"}),
])
container = builder.Workflow(path="/tmp/add-example.gluedbc")
container.postInput("x.pjson", Int(2))
container.postInput("y.pjson", Int(3))
container.postOutput("sum.pjson")
container.postWorkflow(workflow)
Executable(path=container.path).run()
```

`Executable.run()` loads inputs from the state container, runs each frame, and
persists outputs and frame records. Optional frame cache reuse is available
through `consumeCache` / `produceCache`.

### Serialization

All workflow objects inherit `pyswark.lib.pydantic.base.BaseModel` and support
`toJson()` / `fromJson()` with type-preserving envelopes
(`{"model": "...", "contents": {...}}`). Versioned families put `version`
inside `contents` and resolve the implementation through the registry.
Deserialize uses `pyswark.lib.locate`.
