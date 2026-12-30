from pyswark.workflow.graph import GraphEdge, GraphNode, WorkflowGraphSpec, _dot_escape
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow


class ProduceA(StepModel):
    def execute(self):
        return self.Return({"a": 1})


class ConsumeAProduceBC(StepModel):
    a: int

    def execute(self):
        return self.Return({"b": self.a + 1, "c": self.a + 2})


class ConsumeCProduceD(StepModel):
    c: int

    def execute(self):
        return self.Return({"d": self.c * 2})


class PassThrough(StepModel):
    x: dict

    def execute(self):
        return self.Return({"y": self.x})


class AddModel(StepModel):
    a: int
    b: int

    def execute(self):
        return self.Return({"c": self.a + self.b})


def _abc_workflow() -> Workflow:
    return Workflow(
        steps=[
            Step(model=ProduceA, inputs={}, outputs={"a": "a"}),
            Step(
                model=ConsumeAProduceBC,
                inputs={"a": "a"},
                outputs={"b": "b", "c": "c"},
            ),
            Step(
                model=ConsumeCProduceD,
                inputs={"c": "c"},
                outputs={"d": "d"},
            ),
        ]
    )


def test_dependency_matrix_abc_chain():
    matrix = _abc_workflow().getStateDependencyMatrix()
    idx = {name: i for i, name in enumerate(matrix.slots)}

    def cell(row: str, col: str) -> bool:
        return matrix.depends[idx[row]][idx[col]]

    def direct(row: str, col: str) -> bool:
        return matrix.directDepends[idx[row]][idx[col]]

    assert matrix.slots == ["a", "b", "c", "d"]
    assert not cell("a", "a")
    assert not cell("a", "b")
    assert cell("b", "a")
    assert cell("c", "a")
    assert cell("d", "a")
    assert cell("d", "c")
    assert not cell("d", "b")
    assert direct("b", "a")
    assert direct("c", "a")
    assert direct("d", "c")
    assert not direct("d", "a")
    assert matrix.toDict()["slots"] == matrix.slots


def test_graph_spec_has_start_and_state_nodes():
    spec = _abc_workflow().getGraphSpec()
    kinds = {node.kind for node in spec.nodes}

    assert "start" in kinds
    assert "step" in kinds
    assert "state" in kinds
    assert spec.externalInputs == []
    payload = spec.toDict()
    assert payload["producesOutputs"] == spec.producesOutputs
    assert payload["edges"][0]["from"] == spec.edges[0].from_


def test_dependency_matrix_clears_unproduced_external_inputs():
    wf = Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c"},
            ),
        ]
    )

    matrix = wf.getStateDependencyMatrix()
    idx = {name: i for i, name in enumerate(matrix.slots)}

    assert matrix.slots == ["external.a", "external.b", "external.c"]
    assert matrix.depends[idx["external.a"]] == [False, False, False]
    assert matrix.directDepends[idx["external.b"]] == [False, False, False]
    assert matrix.depends[idx["external.c"]][idx["external.a"]]
    assert matrix.depends[idx["external.c"]][idx["external.b"]]


def test_graph_spec_external_inputs_from_schema():
    wf = Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c"},
            ),
        ]
    )

    spec = wf.getGraphSpec()
    start_edges = [e for e in spec.edges if e.kind == "external"]

    assert spec.externalInputs == ["external.a", "external.b"]
    assert len(start_edges) == 2


def test_graph_spec_uses_state_slots_for_depends_edges():
    wf = Workflow(
        steps=[
            Step(model=PassThrough, inputs={"a": "x"}, outputs={"y": "mid"}),
            Step(model=PassThrough, inputs={"mid": "x"}, outputs={"y": "out"}),
        ]
    )

    spec = wf.getGraphSpec()
    depends = [e for e in spec.edges if e.kind == "depends"]

    assert len(depends) == 1
    assert depends[0].label == "mid"


def test_to_dot_contains_nodes_and_edges():
    dot = _abc_workflow().toDot()

    assert "digraph Workflow" in dot
    assert '"step:0"' in dot
    assert '"state:a"' in dot
    assert "->" in dot


def test_dot_escape_none_is_empty():
    assert _dot_escape(None) == ""


def test_to_dot_escapes_quotes_in_labels():
    spec = WorkflowGraphSpec(
        nodes=[
            GraphNode(id="start", kind="start", label='Start "run"', lod="detail"),
        ],
        edges=[
            GraphEdge(
                id="e0",
                from_="start",
                to="start",
                label='go "now"',
                kind="external",
                lod="detail",
            ),
        ],
        externalInputs=[],
        producesOutputs=[],
    )

    dot = spec.toDot()

    assert r"Start \"run\"" in dot
    assert r"go \"now\"" in dot
