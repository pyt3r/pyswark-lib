import importlib

import pyswark


def test_top_level_import():
    assert pyswark.__version__ is not None


def test_submodules_importable():
    importlib.import_module("pyswark.core")
    importlib.import_module("pyswark.core.models")


def test_gdrive_fsspec_implementation_importable():
    assert importlib.import_module("pyswark.core.fsspec").GDriveFileSystem
