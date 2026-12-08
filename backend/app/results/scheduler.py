from __future__ import annotations

import asyncio
import logging

from app.core.database import session_as_service_role
from app.results.service import process_due_scheduled_publications

logger = logging.getLogger("campuscore.scheduler")


async def scheduled_publish_loop(poll_interval_seconds: int = 60) -> None:
    """Background loop checking APPROVED result_publications with due scheduled_publish_at."""
    while True:
        try:
            with session_as_service_role() as db:
                processed = process_due_scheduled_publications(
                    db,
                    actor_profile_id=None,
                    actor_email="system-scheduler@campuscore.edu",
                    actor_role="System Scheduler",
                )
                if processed:
                    logger.info("Scheduled publication processed %d batch(es)", len(processed))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Scheduled publish poll error: %s", exc)
        await asyncio.sleep(poll_interval_seconds)
