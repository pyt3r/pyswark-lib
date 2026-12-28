from typing import List
import unittest

import numpy as np

from pyswark.core.models import converter
from pyswark.core.models import xputs
from pyswark.lib.pydantic import ser_des


class TestCase( unittest.TestCase ):

    def test_toarray_model( self ):
        model = ToArray([ 1, 2, 3])
        self.assertIsInstance( model.outputs, np.ndarray )

    def test_ser_des( self ):
        model = ToArray([ 1, 2, 3])
        ser = ser_des.toJson( model )
        des = ser_des.fromJson( ser )
        np.testing.assert_array_equal( model.outputs, des.outputs )


class Inputs( xputs.BaseInputs ):
    data: List


class ToArray( converter.ConverterModel ):
    inputs: Inputs

    @staticmethod
    def convert( inputs: Inputs ):
        return np.array( inputs.data )
