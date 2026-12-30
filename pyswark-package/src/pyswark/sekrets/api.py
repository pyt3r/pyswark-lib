"""
Secrets Management API
======================

This module provides a secure API for accessing credentials and secrets.
Secrets are stored in Folio catalogs organized by protocol and accessed
by username.

Security Note
-------------
This module connects to encrypted secret stores. Actual credentials
should never be committed to source control.

Example
-------
>>> from pyswark.sekrets import api
>>>
>>> # Get credentials for a specific service
>>> creds = api.get('myusername', 'sgdrive2')
"""

import threading

_hub = None
_lock = threading.Lock()


def get( name, protocol=None ):
    """
    Retrieve credentials for a name and protocol.

    Parameters
    ----------
    protocol : str
        The protocol/service name (e.g., 'gdrive2').
    name : str
        The username/identifier for the credential.

    Returns
    -------
    Any
        The credential object (structure depends on protocol).

    Example
    -------
    >>> creds = get('myuser', 'sgdrive2')
    """
    hub = getHub()
    if protocol is not None:
        return hub.extract( protocol ).extract( name )

    # Search backwards so a later catalog wins, as it does in hub.combined().
    for protocol in reversed( hub.names()):
        catalog = hub.extract( protocol )
        if name in catalog:
            return catalog.extract( name )
    from pyswark.folio.folio import RecordNotFoundError
    raise RecordNotFoundError( f"no record named {name!r}" )



def getHub():
    """
    Get the central secrets hub, building it on first use.

    Returns
    -------
    Hub
        The hub containing all protocol-specific secret databases.
    """
    global _hub
    with _lock:
        if _hub is None:
            from pyswark.sekrets import hubdata
            _hub = hubdata.build()
        return _hub


def getDb( protocol ):
    """
    Get the secrets database for a protocol.

    Parameters
    ----------
    protocol : str
        The protocol name.

    Returns
    -------
    pyswark.sekrets.db.Db
        The secrets database for this protocol.
    """
    hub = getHub()
    return hub.extract( protocol )


def Db():
    """ create a new database """
    from pyswark.sekrets import db
    return db.Db()

def sekret( name ):
    """ Get the model for a sekret """
    from pyswark.sekrets.models.enum import Models
    return Models.get( name ).klass
