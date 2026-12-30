from pathlib import Path

from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.record import ExecutableRecord

from workflow.executable.helpers import buildExecutableContainer


def test_executable_to_json_round_trip_path_only(tmp_path):
    root = Path(buildExecutableContainer(tmp_path))
    exe = Executable(path=root)

    envelope = exe.toDict()

    assert envelope["model"] == "pyswark.workflow.executable.executable.Executable"
    assert envelope["contents"]["path"] == str(root)
    assert "workflowContainer" not in envelope["contents"]

    restored = Executable.fromDict(envelope)
    assert isinstance(restored, Executable)
    assert Path(restored.path) == root
    assert restored.workflowContainer is not None


def test_record_round_trip():
    record = ExecutableRecord(
        executableId="etl-backtest-2022",
        app="baseball",
        containerUri="CONTAINERS.gluedbc/pyswark-apps.gluedbc/baseball.gluedbc/etl-backtest-2022.gluedbc",
    )

    restored = ExecutableRecord.fromDict(record.toDict())

    assert restored.executableId == record.executableId
    assert restored.containerUri == record.containerUri


def test_to_record_and_from_record_round_trip(tmp_path):
    root = Path(buildExecutableContainer(tmp_path))
    exe = Executable(path=root)

    record = exe.toRecord(executableId="run-1", app="demo", arenaRoot=tmp_path)
    restored = Executable.fromRecord(record, arenaRoot=tmp_path)

    assert record.containerUri == root.relative_to(tmp_path).as_posix()
    assert Path(restored.path) == root
