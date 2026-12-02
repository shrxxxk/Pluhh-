import hmac
import os

from fastapi import Header, HTTPException


def verify_api_key(x_api_key: str = Header(...)):
    """Validate the notebook SDK API key via constant-time comparison."""
    expected = os.getenv("MONITOR_API_KEY", "")

    if not expected or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


def verify_dashboard_token(authorization: str = Header(...)):
    """Validate the dashboard Bearer token via constant-time comparison."""
    expected = os.getenv("DASHBOARD_TOKEN", "")
    supplied = authorization.removeprefix("Bearer ").strip()

    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized dashboard access",
        )
