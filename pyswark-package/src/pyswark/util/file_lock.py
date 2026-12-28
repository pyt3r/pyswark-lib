"""
Cross-process re-entrant file lock and atomic-replace write helper.

Locks coordinate read-modify-write on shared GlueDb catalogs when multiple
processes (e.g. parallel ``pyswark-exec-slim`` containers bind-mounting the same
``arenas/<slug>.gluedbc``) mutate the same hub file. Within a single
process, the same lock is re-entrant per thread; across processes it is
exclusive via ``fcntl.flock``.

Posix-only (``fcntl``). Suitable for macOS / Linux dev and prod containers.
NFS is not supported (``flock`` semantics vary by mount).
"""

from __future__ import annotations

import fcntl
import os
import threading
from contextlib import contextmanager
from pathlib import Path

from pyswark.core.io import api


LOCK_DIRNAME = ".pyswark-locks"


_INSTANCES_LOCK: threading.Lock = threading.Lock()
_INSTANCES: dict[ str, "FileLock" ] = {}


class FileLock:
    """
    Re-entrant exclusive file lock backed by ``fcntl.flock``.

    The same instance is safe to re-enter on the same thread (counted depth).
    Different threads in the same process serialize through ``threading.RLock``.
    Different processes serialize through the underlying ``flock``.

    Use :func:`fileLock` to obtain a process-shared instance keyed by lock-file
    path so multiple in-process facades coordinate via the same RLock.
    """

    def __init__( self, path: Path ):
        self.path   = Path( path )
        self._rlock = threading.RLock()
        self._fd : int | None = None
        self._depth = 0

    def __enter__( self ):
        self._rlock.acquire()
        if self._depth == 0:
            self.path.parent.mkdir( parents=True, exist_ok=True )
            self._fd = os.open( str( self.path ), os.O_RDWR | os.O_CREAT, 0o644 )
            try:
                fcntl.flock( self._fd, fcntl.LOCK_EX )
            except Exception:
                os.close( self._fd )
                self._fd = None
                self._rlock.release()
                raise
        self._depth += 1
        return self

    def __exit__( self, exc_type, exc, tb ):
        self._depth -= 1
        if self._depth == 0:
            try:
                if self._fd is not None:
                    fcntl.flock( self._fd, fcntl.LOCK_UN )
            finally:
                if self._fd is not None:
                    os.close( self._fd )
                    self._fd = None
        self._rlock.release()
        return False


def fileLock( path: Path | str ) -> FileLock:
    """Return a process-shared :class:`FileLock` keyed by *path*."""
    key = str( Path( path ).resolve() )
    with _INSTANCES_LOCK:
        lock = _INSTANCES.get( key )
        if lock is None:
            lock = FileLock( Path( key ))
            _INSTANCES[ key ] = lock
        return lock


def catalogLock( catalogPath: Path | str ) -> FileLock:
    """
    Lock keyed to a catalog file (e.g. ``REGISTRY.db``).

    Lock file lives in a sibling ``.pyswark-locks/`` directory so the catalog's
    own directory is unchanged. Hidden ``.pyswark-locks/`` entries are skipped
    by :meth:`pyswark.gluedb.container.base.Base.getDirNames`.
    """
    catalog = Path( catalogPath )
    lock_dir  = catalog.parent / LOCK_DIRNAME
    lock_path = lock_dir / f"{catalog.name}.lock"
    return fileLock( lock_path )


def atomicWrite( data, uri: Path | str, datahandler: str | None = None, **kw ):
    """
    Write *data* to *uri* via temp-file + :func:`os.replace`.

    Avoids torn reads when another process opens the destination during write.
    Callers that need cross-process **exclusion** must wrap calls in
    :func:`catalogLock` for the destination; ``atomicWrite`` only guarantees
    that a reader sees the file in its old or new state, never partially
    written.

    When *datahandler* is omitted, it is resolved from the **target** URI's
    extension. The temp file uses a unique, hidden name whose own extension
    may not match any registered handler, so passing the resolved name through
    to :func:`pyswark.core.io.api.write` is required.
    """
    target = Path( uri )
    target.parent.mkdir( parents=True, exist_ok=True )
    if not datahandler:
        datahandler = _resolveDataHandlerName( target )
    # Hidden prefix (".") so BaseContainer.getDirNames skips it; suffix preserved
    # for human readability (handler is passed explicitly above).
    tmp = target.parent / f".{target.stem}.{os.getpid()}.{threading.get_ident()}.tmp{target.suffix}"
    try:
        api.write( data, tmp, datahandler=datahandler, overwrite=True, **kw )
        os.replace( tmp, target )
    except Exception:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise


def _resolveDataHandlerName( target: Path ) -> str | None:
    """Return a DataHandler enum name for *target* by extension; ``None`` if unknown."""
    from pyswark.core.io import guess as _guess
    from pyswark.core.io.datahandler import DataHandler

    try:
        klass = _guess.api( str( target ))
    except Exception:
        return None
    for member in DataHandler:
        try:
            if DataHandler.get( member.name ) is klass:
                return member.name
        except Exception:
            continue
    return None
