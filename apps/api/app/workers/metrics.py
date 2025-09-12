"""
Prometheus metrics for worker runner.
"""
import logging
import time
from datetime import datetime, timezone
from typing import Dict, Any

from prometheus_client import Counter, Histogram, Gauge, start_http_server

logger = logging.getLogger(__name__)


class WorkerMetrics:
    """Prometheus metrics collector for worker jobs."""
    
    def __init__(self, metrics_port: int):
        self.metrics_port = metrics_port
        
        # Counters
        self.emails_sent_total = Counter(
            'worker_emails_sent_total',
            'Total number of emails sent by worker'
        )
        
        self.emails_failed_total = Counter(
            'worker_emails_failed_total', 
            'Total number of emails that failed to send'
        )
        
        self.reconcile_created_total = Counter(
            'worker_reconcile_created_total',
            'Total number of reminders created by reconcile job'
        )
        
        self.reconcile_skipped_total = Counter(
            'worker_reconcile_skipped_total',
            'Total number of reminders skipped by reconcile job'
        )
        
        # Histograms
        self.job_duration_seconds = Histogram(
            'worker_job_duration_seconds',
            'Duration of worker jobs in seconds',
            ['job'],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0]
        )
        
        # Gauges
        self.last_run_timestamp_seconds = Gauge(
            'worker_last_run_timestamp_seconds',
            'Unix timestamp of last successful job run',
            ['job']
        )
        
        self.worker_up = Gauge(
            'worker_up',
            'Whether the worker is up and running'
        )
        
        # Set worker as up
        self.worker_up.set(1)
        
        # Start metrics server
        self._start_metrics_server()
    
    def _start_metrics_server(self):
        """Start Prometheus metrics HTTP server."""
        try:
            start_http_server(self.metrics_port)
            logger.info(f"Prometheus metrics server started on port {self.metrics_port}")
        except Exception as e:
            logger.error(f"Failed to start metrics server: {e}")
            raise
    
    def update_dispatch_metrics(self, sent: int, failed: int, start_time: datetime):
        """Update metrics for dispatch job."""
        # Update counters
        self.emails_sent_total.inc(sent)
        self.emails_failed_total.inc(failed)
        
        # Update duration
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        self.job_duration_seconds.labels(job='dispatch').observe(duration)
        
        # Update last run timestamp
        self.last_run_timestamp_seconds.labels(job='dispatch').set(start_time.timestamp())
        
        logger.debug(f"Updated dispatch metrics: sent={sent}, failed={failed}, duration={duration:.2f}s")
    
    def update_reconcile_metrics(self, created: int, skipped: int, start_time: datetime):
        """Update metrics for reconcile job."""
        # Update counters
        self.reconcile_created_total.inc(created)
        self.reconcile_skipped_total.inc(skipped)
        
        # Update duration
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        self.job_duration_seconds.labels(job='reconcile').observe(duration)
        
        # Update last run timestamp
        self.last_run_timestamp_seconds.labels(job='reconcile').set(start_time.timestamp())
        
        logger.debug(f"Updated reconcile metrics: created={created}, skipped={skipped}, duration={duration:.2f}s")
    
    def record_job_error(self, job_name: str, error_msg: str):
        """Record job error in metrics."""
        # For now, just log the error
        # In the future, we could add error counters by job type
        logger.error(f"Job {job_name} failed: {error_msg}")
    
    def shutdown(self):
        """Shutdown metrics collection."""
        self.worker_up.set(0)
        logger.info("Worker metrics shutdown")
