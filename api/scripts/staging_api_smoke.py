"""Read-only HTTP smoke checks for a dedicated KFI staging API deployment.

This script never creates users, payments, predictions or database records.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlparse

import requests


PUBLIC_CHECKS = (
    ("/health", lambda body: body.get("status") == "ok"),
    ("/ready", lambda body: body.get("status") == "ready"),
    ("/v1/fixtures?days=30&limit=1", lambda body: isinstance(body.get("items"), list)),
    ("/v1/competitions", lambda body: isinstance(body.get("items"), list)),
    ("/v1/coverage", lambda body: isinstance(body.get("summary"), dict)),
    ("/v1/predictions?limit=1", lambda body: isinstance(body.get("items"), list)),
    ("/v1/performance", lambda body: isinstance(body, dict)),
)


def validate_staging_target(environment: str, base_url: str) -> str:
    if environment.strip().lower() != "staging":
        raise ValueError("KFI_ENVIRONMENT must be exactly 'staging'.")
    parsed = urlparse(base_url.strip())
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("KFI_STAGING_API_URL must be an HTTPS origin without embedded credentials.")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("KFI_STAGING_API_URL must be an origin only, without a path, query or fragment.")
    if parsed.hostname and parsed.hostname.lower() in {
        "kyalo-football-intelligence-1.onrender.com",
        "football.richardkyalo.com",
    }:
        raise ValueError("The production KFI host is not an allowed staging smoke-test target.")
    return f"{parsed.scheme}://{parsed.netloc}"


def run_smoke_checks(base_url: str, *, get=requests.get, timeout: float = 15.0) -> dict:
    checks = []
    for path, validator in PUBLIC_CHECKS:
        url = f"{base_url}{path}"
        try:
            response = get(url, timeout=timeout, headers={"Accept": "application/json"})
            status_ok = 200 <= response.status_code < 300
            try:
                body = response.json()
            except (ValueError, AttributeError):
                body = {}
            contract_ok = bool(validator(body)) if isinstance(body, dict) else False
            checks.append({
                "path": path,
                "http_status": int(response.status_code),
                "passed": status_ok and contract_ok,
                "contract_valid": contract_ok,
            })
        except requests.RequestException as exc:
            checks.append({
                "path": path,
                "http_status": None,
                "passed": False,
                "error": type(exc).__name__,
            })
    passed = sum(1 for item in checks if item["passed"])
    return {
        "status": "passed" if passed == len(checks) else "failed",
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
        "scope": "read_only_public_http_smoke_checks",
        "limitations": [
            "Does not test authenticated customer or administrator journeys.",
            "Does not test provider refresh, worker delivery, payments or database writes.",
            "Does not prove frontend deployment or browser compatibility.",
        ],
    }


def main() -> int:
    try:
        base_url = validate_staging_target(
            os.getenv("KFI_ENVIRONMENT", ""),
            os.getenv("KFI_STAGING_API_URL", ""),
        )
    except ValueError as exc:
        print(json.dumps({"status": "configuration_error", "message": str(exc)}))
        return 2

    report = run_smoke_checks(base_url)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
