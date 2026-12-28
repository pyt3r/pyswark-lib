"""
Workflow result-view descriptors.

A :class:`Workflow` declares the result tabs that should be rendered
via :meth:`~pyswark.workflow.workflow.Workflow.getResultViews`. Every workflow
exposes at least :class:`PreviewResultView` (file preview pane for the
container tree selection) followed by :class:`WorkflowResultView` (graph,
dependencies, step table, frame logs). Subclasses may add :class:`ResultView`
entries that target a workflow state slot or a container-relative artifact
path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pyswark.core.io import api
from pyswark.lib.pydantic import base


RESULT_VIEWS_FILENAME = ".resultViews.pjson"
"""Hidden sidecar next to ``workflow.pjson`` so GlueDb container validation ignores it."""


ResultViewKind = Literal[
    "workflow", "preview", "table", "state_slot", "artifact_path",
    "team_selection", "subset_team_stats",
]


RESULT_VIEW_KIND_WORKFLOW          : ResultViewKind = "workflow"
RESULT_VIEW_KIND_PREVIEW           : ResultViewKind = "preview"
RESULT_VIEW_KIND_TABLE             : ResultViewKind = "table"
RESULT_VIEW_KIND_STATE_SLOT        : ResultViewKind = "state_slot"
RESULT_VIEW_KIND_ARTIFACT_PATH     : ResultViewKind = "artifact_path"
RESULT_VIEW_KIND_TEAM_SELECTION    : ResultViewKind = "team_selection"
RESULT_VIEW_KIND_SUBSET_TEAM_STATS : ResultViewKind = "subset_team_stats"


class ResultView( base.BaseModel ):
    """Declarative descriptor for one tab in the results viewer.

    ``id`` is the stable tab identifier (must be unique within a workflow).
    ``label`` is the tab caption. ``kind`` selects the TypeScript renderer.

    Kind-specific fields:

    - ``state_slot`` — set ``stateSlot`` (workflow output slot name);
      ``inspect_executable`` enriches ``artifactPath`` from the persisted
      state container. ``model`` is an optional hint for the preview UI.
    - ``artifact_path`` — set ``artifactPath`` to a container-relative path
      (e.g. ``"outputs.gluedbc/parsed.pjson"``) known at definition time.
    - ``workflow`` — ignores kind-specific fields; renders the workflow
      graph, dependencies, step table, and frame logs.
    - ``preview`` — ignores kind-specific fields; renders the file preview
      pane driven by the container tree selection.
    """

    id           : str
    label        : str
    kind         : ResultViewKind
    stateSlot    : str | None = None
    model        : str | None = None
    artifactPath : str | None = None


class WorkflowResultView( ResultView ):
    """Default tab that renders the workflow graph, dependencies, and steps."""

    id    : str            = "workflow"
    label : str            = "Workflow"
    kind  : ResultViewKind = RESULT_VIEW_KIND_WORKFLOW


class PreviewResultView( ResultView ):
    """Default tab that renders the file preview pane for the tree selection."""

    id    : str            = "preview"
    label : str            = "Preview"
    kind  : ResultViewKind = RESULT_VIEW_KIND_PREVIEW


class TableResultView( ResultView ):
    """Default tab that renders sub-tabs per tabular state input/output slot."""

    id    : str            = "table"
    label : str            = "Table"
    kind  : ResultViewKind = RESULT_VIEW_KIND_TABLE


class ResultViewSpec( base.BaseModel ):
    """Container for a workflow's :class:`ResultView` list (persisted as pjson)."""

    views : list[ ResultView ] = []


def write_result_views( path: str | Path, views: list[ ResultView ]) -> None:
    """Persist *views* as :data:`RESULT_VIEWS_FILENAME` at *path* (overwrites)."""
    _validateUniqueIds( views )
    spec = ResultViewSpec( views=list( views ))
    api.write( spec, str( path ), datahandler="pjson", overwrite=True )


def read_result_views( path: str | Path ) -> list[ ResultView ] | None:
    """Load result views from *path*; ``None`` when missing or unreadable."""
    p = Path( path )
    if not p.exists():
        return None
    try:
        loaded = api.read( str( p ), datahandler="pjson" )
    except Exception:
        return None
    if isinstance( loaded, ResultViewSpec ):
        return list( loaded.views )
    if isinstance( loaded, dict ):
        try:
            return list( ResultViewSpec( **loaded ).views )
        except Exception:
            return None
    return None


def _validateUniqueIds( views: list[ ResultView ]) -> None:
    seen : set[ str ] = set()
    for view in views:
        if view.id in seen:
            raise ValueError( f"duplicate result view id: {view.id!r}" )
        seen.add( view.id )
