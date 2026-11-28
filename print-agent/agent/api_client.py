import logging
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from agent.authentication import build_device_auth_headers
from agent.config import AgentConfig

logger = logging.getLogger("smartprint.agent.api")


class BackendApiClient:
    """Secure HTTP/HTTPS client for communicating with the FastAPI backend."""

    def __init__(self, config: AgentConfig, client: Optional[httpx.Client] = None):
        self.config = config
        self.base_url = config.resolved_backend_url()
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, connect=10.0),
            verify=config.verify_tls,
        )

    def _headers(self) -> Dict[str, str]:
        return build_device_auth_headers(self.config.device_code, self.config.device_token)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def send_heartbeat(
        self,
        *,
        selected_printer: Optional[str],
        printers: list[str],
        capabilities: Dict[str, Any],
    ) -> Dict[str, Any]:
        resp = self._client.post(
            "/agent/heartbeat",
            headers=self._headers(),
            json={
                "selected_printer": selected_printer,
                "printers": printers,
                "capabilities": capabilities,
            },
        )
        resp.raise_for_status()
        return resp.json()

    def claim_next_job(self) -> Optional[Dict[str, Any]]:
        resp = self._client.post("/agent/jobs/claim", headers=self._headers())
        if resp.status_code == 204:
            return None
        resp.raise_for_status()
        return resp.json()

    def download_item_pdf(
        self,
        *,
        job_id: str,
        item_id: str,
        download_token: str,
        destination: Path,
    ) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._client.stream(
            "GET",
            f"/agent/jobs/{job_id}/items/{item_id}/download",
            params={"download_token": download_token},
            headers=self._headers(),
        ) as resp:
            resp.raise_for_status()
            with destination.open("wb") as f:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        return destination

    def update_job_status(
        self,
        *,
        job_id: str,
        status: str,
        message: str = "",
        failure_reason: Optional[str] = None,
        retry_requested: bool = False,
    ) -> Dict[str, Any]:
        resp = self._client.post(
            f"/agent/jobs/{job_id}/status",
            headers=self._headers(),
            json={
                "status": status,
                "message": message,
                "failure_reason": failure_reason,
                "retry_requested": retry_requested,
            },
        )
        resp.raise_for_status()
        return resp.json()

    def renew_job_lock(self, *, job_id: str) -> Dict[str, Any]:
        resp = self._client.post(f"/agent/jobs/{job_id}/renew-lock", headers=self._headers())
        resp.raise_for_status()
        return resp.json()

    def complete_job(
        self,
        *,
        job_id: str,
        message: str = "Print job completed in Windows spooler.",
    ) -> Dict[str, Any]:
        resp = self._client.post(
            f"/agent/jobs/{job_id}/complete",
            headers=self._headers(),
            json={"message": message},
        )
        resp.raise_for_status()
        return resp.json()
