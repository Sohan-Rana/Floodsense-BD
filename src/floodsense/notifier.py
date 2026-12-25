"""Optional Telegram alert delivery for high-risk flood forecasts."""

from __future__ import annotations

import os

import requests


def send_telegram_alert(
    message: str,
    bot_token: str | None = None,
    chat_id: str | None = None,
    timeout: float = 10.0,
) -> bool:
    """Send a Telegram message when bot token and chat ID are configured.

    Returns True if delivered, False if skipped (missing credentials).
    """
    token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
    target = chat_id or os.getenv("TELEGRAM_CHAT_ID")
    if not token or not target:
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    resp = requests.post(
        url,
        json={"chat_id": target, "text": message},
        timeout=timeout,
    )
    resp.raise_for_status()
    return True
