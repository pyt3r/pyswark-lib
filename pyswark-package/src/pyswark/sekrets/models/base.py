from pyswark.lib.pydantic import base


class Sekret( base.BaseModel ):

    def extract( self ):
        return self.model_dump()
    
