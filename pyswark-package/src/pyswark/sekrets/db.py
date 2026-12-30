"""A catalog that stores only secrets."""

from pyswark.gluedb import db
from pyswark.sekrets.models import base, generic


class Db(db.Base):
    """A catalog of :class:`~pyswark.sekrets.models.base.Sekret` models.

    A dict, or JSON or YAML text, becomes a generic secret. Its ``name`` key
    names the record unless ``name=`` is given.

    >>> secrets = Db()
    >>> _ = secrets.post("name: demo\\nsekret: example")
    >>> secrets.extract("demo")["sekret"]
    'example'
    """

    allowed_models = base.Sekret
    default_model = generic.Sekret
