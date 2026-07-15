import time
from typing import Dict, List, Optional

import requests


class UploadError(Exception):
    """Transient failure -- retrying may succeed."""


class ClientRequestError(UploadError):
    """Permanent 4xx failure -- retrying will not help."""


class TeleopClient:
    """Thin HTTP client for the teleoperation dataset backend.

    Handles robot authentication (API key) and retries with exponential
    backoff, since robot control machines often sit on flaky wifi/4G links.
    """

    def __init__(self, api_url: str, robot_api_key: str, timeout: float = 30.0):
        self.api_url = api_url.rstrip("/")
        self.robot_api_key = robot_api_key
        self.timeout = timeout
        self._session = requests.Session()

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.robot_api_key}"}

    def _request_with_retry(self, method: str, url: str, max_retries: int = 5, **kwargs):
        """Retries network errors and 5xx (transient). 4xx responses are
        permanent client errors (bad auth, bad request, not found) -- retrying
        them just delays failure, so those raise immediately instead."""
        last_exc: Optional[Exception] = None
        for attempt in range(max_retries):
            try:
                resp = self._session.request(method, url, timeout=self.timeout, **kwargs)
                if 400 <= resp.status_code < 500:
                    raise ClientRequestError(f"client error {resp.status_code}: {resp.text}")
                if resp.status_code >= 500:
                    raise UploadError(f"server error {resp.status_code}: {resp.text}")
                resp.raise_for_status()
                return resp
            except ClientRequestError:
                raise
            except (requests.RequestException, UploadError) as exc:
                last_exc = exc
                if attempt < max_retries - 1:
                    time.sleep(min(2**attempt, 30))
        raise UploadError(f"request failed after {max_retries} attempts: {last_exc}")

    def create_episode(
        self,
        task_name: str,
        artifacts: List[Dict[str, str]],
        operator: Optional[str] = None,
        fps: Optional[int] = None,
        action_dim: Optional[int] = None,
        camera_names: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        started_at: Optional[str] = None,
        client_episode_id: Optional[str] = None,
    ) -> dict:
        payload = {
            "task_name": task_name,
            "operator": operator,
            "fps": fps,
            "action_dim": action_dim,
            "camera_names": camera_names,
            "tags": tags,
            "started_at": started_at,
            "artifacts": artifacts,
            "client_episode_id": client_episode_id,
        }
        resp = self._request_with_retry(
            "POST", f"{self.api_url}/episodes", headers=self._headers(), json=payload
        )
        return resp.json()

    def upload_file(self, presigned_url: str, file_path: str, content_type: str) -> None:
        with open(file_path, "rb") as f:
            data = f.read()
        self._request_with_retry(
            "PUT", presigned_url, data=data, headers={"Content-Type": content_type}
        )

    def complete_episode(
        self,
        episode_id: str,
        num_frames: Optional[int] = None,
        ended_at: Optional[str] = None,
        success: Optional[bool] = None,
        status: str = "completed",
    ) -> dict:
        payload = {
            "num_frames": num_frames,
            "ended_at": ended_at,
            "success": success,
            "status": status,
        }
        resp = self._request_with_retry(
            "POST",
            f"{self.api_url}/episodes/{episode_id}/complete",
            headers=self._headers(),
            json=payload,
        )
        return resp.json()
