from pyswark.lib.aenum import AliasEnum, Alias
from pyswark.lib.locate import locate

from pyswark.core import io
from pyswark.core.io import base


class DataHandler( AliasEnum ):
    _ROOT       = io.__name__

    DF_CSV      = f'{ _ROOT }.df.Csv', Alias( "df.csv" )
    DF_CSV_GZ   = f'{ _ROOT }.df.CsvGzip', Alias( "df.csv.gz" )
    DF_PARQUET  = f'{ _ROOT }.df.Parquet', Alias( "df.parquet" )
    JSON        = f'{ _ROOT }.json.Json', Alias( "json" )
    PJSON       = f'{ _ROOT }.json.Pjson', Alias( "pjson" )
    YAML_DOC    = f'{ _ROOT }.yaml.YamlDoc', Alias([ "yaml", "doc.yaml"])
    YAML_DOCS   = f'{ _ROOT }.yaml.YamlDocs', Alias( "docs.yaml" )
    PYTHON      = f'{ _ROOT }.python.Python', Alias( "python" )
    URL         = f'{ _ROOT }.url.Url', Alias( "url" )
    TEXT        = f'{ _ROOT }.text.Text', Alias( "file.text" )
    DB_CATALOG  = f'{ _ROOT }.db_catalog.DbCatalog', Alias( "db" )
    GLUEDB      = f'{ _ROOT }.db_catalog.DbCatalog', Alias( "gluedb" )
    STRING      = f'{ _ROOT }.string.String', Alias( "string" )

    @classmethod
    def get( cls, name ):
        klass = super().get( name ).klass
        if not ( klass and issubclass( klass, base.AbstractDataHandler )):
            raise ValueError( f"Invalid handler for entry = '{ name }' : '{ klass }'" )
        return klass

    @property
    def klass( self ):
        try:
            return locate( self.path )
        except LookupError:
            return None

    @property
    def path( self ):
        return self.value


def get( name ):
    return DataHandler.get( name )
