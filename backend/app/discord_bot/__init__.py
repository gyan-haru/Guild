"""Discord adapter for Guild OS.

The bot package intentionally keeps domain logic out of Discord handlers.
Handlers call the FastAPI REST API through `api_client.py`.
"""
