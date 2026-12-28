import unittest

from pyswark.core.io.iodef import DEFAULT_STATE_SLOT_EXTENSION, IoDef
from pyswark.lib.pydantic import ser_des


class TestIoDef( unittest.TestCase ):

    def test_extension_normalization( self ):
        self.assertEqual( IoDef( extension=".csv" ).normalizedExtension(), "csv" )
        self.assertEqual( IoDef( extension="" ).normalizedExtension(), DEFAULT_STATE_SLOT_EXTENSION )

    def test_slot_basename( self ):
        self.assertEqual( IoDef( extension="yaml" ).slotBasename( "state_y" ), "state_y.yaml" )

    def test_hub_put_kwargs_includes_handler_and_write_side( self ):
        iodef = IoDef(
            extension          = "txt",
            datahandler        = "text",
            kw                 = { "encoding": "utf-8" },
            datahandlerWrite   = "json",
            kwWrite            = { "indent": 2 },
        )
        self.assertEqual(
            iodef.hubPutKwargs(),
            { 
                "extension"        : "txt",
                "datahandler"      : "text",
                "kw"               : { "encoding": "utf-8" },
                "datahandlerWrite" : "json",
                "kwWrite"          : { "indent": 2 },
            },
        )

    def test_toJson_round_trip( self ):
        iodef = IoDef( extension="csv", datahandler="df" )
        self.assertEqual( ser_des.fromJson( iodef.toJson( )), iodef )


if __name__ == "__main__":
    unittest.main()
