import json

from pyswark.lib.pydantic.ser_des import fromDict, toDict

from pyswark.core.io import decorate, base


class Kwargs( decorate.Kwargs ):

    PAYLOAD = { 
        "Json"  : { 'r': {}, 'w': { 'indent': 2 } },
        "Pjson" : { 'r': {}, 'w': { 'indent': 2 } },
    }


class Json( base.AbstractDataHandler ):
    MODE_R = 'r'
    MODE_W = 'w'

    @Kwargs.decorate( 'r' )
    def _read( self, fp, **kw ):
        return self.readStatic( fp, **kw )

    @staticmethod
    def readStatic( data, **kw ):
        return json.load( data, **kw )

    @Kwargs.decorate( 'w' )
    def _write( self, data, fp, **kw ):
        json.dump( data, fp, **kw )


class Pjson( Json ):

    @Kwargs.decorate( 'r' )
    def _read( self, fp, **kw ):
        dic = super()._read( fp, **kw )
        return fromDict( dic )

    @Kwargs.decorate( 'w' )
    def _write( self, data, fp, **kw ):
        from pyswark.core.models import db as core_db

        if isinstance( data, core_db.Db ) and data.catalogPath is not None:
            data = data.materializeInMemory()
        dic = toDict( data )
        super()._write( dic, fp, **kw )
