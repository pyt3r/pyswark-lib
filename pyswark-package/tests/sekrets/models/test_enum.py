import unittest

from pyswark.sekrets.models import enum as enum_models
from pyswark.sekrets.models import gdrive2 as gdrive2_model
from pyswark.sekrets.models import generic as generic_model


class TestModelsEnum( unittest.TestCase ):

    def test_enum_values_and_klass( self ):
        """Models enum should point to the correct Sekret classes via python:// URIs."""
        self.assertEqual(
            enum_models.Models.GENERIC.value,
            "python://pyswark.sekrets.models.generic.Sekret",
        )
        self.assertEqual(
            enum_models.Models.GDRIVE2.value,
            "python://pyswark.sekrets.models.gdrive2.Sekret",
        )

        generic_klass = enum_models.Models.GENERIC.klass
        gdrive2_klass = enum_models.Models.GDRIVE2.klass

        self.assertEqual((generic_klass.__module__, generic_klass.__name__ ),
            (generic_model.Sekret.__module__, generic_model.Sekret.__name__ ),
        )
        self.assertEqual((gdrive2_klass.__module__, gdrive2_klass.__name__ ),
            (gdrive2_model.Sekret.__module__, gdrive2_model.Sekret.__name__ ),
        )
