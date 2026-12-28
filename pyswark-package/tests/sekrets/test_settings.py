import os
import unittest
from pathlib import Path
from unittest.mock import patch

from pyswark.sekrets import settings


class TestSekretsRoot( unittest.TestCase ):

    def test_sekrets_root_honors_pyswark_sekrets_root( self ):
        custom = Path( "/tmp/pyswark-test-sekrets-root" )
        with patch.dict( os.environ, { "PYSWARK_SEKRETS_ROOT": str( custom )}, clear=False ):
            self.assertEqual( settings.sekrets_root(), custom.resolve())

    def test_settings_gdrive2_uri_ends_with_gdrive2_pjson( self ):
        self.assertTrue( settings.Settings.GDRIVE2.uri.endswith( "gdrive2.pjson" ))


if __name__ == "__main__":
    unittest.main()
