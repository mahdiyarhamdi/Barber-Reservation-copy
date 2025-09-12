"""
Worker runner with APScheduler for periodic dispatch and reconcile jobs.
"""
import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone, timedelta
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.settings import settings
from app.db.session import SessionLocal
from app.db.models import Booking, BookingStatus, EmailOutbox
from app.workers.dispatch import dispatch_due_emails
from app.workers.metrics import WorkerMetrics
from app.workers.health import HealthState
from app.core.notifications import enqueue_booking_reminder

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Environment variables with defaults
import os
DISPATCH_INTERVAL_SECONDS = int(os.getenv("DISPATCH_INTERVAL_SECONDS", "60"))
RECONCILE_INTERVAL_MINUTES = int(os.getenv("RECONCILE_INTERVAL_MINUTES", "5"))
RECONCILE_LOOKAHEAD_DAYS = int(os.getenv("RECONCILE_LOOKAHEAD_DAYS", "7"))
METRICS_PORT = int(os.getenv("METRICS_PORT", "9108"))
SCHEDULER_TIMEZONE = os.getenv("SCHEDULER_TIMEZONE", "UTC")
DISPATCH_ENABLED = os.getenv("DISPATCH_ENABLED", "true").lower() == "true"
RECONCILE_ENABLED = os.getenv("RECONCILE_ENABLED", "true").lower() == "true"

# Global state
scheduler: Optional[AsyncIOScheduler] = None
metrics: Optional[WorkerMetrics] = None
health: Optional[HealthState] = None
dispatch_lock = asyncio.Lock()
reconcile_lock = asyncio.Lock()


async def dispatch_job():
    """Periodic job to dispatch due emails."""
    if dispatch_lock.locked():
        logger.warning("Dispatch job is already running, skipping this iteration")
        return

    async with dispatch_lock:
        start_time = datetime.now(timezone.utc)
        job_name = "dispatch"
        
        try:
            logger.info("Starting dispatch job")
            
            db = SessionLocal()
            try:
                now_utc = datetime.now(timezone.utc)
                result = dispatch_due_emails(db, now_utc)
                
                sent = result.get("sent", 0)
                failed = result.get("failed", 0)
                
                logger.info(f"Dispatch job completed: sent={sent}, failed={failed}")
                
                # Update metrics
                if metrics:
                    metrics.update_dispatch_metrics(sent, failed, start_time)
                
                # Update health
                if health:
                    health.last_ok_dispatch_ts = start_time
                    
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Dispatch job failed: {e}", exc_info=True)
            if metrics:
                metrics.record_job_error(job_name, str(e))


async def reconcile_job():
    """Periodic job to reconcile booking reminders."""
    if reconcile_lock.locked():
        logger.warning("Reconcile job is already running, skipping this iteration")
        return

    async with reconcile_lock:
        start_time = datetime.now(timezone.utc)
        job_name = "reconcile"
        
        try:
            logger.info("Starting reconcile job")
            
            db = SessionLocal()
            try:
                # Calculate date range for reconciliation
                from_date = start_time.date()
                to_date = from_date + timedelta(days=RECONCILE_LOOKAHEAD_DAYS)
                
                # Find bookings without reminders
                bookings = db.query(Booking).filter(
                    Booking.status == BookingStatus.reserved,
                    Booking.start_at >= datetime.combine(from_date, datetime.min.time()).replace(tzinfo=timezone.utc),
                    Booking.start_at <= datetime.combine(to_date, datetime.min.time()).replace(tzinfo=timezone.utc)
                ).all()

                created_count = 0
                skipped_count = 0

                for booking in bookings:
                    # Check if reminder already exists
                    dedupe_key = f"booking:{booking.id}:booking_reminder"
                    existing = db.query(EmailOutbox).filter(
                        EmailOutbox.dedupe_key == dedupe_key
                    ).first()

                    if existing:
                        skipped_count += 1
                    else:
                        # Create new reminder
                        reminder = enqueue_booking_reminder(db, booking)
                        if reminder:
                            created_count += 1
                        else:
                            skipped_count += 1

                db.commit()
                
                logger.info(f"Reconcile job completed: created={created_count}, skipped={skipped_count}")
                
                # Update metrics
                if metrics:
                    metrics.update_reconcile_metrics(created_count, skipped_count, start_time)
                
                # Update health
                if health:
                    health.last_ok_reconcile_ts = start_time
                    
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Reconcile job failed: {e}", exc_info=True)
            if metrics:
                metrics.record_job_error(job_name, str(e))


async def liveness_writer():
    """Periodic task to write liveness file."""
    while True:
        try:
            if health:
                health.write_liveness()
            await asyncio.sleep(15)  # Write every 15 seconds
        except Exception as e:
            logger.error(f"Failed to write liveness file: {e}")
            await asyncio.sleep(15)


def signal_handler(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}, initiating graceful shutdown")
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
    sys.exit(0)


async def main():
    """Main worker runner."""
    global scheduler, metrics, health
    
    logger.info("Starting worker runner")
    
    # Initialize components
    metrics = WorkerMetrics(METRICS_PORT)
    health = HealthState()
    
    # Setup signal handlers
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    # Initialize scheduler
    scheduler = AsyncIOScheduler(timezone=SCHEDULER_TIMEZONE)
    
    # Add jobs based on configuration
    if DISPATCH_ENABLED:
        scheduler.add_job(
            dispatch_job,
            trigger=IntervalTrigger(seconds=DISPATCH_INTERVAL_SECONDS),
            id="dispatch_emails",
            name="Dispatch Due Emails",
            max_instances=1
        )
        logger.info(f"Added dispatch job with {DISPATCH_INTERVAL_SECONDS}s interval")
    
    if RECONCILE_ENABLED:
        scheduler.add_job(
            reconcile_job,
            trigger=IntervalTrigger(minutes=RECONCILE_INTERVAL_MINUTES),
            id="reconcile_reminders", 
            name="Reconcile Booking Reminders",
            max_instances=1
        )
        logger.info(f"Added reconcile job with {RECONCILE_INTERVAL_MINUTES}min interval")
    
    # Start liveness writer task
    liveness_task = asyncio.create_task(liveness_writer())
    
    try:
        # Start scheduler
        scheduler.start()
        logger.info("Scheduler started successfully")
        
        # Set ready after first successful job registration
        health.set_ready()
        
        # Keep the main thread alive
        while scheduler.running:
            await asyncio.sleep(1)
            
    except Exception as e:
        logger.error(f"Worker runner failed: {e}", exc_info=True)
        health.fail_ready()
        raise
    finally:
        # Cleanup
        liveness_task.cancel()
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=True)
        logger.info("Worker runner shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker runner interrupted by user")
    except Exception as e:
        logger.error(f"Worker runner crashed: {e}", exc_info=True)
        sys.exit(1)
