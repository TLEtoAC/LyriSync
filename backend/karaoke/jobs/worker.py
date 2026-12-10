"""
karaoke/jobs/worker.py
----------------------
RQ worker entrypoint.

Stub — Phase 8 implementation.

SPRING ANALOGY: This is the equivalent of a Spring @Async executor
backed by a persistent external queue (Redis), not an in-process thread pool.
Concurrency is fixed at 1 per GPU so two jobs never fight over VRAM.

TODO(Phase 8): implement worker entrypoint.
"""
