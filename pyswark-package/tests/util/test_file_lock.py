"""
Unit tests for :mod:`pyswark.util.file_lock`.

Cover the cross-process lock primitive, re-entrancy, and the atomic write
helper that protects shared GlueDb hub files.
"""

from __future__ import annotations

import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
import shutil
import tempfile

from pyswark.util.file_lock import FileLock, atomicWrite, catalogLock, fileLock


class FileLockReentryTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = Path( tempfile.mkdtemp() )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_fileLock_returns_same_instance_per_path( self ):
        a = fileLock( self.tempdir / "x.lock" )
        b = fileLock( self.tempdir / "x.lock" )
        self.assertIs( a, b )

    def test_reentrant_same_thread( self ):
        lock = fileLock( self.tempdir / "r.lock" )
        with lock:
            with lock:
                self.assertTrue( ( self.tempdir / "r.lock" ).exists() )

    def test_serialises_threads_within_process( self ):
        lock = fileLock( self.tempdir / "serial.lock" )
        observed = []

        def worker( tag: str ):
            with lock:
                observed.append( ( "enter", tag ) )
                time.sleep( 0.05 )
                observed.append( ( "exit", tag ) )

        with ThreadPoolExecutor( max_workers=4 ) as ex:
            wait([ ex.submit( worker, str( i )) for i in range( 4 ) ])

        for i in range( 0, len( observed ), 2 ):
            self.assertEqual( observed[ i ][ 0 ], "enter" )
            self.assertEqual( observed[ i + 1 ][ 0 ], "exit" )
            self.assertEqual( observed[ i ][ 1 ], observed[ i + 1 ][ 1 ] )


class AtomicWriteTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = Path( tempfile.mkdtemp() )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_atomicWrite_replaces_target( self ):
        target = self.tempdir / "config.json"
        atomicWrite({ "a": 1 }, target )
        self.assertEqual( json.loads( target.read_text() ), { "a": 1 })
        atomicWrite({ "a": 2 }, target )
        self.assertEqual( json.loads( target.read_text() ), { "a": 2 })

    def test_atomicWrite_no_leftover_temp( self ):
        target = self.tempdir / "config.json"
        atomicWrite({ "a": 1 }, target )
        leftovers = [ p.name for p in self.tempdir.iterdir() if p.name != target.name ]
        self.assertEqual( leftovers, [], f"unexpected leftover files: {leftovers}" )

    def test_catalogLock_lock_file_in_subdir( self ):
        catalog = self.tempdir / "X.db"
        catalog.write_text( "{}" )
        with catalogLock( catalog ):
            lock_dir = self.tempdir / ".pyswark-locks"
            self.assertTrue( lock_dir.exists() )
            self.assertTrue( ( lock_dir / "X.db.lock" ).exists() )


if __name__ == "__main__":
    unittest.main()
