"""Smoke test for the pyswark package."""

import importlib


def test_top_level_import() -> None:
    import pyswark

    assert pyswark.__version__ is not None


def test_submodules_importable() -> None:
    """Spot-check that core namespaces resolve."""
    importlib.import_module( "pyswark.core" )
    importlib.import_module( "pyswark.core.models" )


def test_gdrive_fsspec_implementation_importable() -> None:
    """Ensure the registered gdrive2 backend is fully importable."""
    importlib.import_module( "pyswark.core.fsspec.gdrive_implementations" )
