from pyswark.core.io import api as io_api
from pyswark.sekrets import api

TOY_YAML = """
---
name: woody
sekret: theres_a_snake_in_my_boot
description: Sheriff Woody - You've got a friend in me
---
name: buzz
sekret: to_infinity_and_beyond
description: Space Ranger - Falling with style
"""


def build_toy_db():
    sekrets = io_api.read(TOY_YAML, "string")
    db = api.Db()
    db.postAll(sekrets)
    return db
