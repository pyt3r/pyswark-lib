import unittest

from pyswark.util.execution import (


    ExecutionLogRecord,
    ExecutionMetrics,
    ExecutionStatus,
    captureFrameLogs,
    measureExecution,
)
from pyswark.util.log import logger


class TestCaptureFrameLogs( unittest.TestCase ):
    def test_capture_records_pyswark_logger_lines( self ):
        with captureFrameLogs() as buf:
            logger.info( "frame-boundary-test" )

        records = buf.records()
        self.assertEqual( len( records ), 1 )
        self.assertIsInstance( records[ 0], ExecutionLogRecord )
        self.assertEqual( records[ 0 ].level, "INFO" )
        self.assertEqual( records[ 0 ].logger, "pyswark" )
        self.assertEqual( records[ 0 ].message, "frame-boundary-test" )

    def test_capture_is_scoped_to_context( self ):
        with captureFrameLogs() as buf:
            logger.warning( "inside" )
        logger.warning( "outside" )

        self.assertEqual( len( buf.records( )), 1 )
        self.assertEqual( buf.records()[ 0 ].message, "inside" )


class TestMeasureExecutionLogs( unittest.TestCase ):
    def test_measureExecution_attaches_logs_to_metrics( self ):
        def work():
            logger.info( "during-work" )
            return 7

        metrics, result, error = measureExecution( work )

        self.assertIsNone( error )
        self.assertEqual( result, 7 )
        self.assertEqual( metrics.status, ExecutionStatus.SUCCESS )
        self.assertEqual( len( metrics.logs ), 1 )
        self.assertEqual( metrics.logs[ 0 ].message, "during-work" )

    def test_formatLogs_joins_lines_like_console( self ):
        metrics = ExecutionMetrics(
            status=ExecutionStatus.SUCCESS,
            elapsedSeconds=0.01,
            peakMemoryGiB=0.0,
            logs=[ ExecutionLogRecord(
                    timestamp="2026-05-18T00:00:00+00:00",
                    level="INFO",
                    logger="pyswark",
                    message="first",
                ),
                ExecutionLogRecord(
                    timestamp="2026-05-18T00:00:01+00:00",
                    level="INFO",
                    logger="pyswark",
                    message="second",
                ),
            ],
        )

        self.assertEqual(
            metrics.formatLogs(),
            "2026-05-18T00:00:00+00:00 :: INFO :: first\n"
            "2026-05-18T00:00:01+00:00 :: INFO :: second",
        )
        self.assertEqual( metrics.formatLogs( separator=" | " ), metrics.formatLogs().replace( "\n", " | " ))

    def test_measureExecution_reports_peak_memory( self ):
        n = 6 * 1024 * 1024

        def allocate():
            return len( bytearray( n ))

        metrics, result, error = measureExecution( allocate )

        self.assertIsNone( error )
        self.assertEqual( result, n )
        self.assertGreater( metrics.peakMemoryGiB, 0.0 )
