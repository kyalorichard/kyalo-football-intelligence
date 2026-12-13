"""Register KFI's Pesapal IPN URL once per environment.

Required environment variables:
PESAPAL_CONSUMER_KEY, PESAPAL_CONSUMER_SECRET, PESAPAL_BASE_URL, PESAPAL_IPN_URL
"""
from __future__ import annotations

import json
import os
import sys

import httpx


def main() -> int:
    base = os.getenv("PESAPAL_BASE_URL", "https://cybqa.pesapal.com/pesapalv3").rstrip("/")
    key = os.getenv("PESAPAL_CONSUMER_KEY", "").strip()
    secret = os.getenv("PESAPAL_CONSUMER_SECRET", "").strip()
    ipn_url = os.getenv("PESAPAL_IPN_URL", "").strip()
    notification_type = os.getenv("PESAPAL_IPN_NOTIFICATION_TYPE", "GET").strip().upper()

    if not all((key, secret, ipn_url)) or notification_type not in {"GET", "POST"}:
        print("Set Pesapal credentials, public IPN URL and a GET/POST notification type.", file=sys.stderr)
        return 2

    with httpx.Client(timeout=20) as client:
        auth = client.post(
            f"{base}/api/Auth/RequestToken",
            json={"consumer_key": key, "consumer_secret": secret},
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        auth.raise_for_status()
        token = auth.json().get("token")
        if not token:
            print("Pesapal did not return an access token.", file=sys.stderr)
            return 1

        response = client.post(
            f"{base}/api/URLSetup/RegisterIPN",
            json={"url": ipn_url, "ipn_notification_type": notification_type},
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                     "Content-Type": "application/json"},
        )
        response.raise_for_status()
        result = response.json()
        if str(result.get("status")) != "200" or not result.get("ipn_id"):
            print(json.dumps(result, indent=2))
            return 1

        print(json.dumps({
            "ipn_id": result["ipn_id"],
            "url": result.get("url"),
            "notification_type": result.get("ipn_notification_type_description"),
            "status": result.get("ipn_status_description"),
            "next_step": "Set PESAPAL_IPN_ID to the returned ipn_id in the backend environment.",
        }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
