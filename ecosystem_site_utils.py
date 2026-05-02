from __future__ import annotations


def normalize_webhook_url(value: str | None) -> str:
    return (value or "").strip()


def is_placeholder_webhook_url(value: str | None) -> bool:
    normalized = normalize_webhook_url(value).lower()
    if not normalized:
        return False
    return any(
        token in normalized
        for token in [
            "example.com",
            "discord_webhook_url",
            "your_webhook",
            "xxxxx",
            "dummy",
            "placeholder",
        ]
    )
