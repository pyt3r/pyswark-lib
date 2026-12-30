import runpy
import shutil
from pathlib import Path

import pytest
from pyswark.folio import Folio

PROJECT = Path(__file__).parents[4] / "examples" / "folio"


@pytest.fixture
def project(tmp_path, monkeypatch):
    copy = shutil.copytree(PROJECT, tmp_path / "folio")
    monkeypatch.chdir(copy)
    return copy


def _run(script, capsys):
    runpy.run_path(script, run_name="__main__")
    return capsys.readouterr().out


@pytest.mark.parametrize("script", ["analysis.py", "reporting.py"])
def test_changing_the_catalog_changes_both_scripts(project, capsys, script):
    before = _run(script, capsys)

    with Folio.open("inventory.yaml") as folio:
        folio.put({**folio.extract("analysis"), "window": 120}, name="analysis")
        folio.save()
    after = _run(script, capsys)

    assert "60-day" in before and "120-day" in after
    assert "JPM" in before and "BAC" in before
    assert before.splitlines()[1:] != after.splitlines()[1:]
