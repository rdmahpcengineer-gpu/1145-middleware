"""``python -m alchemist_middleware`` — run the HTTP edge with uvicorn."""

from __future__ import annotations

from alchemist_middleware.config import get_settings


def main() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "alchemist_middleware.app:app",
        host=settings.http_host,
        port=settings.http_port,
        log_config=None,  # we configure JSON logging ourselves (lifespan)
    )


if __name__ == "__main__":
    main()
