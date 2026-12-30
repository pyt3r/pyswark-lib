from pathlib import Path

import pyswark
from pyswark.infra.init import get_version


def test_dump_package_data_lists_files_that_exist():
    base = Path(pyswark.__file__).parent

    package_data = pyswark.dumpPackageData()

    listed = [name for name in package_data["pyswark"] if "*" not in name]
    assert listed
    assert [name for name in listed if not (base / name).exists()] == []


def test_get_version_matches_the_package_version():
    assert get_version(pyswark.__file__) == pyswark.__version__
