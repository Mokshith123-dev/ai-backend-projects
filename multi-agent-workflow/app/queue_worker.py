"""In-memory job queue with a worker and retries.

Production swap (documented in README): replace this with Celery + Redis —
the job payload (a workflow id) and the retry policy stay the same.
"""
import queue
import threading
from collections.abc import Callable


class JobQueue:
    def __init__(self, handler: Callable[[str], None], max_retries: int = 3):
        self.handler = handler
        self.max_retries = max_retries
        self._queue: queue.Queue = queue.Queue()
        self.attempts: dict[str, int] = {}
        self.dead_letter: list[dict] = []   # jobs that exhausted retries
        self.processed: list[str] = []

    def enqueue(self, workflow_id: str) -> None:
        self.attempts[workflow_id] = 0
        self._queue.put(workflow_id)

    def qsize(self) -> int:
        return self._queue.qsize()

    def process_next(self) -> bool:
        """Process one job, retrying transient failures. Returns False if empty."""
        try:
            workflow_id = self._queue.get_nowait()
        except queue.Empty:
            return False
        while True:
            self.attempts[workflow_id] += 1
            try:
                self.handler(workflow_id)
                self.processed.append(workflow_id)
                return True
            except Exception as exc:  # retry until max_retries, then dead-letter
                if self.attempts[workflow_id] >= self.max_retries:
                    self.dead_letter.append({"workflow_id": workflow_id,
                                             "attempts": self.attempts[workflow_id],
                                             "error": str(exc)})
                    return True
        # unreachable

    def process_all(self) -> int:
        count = 0
        while self.process_next():
            count += 1
        return count

    def start_background_worker(self) -> threading.Thread:
        """Optional: drain the queue on a daemon thread (async mode)."""
        def _run():
            while True:
                workflow_id = self._queue.get()
                self._queue.put(workflow_id)  # hand back to process_next logic
                self.process_next()
        thread = threading.Thread(target=_run, daemon=True, name="workflow-worker")
        thread.start()
        return thread
