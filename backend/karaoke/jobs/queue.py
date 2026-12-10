"""Connect API dispatch and the worker through Redis Queue."""

from __future__ import annotations

from uuid import UUID

from redis import Redis
from rq import Queue
from rq.serializers import JSONSerializer

from karaoke.config import Settings, get_settings


def redis_connection(settings: Settings | None = None) -> Redis[bytes]:
    settings = settings or get_settings()
    return Redis.from_url(settings.redis_url, socket_connect_timeout=3)


def enqueue_job(job_id: UUID, dispatch_id: str) -> None:
    settings = get_settings()
    with redis_connection(settings) as connection:
        queue = Queue(settings.rq_queue_name, connection=connection, serializer=JSONSerializer)
        queue.enqueue(
            "karaoke.jobs.worker.process_job",
            str(job_id),
            dispatch_id,
            job_id=dispatch_id,
            job_timeout=settings.rq_job_timeout_seconds,
            result_ttl=settings.job_ttl_seconds,
            failure_ttl=settings.job_ttl_seconds,
        )
