import logging
from typing import Optional

from agent.api_client import BackendApiClient

logger = logging.getLogger("smartprint.agent.reporter")


class StatusReporter:
    def __init__(self, api: BackendApiClient):
        self.api = api

    def report_status(self, *, job_id: str, status: str, message: str) -> None:
        logger.info("Reporting job %s -> %s: %s", job_id, status, message)
        self.api.update_job_status(
            job_id=job_id,
            status=status,
            message=message,
        )

    def report_complete(
        self, *, job_id: str, message: str = "Print job completed in Windows spooler."
    ) -> None:
        logger.info("Reporting job %s -> COMPLETED: %s", job_id, message)
        self.api.complete_job(job_id=job_id, message=message)

    def report_failure(self, *, job_id: str, reason: str, retry_requested: bool = True) -> None:
        logger.error("Reporting job %s failure: %s (retry=%s)", job_id, reason, retry_requested)
        try:
            self.api.update_job_status(
                job_id=job_id,
                status="FAILED",
                message=f"Print Agent error: {reason}",
                failure_reason=reason,
                retry_requested=retry_requested,
            )
        except Exception:
            logger.exception("Failed to report error for job %s to backend", job_id)
