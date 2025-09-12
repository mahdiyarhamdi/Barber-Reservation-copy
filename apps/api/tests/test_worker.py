"""
Tests for worker runner functionality.
"""
import asyncio
import os
import tempfile
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

import pytest
import pytest_asyncio
from prometheus_client import REGISTRY

from app.workers.metrics import WorkerMetrics
from app.workers.health import HealthState


class TestWorkerMetrics:
    """Test Prometheus metrics functionality."""

    def setup_method(self):
        """Clear Prometheus registry before each test."""
        # Clear all collectors to avoid duplicate registration
        for collector in list(REGISTRY._collector_to_names.keys()):
            try:
                REGISTRY.unregister(collector)
            except KeyError:
                pass

    @patch('app.workers.metrics.start_http_server')
    def test_metrics_bootstrap(self, mock_start_server):
        """Test that metrics can be initialized without errors."""
        # Mock the HTTP server start to avoid actually binding to a port
        mock_start_server.return_value = None
        
        metrics = WorkerMetrics(metrics_port=9999)
        
        # Verify server was started
        mock_start_server.assert_called_once_with(9999)
        
        # Verify worker_up is set to 1
        assert metrics.worker_up._value.get() == 1

    @patch('app.workers.metrics.start_http_server')
    def test_dispatch_metrics_update(self, mock_start_server):
        """Test that dispatch job metrics are updated correctly."""
        mock_start_server.return_value = None
        
        metrics = WorkerMetrics(metrics_port=9999)
        start_time = datetime.now(timezone.utc)
        
        # Update dispatch metrics
        metrics.update_dispatch_metrics(sent=2, failed=1, start_time=start_time)
        
        # Check counters were incremented
        assert metrics.emails_sent_total._value.get() == 2
        assert metrics.emails_failed_total._value.get() == 1
        
        # Check last run timestamp was set
        dispatch_gauge = metrics.last_run_timestamp_seconds.labels(job='dispatch')
        assert dispatch_gauge._value.get() == start_time.timestamp()

    @patch('app.workers.metrics.start_http_server')
    def test_reconcile_metrics_update(self, mock_start_server):
        """Test that reconcile job metrics are updated correctly."""
        mock_start_server.return_value = None
        
        metrics = WorkerMetrics(metrics_port=9999)
        start_time = datetime.now(timezone.utc)
        
        # Update reconcile metrics
        metrics.update_reconcile_metrics(created=3, skipped=5, start_time=start_time)
        
        # Check counters were incremented
        assert metrics.reconcile_created_total._value.get() == 3
        assert metrics.reconcile_skipped_total._value.get() == 5
        
        # Check last run timestamp was set
        reconcile_gauge = metrics.last_run_timestamp_seconds.labels(job='reconcile')
        assert reconcile_gauge._value.get() == start_time.timestamp()

    @patch('app.workers.metrics.start_http_server')
    def test_metrics_shutdown(self, mock_start_server):
        """Test metrics shutdown sets worker_up to 0."""
        mock_start_server.return_value = None
        
        metrics = WorkerMetrics(metrics_port=9999)
        assert metrics.worker_up._value.get() == 1
        
        metrics.shutdown()
        assert metrics.worker_up._value.get() == 0


class TestHealthState:
    """Test health state functionality."""

    def test_liveness_file_written(self):
        """Test that liveness file is created and contains timestamp."""
        with tempfile.TemporaryDirectory() as temp_dir:
            health = HealthState()
            health.liveness_file = os.path.join(temp_dir, "worker.live")
            
            health.write_liveness()
            
            # Check file exists and contains content
            assert os.path.exists(health.liveness_file)
            with open(health.liveness_file, 'r') as f:
                content = f.read()
                assert len(content) > 0
                # Should contain ISO timestamp
                assert "T" in content and ":" in content

    def test_readiness_file_operations(self):
        """Test readiness file set/fail operations."""
        with tempfile.TemporaryDirectory() as temp_dir:
            health = HealthState()
            health.readiness_file = os.path.join(temp_dir, "worker.ready")
            
            # Initially not ready
            assert not os.path.exists(health.readiness_file)
            
            # Set ready
            health.set_ready()
            assert os.path.exists(health.readiness_file)
            
            # Check file content
            with open(health.readiness_file, 'r') as f:
                content = f.read()
                assert "ready" in content
            
            # Fail ready
            health.fail_ready()
            assert not os.path.exists(health.readiness_file)

    def test_health_check_logic(self):
        """Test health check based on last successful runs."""
        health = HealthState()
        
        # Initially healthy (no runs yet)
        assert health.is_healthy()
        
        # Set recent successful runs
        now = datetime.now(timezone.utc)
        health.last_ok_dispatch_ts = now
        health.last_ok_reconcile_ts = now
        
        assert health.is_healthy()


class TestWorkerJobs:
    """Test worker job functions."""

    @pytest.mark.asyncio
    @patch('app.workers.runner.dispatch_due_emails')
    @patch('app.workers.runner.SessionLocal')
    async def test_dispatch_job_execution(self, mock_session_local, mock_dispatch):
        """Test dispatch job execution and metrics update."""
        from app.workers.runner import dispatch_job
        from app.workers import runner
        
        # Mock database session
        mock_db = MagicMock()
        mock_session_local.return_value = mock_db
        
        # Mock dispatch function
        mock_dispatch.return_value = {"sent": 2, "failed": 1}
        
        # Mock metrics
        mock_metrics = MagicMock()
        runner.metrics = mock_metrics
        
        # Mock health
        mock_health = MagicMock()
        runner.health = mock_health
        
        # Execute job
        await dispatch_job()
        
        # Verify dispatch was called
        mock_dispatch.assert_called_once()
        
        # Verify metrics were updated
        mock_metrics.update_dispatch_metrics.assert_called_once()
        
        # Verify health was updated
        assert mock_health.last_ok_dispatch_ts is not None
        
        # Verify database session was closed
        mock_db.close.assert_called_once()

    @pytest.mark.asyncio
    @patch('app.workers.runner.enqueue_booking_reminder')
    @patch('app.workers.runner.SessionLocal')
    async def test_reconcile_job_execution(self, mock_session_local, mock_enqueue):
        """Test reconcile job execution and metrics update."""
        from app.workers.runner import reconcile_job
        from app.workers import runner
        
        # Mock database session and query
        mock_db = MagicMock()
        mock_session_local.return_value = mock_db
        
        # Mock booking query - return empty list for simplicity
        mock_db.query.return_value.filter.return_value.all.return_value = []
        
        # Mock metrics
        mock_metrics = MagicMock()
        runner.metrics = mock_metrics
        
        # Mock health
        mock_health = MagicMock()
        runner.health = mock_health
        
        # Execute job
        await reconcile_job()
        
        # Verify metrics were updated
        mock_metrics.update_reconcile_metrics.assert_called_once()
        
        # Verify health was updated
        assert mock_health.last_ok_reconcile_ts is not None
        
        # Verify database session was closed
        mock_db.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_job_locks_prevent_overlap(self):
        """Test that job locks prevent overlapping executions."""
        from app.workers.runner import dispatch_lock, dispatch_job
        
        # Acquire lock manually
        await dispatch_lock.acquire()
        
        try:
            # Try to run job - should skip due to lock
            with patch('app.workers.runner.logger') as mock_logger:
                await dispatch_job()
                
                # Should log warning about skipping
                mock_logger.warning.assert_called_with(
                    "Dispatch job is already running, skipping this iteration"
                )
        finally:
            dispatch_lock.release()


class TestWorkerIntegration:
    """Integration tests for worker components."""

    def setup_method(self):
        """Clear Prometheus registry before each test."""
        # Clear all collectors to avoid duplicate registration
        for collector in list(REGISTRY._collector_to_names.keys()):
            try:
                REGISTRY.unregister(collector)
            except KeyError:
                pass

    @patch('app.workers.metrics.start_http_server')
    def test_worker_initialization(self, mock_start_server):
        """Test that worker components can be initialized together."""
        mock_start_server.return_value = None
        
        # Initialize components like in main()
        metrics = WorkerMetrics(9999)
        health = HealthState()
        
        # Should not raise exceptions
        assert metrics is not None
        assert health is not None
        
        # Health should be able to interact with files
        with tempfile.TemporaryDirectory() as temp_dir:
            health.liveness_file = os.path.join(temp_dir, "worker.live")
            health.readiness_file = os.path.join(temp_dir, "worker.ready")
            
            health.write_liveness()
            health.set_ready()
            
            assert os.path.exists(health.liveness_file)
            assert os.path.exists(health.readiness_file)
