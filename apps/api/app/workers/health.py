"""
Health check utilities for worker runner.
"""
import logging
import os
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


class HealthState:
    """Health state management for worker."""
    
    def __init__(self):
        self.last_ok_dispatch_ts: Optional[datetime] = None
        self.last_ok_reconcile_ts: Optional[datetime] = None
        self.liveness_file = "/tmp/worker.live"
        self.readiness_file = "/tmp/worker.ready"
        
        # Ensure tmp directory exists
        os.makedirs("/tmp", exist_ok=True)
        
        # Initialize as not ready
        self._remove_file(self.readiness_file)
    
    def write_liveness(self):
        """Write liveness file to indicate worker is alive."""
        try:
            with open(self.liveness_file, 'w') as f:
                f.write(f"{datetime.now(timezone.utc).isoformat()}\n")
            logger.debug("Updated liveness file")
        except Exception as e:
            logger.error(f"Failed to write liveness file: {e}")
    
    def set_ready(self):
        """Mark worker as ready."""
        try:
            with open(self.readiness_file, 'w') as f:
                f.write(f"ready\n{datetime.now(timezone.utc).isoformat()}\n")
            logger.info("Worker marked as ready")
        except Exception as e:
            logger.error(f"Failed to write readiness file: {e}")
    
    def fail_ready(self):
        """Mark worker as not ready."""
        self._remove_file(self.readiness_file)
        logger.warning("Worker marked as not ready")
    
    def _remove_file(self, file_path: str):
        """Safely remove a file."""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            logger.error(f"Failed to remove file {file_path}: {e}")
    
    def is_healthy(self) -> bool:
        """Check if worker is healthy based on last successful runs."""
        now = datetime.now(timezone.utc)
        
        # Consider unhealthy if no successful runs in the last 10 minutes
        threshold_minutes = 10
        
        if self.last_ok_dispatch_ts:
            dispatch_age = (now - self.last_ok_dispatch_ts).total_seconds() / 60
            if dispatch_age > threshold_minutes:
                return False
        
        if self.last_ok_reconcile_ts:
            reconcile_age = (now - self.last_ok_reconcile_ts).total_seconds() / 60
            if reconcile_age > threshold_minutes:
                return False
        
        return True
