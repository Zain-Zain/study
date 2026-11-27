import asyncio
import logging
import threading

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.jobs.queue import run_pending_jobs

logger = logging.getLogger(__name__)


class JobWorker:
    def __init__(
        self, session_factory: sessionmaker[Session], settings: Settings
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._stopping = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="job-worker")

    def notify(self) -> None:
        """Wake the loop; safe to call from any thread."""
        loop, wake = self._loop, self._wake
        if loop is None or wake is None:
            return
        try:
            loop.call_soon_threadsafe(wake.set)
        except RuntimeError:  # loop already closed
            pass

    async def stop(self, timeout: float = 10) -> bool:
        """Stop the loop; False if a job was still running when the timeout hit."""
        self._stopping.set()
        if self._wake is not None:
            self._wake.set()
        task, self._task = self._task, None
        if task is None:
            return True
        try:
            await asyncio.wait_for(task, timeout)
        except TimeoutError:
            logger.warning("job worker did not stop within %ss", timeout)
            return False
        return True

    async def _run(self) -> None:
        assert self._wake is not None
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                await asyncio.to_thread(
                    run_pending_jobs,
                    self._session_factory,
                    self._settings,
                    should_stop=self._stopping.is_set,
                )
            except Exception:
                logger.exception("job worker iteration failed")
            if self._stopping.is_set():
                break
            try:
                await asyncio.wait_for(
                    self._wake.wait(), self._settings.jobs_poll_interval_s
                )
            except TimeoutError:
                pass
