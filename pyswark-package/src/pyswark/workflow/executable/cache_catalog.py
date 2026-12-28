"""
Frame output cache catalog contract.

GlueDb implementations (e.g. under arena ``CACHE.gluedbc``) store one child entry
per frame signature; each entry is a flat simple container (``<Model>-<ver>-<inputs>.gluedbc``)
with output slots at the entry root. Unit tests use in-memory subclasses of
:class:`CacheCatalogInterface`.
"""

from __future__ import annotations

import hashlib

from pydantic import ConfigDict

from pyswark.lib.pydantic import base


INPUT_SIGNATURE_PREFIX_LEN = 16


def digest_prefix( text: str, *, length: int = INPUT_SIGNATURE_PREFIX_LEN ) -> str:
    """First *length* hex characters of ``sha256(text)`` (default 16)."""
    return hashlib.sha256( str( text ).encode( "utf-8" )).hexdigest()[ :length ]


def names_matching_group( names, group: str | None ) -> list[ str ]:
    """
    Filter *names* by executable/cache entry group prefix.

    When *group* is ``None``, returns all *names*. Otherwise returns names equal
    to *group* or starting with ``f"{group}-"`` (same rule as registry
    :meth:`~pyswark.arena.registry.Registry.getNames`).
    """
    names = list( names )
    if group is None:
        return names
    prefix = f"{group}-"
    return [ name for name in names if name == group or name.startswith( prefix )]


def model_class_label( model_uri: str ) -> str:
    """Short model class name from a URI or dotted path (last segment)."""
    return model_uri.rsplit( ".", 1 )[ -1 ]


def input_signature_prefix( input_signature ) -> str:
    """First :data:`INPUT_SIGNATURE_PREFIX_LEN` characters of the inputs hash."""
    return str( input_signature )[ :INPUT_SIGNATURE_PREFIX_LEN ]


def _signature_parts( signature ) -> tuple[ str, int | None, str ]:
    """Return ``(model_class, version, input_prefix)`` from a frame signature tuple."""
    if not signature:
        return "", None, ""
    head = signature[ 0 ]
    if isinstance( head, ( tuple, list )):
        model_uri = head[ 0 ] if len( head ) >= 1 else ""
        version   = head[ 1 ] if len( head ) >= 2 else None
        inp       = signature[ 1 ] if len( signature ) >= 2 else ""
        return model_class_label( str( model_uri )), version, input_signature_prefix( inp )
    model_uri, version = _signature_model_head( signature )
    inp = signature[ 2 ] if len( signature ) >= 3 else ""
    label = model_class_label( model_uri ) if model_uri else ""
    return label, version, input_signature_prefix( inp )


def cache_entry_name( signature ) -> str:
    """
    Hub slot / directory name for a frame signature: ``<ModelClass>-<version>-<inputs>``.

    *version* is ``0`` when the signature version is ``None``; *inputs* is the first
    :data:`INPUT_SIGNATURE_PREFIX_LEN` characters of the frame inputs signature hash.
    """
    model, version, input_prefix = _signature_parts( signature )
    version_part = "0" if version is None else str( version )
    return f"{model}-{version_part}-{input_prefix}"


def cache_entry_model_label( entry_hub_name: str ) -> str | None:
    """
    Model class from a cache entry hub name (``cache_entry_name`` without ``.gluedbc``).

    Names are ``<ModelClass>-<version>-<inputs>``; the model class may not contain ``-``.
    """
    parts = entry_hub_name.rsplit( "-", 2 )
    if len( parts ) != 3:
        return None
    return parts[ 0 ]


def _signature_model_head( signature ) -> tuple[ str | None, int | None ]:
    """
    Return ``(model_uri, model_version)`` from a frame signature tuple.

    Signatures are ``(model_class, model_version, input_hash_prefix)``.
    """
    if not signature:
        return None, None
    head = signature[ 0 ]
    if not isinstance( head, str ):
        return None, None
    ver = signature[ 1 ] if len( signature ) >= 2 else None
    return head, ver


def signature_model_uri( signature ) -> str | None:
    """Model URI from a frame signature tuple."""
    uri, _ = _signature_model_head( signature )
    return uri


def signature_model_version( signature ) -> int | None:
    """Configured model version from a frame signature, if present."""
    _, ver = _signature_model_head( signature )
    return ver


def signature_matches_model( signature, model ) -> bool:
    """Whether *signature* belongs to the given step model class or URI string."""
    stored_uri = signature_model_uri( signature )
    if stored_uri is None:
        return False
    resolved = resolve_model_uri( model )
    if stored_uri == resolved:
        return True
    return model_class_label( stored_uri ) == model_class_label( resolved )


def resolve_model_uri( model ) -> str:
    """
    Resolve a step model class or URI string to the signature ``model_uri`` value.

    Accepts a :class:`~pyswark.workflow.step.model.StepModel` subclass or the same
    dotted path / :meth:`~pyswark.lib.pydantic.base.BaseModel.getModelUri` string
    stored in frame signatures.
    """
    if isinstance( model, str ):
        return model
    if isinstance( model, type ) and issubclass( model, base.BaseModel ):
        return model.getUri()
    raise TypeError(
        "model must be a StepModel subclass or model URI string; "
        f"got {type( model ).__name__}"
    )


class CacheCatalogInterface( base.BaseModel ):
    """Lookup and persist cached frame outputs keyed by frame signature."""

    model_config = ConfigDict( arbitrary_types_allowed=True )

    def __contains__( self, signature ):
        raise NotImplementedError

    def extract( self, signature, executor ):
        """Return cached step outputs ``{state_name: value, ...}``."""
        raise NotImplementedError

    def postWithThreadPoolExecutor( self, payload, executor, *, output_slot_uris=None ):
        """
        Persist ``{signature: outputs}``; returns futures like :class:`BaseContainer`.

        *output_slot_uris* maps each *signature* to ``{state_slot: leaf_uri}``
        (e.g. ``{"html": "html.html"}``) so non-``pjson`` slots match workflow state.
        """
        raise NotImplementedError

    def purgeIndividual( self, name: str ) -> int:
        """
        Remove a single cache hub entry by exact *name*.

        Returns ``1`` if an entry was removed, ``0`` if *name* was not present.
        """
        raise NotImplementedError

    def purgeGroup( self, group: str | None = None ) -> int:
        """
        Purge every cache hub name matching *group* (``None`` = all entries).

        Parameters
        ----------
        group
            Prefix filter (see :func:`names_matching_group`). ``None`` removes
            every entry under the catalog.
        """
        raise NotImplementedError

    def purgeForModel( self, model ) -> int:
        """
        Remove cache entries whose frame signature matches *model*.

        *model* is a :class:`~pyswark.workflow.step.model.StepModel` subclass or
        the model URI string used in signatures.
        """
        raise NotImplementedError

    def purgeSignature( self, signature ) -> bool:
        """Remove one cache entry. Returns ``True`` if an entry was removed."""
        raise NotImplementedError
