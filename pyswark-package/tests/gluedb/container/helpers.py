from pathlib import Path
import random

from pyswark.gluedb.container import builder


def sample_payloads( names: str = "abc", seed: int = 42 ) -> dict[ str, dict ]:
    rng = random.Random( seed )
    return { 
        name: { "key": name, "v": rng.randint( 1, 10_000 ) }
        for name in names
    }


def buildSimpleContainer( parent, container_name: str = "sample.gluedbc", input_names: str = "abc", output_names: str = "d" ):
    simple = builder.Simple( path=Path( parent ) / container_name )

    for name, payload in sample_payloads( input_names ).items():
        simple.post( f"{name}.json", payload )

    for name in output_names:
        simple.post( f"{name}.pjson" )

    return simple
