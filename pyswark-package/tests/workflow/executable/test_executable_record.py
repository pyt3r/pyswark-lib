from pathlib import Path
import shutil
import tempfile
import unittest

from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.record import ExecutableRecord

from workflow.executable.test_executable import buildExecutableContainer


class ExecutableRecordTestCases( unittest.TestCase ):
    def test_executable_toJson_round_trip_path_only( self ):
        tempdir = tempfile.mkdtemp()
        try:
            root = Path( buildExecutableContainer( tempdir ))
            exe = Executable( path=root )
            envelope = exe.toDict()
            self.assertEqual( envelope[ "model" ], "pyswark.workflow.executable.executable.Executable" )
            self.assertEqual( envelope[ "contents" ][ "path" ], str( root ))
            self.assertNotIn( "workflowContainer", envelope[ "contents" ])

            restored = Executable.fromDict( envelope )
            self.assertIsInstance( restored, Executable )
            self.assertEqual( Path( restored.path ), root )
            self.assertIsNotNone( restored.workflowContainer )
        finally:
            shutil.rmtree( tempdir )

    def test_record_round_trip( self ):
        record = ExecutableRecord(
            executableId = "etl-backtest-2022",
            app          = "baseball",
            containerUri = "CONTAINERS.gluedbc/pyswark-apps.gluedbc/baseball.gluedbc/etl-backtest-2022.gluedbc",
        )
        restored = ExecutableRecord.fromDict( record.toDict( ))
        self.assertEqual( restored.executableId, record.executableId )
        self.assertEqual( restored.containerUri, record.containerUri )

if __name__ == "__main__":
    unittest.main()
