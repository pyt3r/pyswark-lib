"""
Workflow graph and state dependency analysis.

Builds a portable graph specification (with Graphviz DOT export) and a
transitive state-slot dependency matrix from a :class:`~pyswark.workflow.workflow.Workflow`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pyswark.lib.pydantic import base

if TYPE_CHECKING:
    from pyswark.workflow.workflow import Workflow


GraphNodeKind = Literal[ "start", "step", "state" ]
GraphEdgeKind = Literal[ "consumes", "produces", "depends", "external" ]
GraphLod      = Literal[ "pipeline", "detail" ]


class GraphNode( base.BaseModel ):
    id         : str
    kind       : GraphNodeKind
    label      : str
    stepIndex  : int | None = None
    stateSlot  : str | None = None
    model      : str | None = None
    modelVersion : int | None = None
    lod        : GraphLod


class GraphEdge( base.BaseModel ):
    id    : str
    from_ : str
    to    : str
    label : str | None = None
    kind  : GraphEdgeKind
    lod   : GraphLod

    def toDict( self ) -> dict:
        return {
            "id"    : self.id,
            "from"  : self.from_,
            "to"    : self.to,
            "label" : self.label,
            "kind"  : self.kind,
            "lod"   : self.lod,
        }


class WorkflowGraphSpec( base.BaseModel ):
    nodes           : list[ GraphNode ]
    edges           : list[ GraphEdge ]
    externalInputs  : list[ str ]
    producesOutputs : list[ str ]

    def toDict( self ) -> dict:
        return {
            "nodes"           : [ node.model_dump() for node in self.nodes ],
            "edges"           : [ edge.toDict() for edge in self.edges ],
            "externalInputs"  : self.externalInputs,
            "producesOutputs" : self.producesOutputs,
        }

    def toDot( self ) -> str:
        """Render this graph as a Graphviz DOT digraph."""
        lines = [ 'digraph Workflow {', '  rankdir=LR;', '  node [ fontsize=10 ];' ]

        shape_by_kind = {
            "start" : "Mdiamond",
            "step"  : "box",
            "state" : "ellipse",
        }
        for node in self.nodes:
            shape = shape_by_kind.get( node.kind, "ellipse" )
            attrs = [ f'label="{_dot_escape( node.label )}"', f'shape={shape}' ]
            if node.kind == "step":
                attrs.append( 'style=filled' )
                attrs.append( 'fillcolor="#dbeafe"' )
            elif node.kind == "start":
                attrs.append( 'style=filled' )
                attrs.append( 'fillcolor="#dcfce7"' )
            elif node.kind == "state":
                attrs.append( 'fillcolor="#fef3c7"' )
                attrs.append( 'style=filled' )
            lines.append( f'  "{node.id}" [ {", ".join( attrs )} ];' )

        for edge in self.edges:
            label = f' label="{_dot_escape( edge.label )}"' if edge.label else ""
            lines.append( f'  "{edge.from_}" -> "{edge.to}" [{label.lstrip()}];' )

        lines.append( "}" )
        return "\n".join( lines )


class StateDependencyMatrix( base.BaseModel ):
    """
    Row *i* is slot ``slots[i]`` as a **produced** output; column *j* is
    ``slots[j]`` as a **consumed** input. ``directDepends[i][j]`` is true when
    a single step both produces row-slot and consumes col-slot;
    ``depends[i][j]`` is true when producing row-slot requires consuming
    col-slot directly **or** transitively (through intermediate slots).
    """

    slots         : list[ str ]
    directDepends : list[ list[ bool ]]
    depends       : list[ list[ bool ]]

    def toDict( self ) -> dict:
        return {
            "slots"         : self.slots,
            "directDepends" : self.directDepends,
            "depends"       : self.depends,
        }


def _dot_escape( text: str | None ) -> str:
    if text is None:
        return ""
    return text.replace( "\\", "\\\\" ).replace( '"', '\\"' )


def _state_id( slot: str ) -> str:
    return f"state:{slot}"


def _step_id( idx: int ) -> str:
    return f"step:{idx}"


def _short_model_name( model: str ) -> str:
    return model.rsplit( ".", 1 )[ -1 ]


def buildGraphSpec( workflow: Workflow ) -> WorkflowGraphSpec:
    """Derive a multi-LOD workflow graph from *workflow* step I/O mappings."""
    schema          = workflow.getStateSchema()
    external        = list( schema.requiredInputs )
    produces        = list( schema.producesOutputs )
    nodes           : list[ GraphNode ] = []
    edges           : list[ GraphEdge ] = []
    state_nodes     : set[ str ]        = set()
    produced_by     : dict[ str, int ]  = {}
    edge_seq        = 0

    def add_edge(
        from_id: str,
        to_id: str,
        *,
        kind: GraphEdgeKind,
        lod: GraphLod,
        label: str | None = None,
    ) -> None:
        nonlocal edge_seq
        edges.append( GraphEdge(
            id    = f"e{edge_seq}",
            from_ = from_id,
            to    = to_id,
            label = label,
            kind  = kind,
            lod   = lod,
        ))
        edge_seq += 1

    def ensure_state_node( slot: str ) -> str:
        node_id = _state_id( slot )
        if node_id not in state_nodes:
            state_nodes.add( node_id )
            nodes.append( GraphNode(
                id        = node_id,
                kind      = "state",
                label     = slot,
                stateSlot = slot,
                lod       = "detail",
            ))
        return node_id

    nodes.append( GraphNode(
        id    = "start",
        kind  = "start",
        label = "Start",
        lod   = "detail",
    ))

    for slot in external:
        state_id = ensure_state_node( slot )
        add_edge( "start", state_id, kind="external", lod="detail", label=slot )

    for i, step in enumerate( workflow.steps ):
        short    = _short_model_name( step.model )
        step_nid = _step_id( i )
        nodes.append( GraphNode(
            id           = step_nid,
            kind         = "step",
            label        = short,
            stepIndex    = i,
            model        = step.model,
            modelVersion = step.modelVersion,
            lod          = "pipeline",
        ))

        for slot in step.getStepInputs():
            state_id = ensure_state_node( slot )
            add_edge( state_id, step_nid, kind="consumes", lod="detail", label=slot )
            if slot in produced_by:
                add_edge(
                    _step_id( produced_by[ slot ]),
                    step_nid,
                    kind="depends",
                    lod="pipeline",
                    label=slot,
                )

        for slot in step.getStepOutputs():
            state_id = ensure_state_node( slot )
            add_edge( step_nid, state_id, kind="produces", lod="detail", label=slot )
            produced_by[ slot ] = i

    return WorkflowGraphSpec(
        nodes           = nodes,
        edges           = edges,
        externalInputs  = external,
        producesOutputs = produces,
    )


def buildStateDependencyMatrix( workflow: Workflow ) -> StateDependencyMatrix:
    """Build transitive produced-on-consumed dependency matrix for state slots."""
    schema = workflow.getStateSchema()
    slots  : list[ str ] = []
    seen   : set[ str ]  = set()
    for name in schema.requiredInputs + schema.producesOutputs:
        if name not in seen:
            seen.add( name )
            slots.append( name )

    n       = len( slots )
    idx     = { name: i for i, name in enumerate( slots )}
    depends = [[ False for _ in range( n )] for _ in range( n )]

    produced_slots = set( schema.producesOutputs )

    for step in workflow.steps:
        inputs  = step.getStepInputs()
        outputs = step.getStepOutputs()
        for out_slot in outputs:
            if out_slot not in idx:
                continue
            row = idx[ out_slot ]
            for in_slot in inputs:
                if in_slot not in idx:
                    continue
                depends[ row ][ idx[ in_slot ]] = True

    direct_depends = [ row[ : ] for row in depends ]

    for k in range( n ):
        for i in range( n ):
            if not depends[ i ][ k ]:
                continue
            for j in range( n ):
                if depends[ k ][ j ]:
                    depends[ i ][ j ] = True

    # Rows for slots that are never produced stay all-false (e.g. external-only inputs).
    for i, slot in enumerate( slots ):
        if slot not in produced_slots:
            depends[ i ]        = [ False for _ in range( n )]
            direct_depends[ i ] = [ False for _ in range( n )]

    return StateDependencyMatrix(
        slots         = slots,
        directDepends = direct_depends,
        depends       = depends,
    )
