from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.execution_details import DETAILS_FILENAME, read_details

from workflow.executable.helpers import buildCacheableExecutableContainer
from workflow.helpers import DictCacheCatalog


def test_get_details_reports_cache_hit_on_second_run(tmp_path):
    cache = DictCacheCatalog()
    path = buildCacheableExecutableContainer(tmp_path)
    Executable(path=path).run(cacheCatalog=cache, consumeCache=True, produceCache=True)
    Executable(path=path).run(cacheCatalog=cache, consumeCache=True, produceCache=True)

    df = Executable(path=path).getDetails()
    frame = Executable(path=path).getFramesContainer().extract("0")

    assert len(df) == 1
    assert df.iloc[0]["status"] == ExecutionStatus.SUCCESS
    assert df.iloc[0]["cacheHit"]
    assert df.iloc[0]["elapsedSeconds"] == 0.0
    assert frame.executionMetrics.status == ExecutionStatus.CACHE_HIT


def test_run_persists_cache_hit_as_success_with_cache_hit_flag(tmp_path):
    cache = DictCacheCatalog()
    path = buildCacheableExecutableContainer(tmp_path)
    Executable(path=path).run(cacheCatalog=cache, consumeCache=True, produceCache=True)
    Executable(path=path).run(cacheCatalog=cache, consumeCache=True, produceCache=True)

    details = read_details(path / DETAILS_FILENAME)

    assert details is not None
    assert details.rows[0].status == ExecutionStatus.SUCCESS
    assert details.rows[0].cacheHit


def test_cache_hit_populates_state_outputs_on_new_executable_path(tmp_path):
    cache = DictCacheCatalog()
    path_a = buildCacheableExecutableContainer(tmp_path / "run-a")
    Executable(path=path_a).run(cacheCatalog=cache, consumeCache=True, produceCache=True)

    path_b = buildCacheableExecutableContainer(tmp_path / "run-b")
    exe_b = Executable(path=path_b)
    exe_b.run(cacheCatalog=cache, consumeCache=True, produceCache=True)

    out_path = exe_b.getStateContainer().outputs.path / "d.pjson"
    assert out_path.exists()
    assert exe_b.getStateContainer().outputs.extract("d").d == 2235
