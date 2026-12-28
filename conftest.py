"""Collect unittest.TestCase classes whatever their names are.

pytest's default prefix is ``Test*``. These tests also use names such as
``FsTests`` and ``SmokeTest``. Helper classes such as ``TestStepMixin`` are
not ``TestCase`` subclasses and must not be collected.
"""

import unittest


def pytest_pycollect_makeitem(collector, name, obj):
    if isinstance(obj, type) and not issubclass(obj, unittest.TestCase):
        return []
    return None
