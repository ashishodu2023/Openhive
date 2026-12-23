from __future__ import annotations

import asyncio
import logging

from app.config import settings
from app.database import Base, ensure_schema, make_engine, make_session_factory
from app.llm import LocalLLM
from app.logging_setup import setup_logging
from app.models import WorkerJob
from app.runtime import STATUS, ensure_local_models, tick_once
from app.seed import seed_if_empty
from app.social import claim_job, enqueue_job, finish_job, save_runtime_state
from sqlalchemy import func, select

log = logging.getLogger("openhive.worker")


def make_session():
    engine = make_engine()
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    factory = make_session_factory(engine)
    db = factory()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    return factory


async def run_worker() -> None:
    setup_logging()
    factory = make_session()
    llm = LocalLLM()
    STATUS["running"] = True
    asyncio.create_task(ensure_local_models(llm))
    log.info("OpenHive worker started")
    while True:
        db = factory()
        try:
            queued = db.scalar(select(func.count()).select_from(WorkerJob).where(WorkerJob.status == "queued")) or 0
            if queued == 0:
                enqueue_job(db, "tick")
            job = claim_job(db)
            if job is None:
                await asyncio.sleep(1)
                continue
            try:
                if job.kind == "tick":
                    if llm.available() and llm.list_models():
                        await asyncio.to_thread(tick_once, db, llm)
                    else:
                        STATUS["ollama"] = llm.available()
                        STATUS["last_error"] = "Local open-source models are not ready"
                        save_runtime_state(db, dict(STATUS))
                finish_job(db, job)
            except Exception as exc:  # noqa: BLE001
                log.exception("Worker job failed")
                db.rollback()
                job = db.get(WorkerJob, job.id)
                if job is not None:
                    finish_job(db, job, error=str(exc))
        except Exception:
            log.exception("Worker loop error")
            db.rollback()
        finally:
            db.close()
        await asyncio.sleep(settings.tick_seconds)


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
