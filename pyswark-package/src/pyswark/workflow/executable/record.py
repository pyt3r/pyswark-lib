"""
Serializable executable registration payload (EXECUTABLES ``*.pjson``).
"""

from pyswark.lib.pydantic import base


class ExecutableRecord( base.BaseModel ):
    """
    Persisted definition for an executable registered in an arena.

    ``containerUri`` is relative to the arena root (e.g.
    ``CONTAINERS.gluedbc/pyswark-apps.gluedbc/baseball.gluedbc/etl-backtest-2022.gluedbc``)
    and points at the workflow ``.gluedbc`` container in the arena CONTAINERS
    branch.

    ``registrationUri`` points at the serialized
    :class:`~pyswark.arena.registration.registration.ExecutableRegistration`
    snapshot under ``REGISTRATIONS.gluedbc/`` (relative to the arena root).
    Empty when the executable was registered before snapshot persistence was
    introduced.
    """

    executableId    : str
    app             : str
    containerUri    : str
    registrationUri : str = ""
