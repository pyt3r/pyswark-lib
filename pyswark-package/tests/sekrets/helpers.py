from pyswark.core import io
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
    sekrets = io.parse(TOY_YAML)
    db = api.Db()
    db.post_many(sekrets)
    return db
