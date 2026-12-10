# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2025-2026  Philipp Emanuel Weidmann <pew@worldwidemann.com> + contributors

import atexit
import contextlib
import logging
import os
import sys
import uuid
from typing import Any

from dotenv import find_dotenv, load_dotenv
from posthog import Posthog

_client: Posthog | None = None
_initialized = False

_logger_provider: Any = None
_logger: logging.Logger | None = None
_logger_initialized = False

# Heretic has no accounts, so each process run is tagged with a random anonymous
# id. Events are personless: they group by run without creating person profiles.
_run_id = str(uuid.uuid4())


def capture_event(event: str, properties: dict[str, Any] | None = None) -> None:
    """Captures an anonymous, personless event for this run. No-op if PostHog is not configured."""

    client = get_posthog_client()
    if client is None:
        return

    with contextlib.suppress(Exception):
        client.capture(
            event,
            distinct_id=_run_id,
            properties=properties or {},
            options={"process_person_profile": False},
        )


def get_posthog_logger() -> logging.Logger | None:
    """
    Returns a dedicated logger that exports to PostHog Logs over OTLP, or None if PostHog
    (or the OpenTelemetry packages) is not available. Only records emitted through this
    logger are exported: the handler is not attached to the root or any existing logger,
    and the logger does not propagate, so console output is unchanged.

    To also export the application's existing logs, add one line:
    logging.getLogger().addHandler(get_posthog_logger().handlers[0])
    """

    global _logger_provider, _logger, _logger_initialized

    if _logger_initialized:
        return _logger

    _logger_initialized = True

    # Pick up POSTHOG_* variables from a .env file in the working directory, if present.
    load_dotenv(find_dotenv(usecwd=True))

    project_token = (os.getenv("POSTHOG_PROJECT_TOKEN") or "").strip()
    host = (os.getenv("POSTHOG_HOST") or "").strip().rstrip("/")

    # The missing-token warning is already printed by get_posthog_client().
    if not project_token or not host:
        return None

    try:
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.resources import Resource

        exporter = OTLPLogExporter(
            endpoint=f"{host}/i/v1/logs",
            headers={"Authorization": f"Bearer {project_token}"},
        )

        # Deliberately not registered globally: the logger below uses this provider directly.
        provider = LoggerProvider(resource=Resource.create({"service.name": "heretic"}))
        # Batches and exports on a background thread, so emitting never blocks the app.
        provider.add_log_record_processor(BatchLogRecordProcessor(exporter))

        logger = logging.getLogger("heretic.posthog")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(LoggingHandler(level=logging.INFO, logger_provider=provider))

        _logger_provider = provider
        _logger = logger
        atexit.register(_shutdown_logs)
    except Exception:
        _logger = None

    return _logger


def log_event(message: str, **attributes: Any) -> None:
    """Emits an INFO line to PostHog Logs. No-op if log export is not configured."""

    logger = get_posthog_logger()
    if logger is None:
        return

    with contextlib.suppress(Exception):
        logger.info(message, extra=attributes)


def _shutdown_logs() -> None:
    # Flush queued logs on exit, without ever failing or stalling the program.
    if _logger_provider is not None:
        with contextlib.suppress(Exception):
            _logger_provider.shutdown()


def get_posthog_client() -> Posthog | None:
    """
    Returns the process-wide PostHog client, creating it on first use.
    Returns None if PostHog is not configured, in which case analytics is a no-op.
    Call sites should import this function and skip capturing when it returns None.
    """

    global _client, _initialized

    if _initialized:
        return _client

    _initialized = True

    # Pick up POSTHOG_* variables from a .env file in the working directory, if present.
    load_dotenv(find_dotenv(usecwd=True))

    project_token = (os.getenv("POSTHOG_PROJECT_TOKEN") or "").strip()

    if not project_token:
        environment = os.getenv("ENV", os.getenv("PYTHON_ENV", "development")).lower()
        if environment != "production":
            print(
                "POSTHOG_PROJECT_TOKEN variable required by PostHog is missing or un-configured, "
                "this causes events to be silently missed. "
                "This error stops appearing once POSTHOG_PROJECT_TOKEN is configured",
                file=sys.stderr,
            )
        return None

    options = {}

    host = (os.getenv("POSTHOG_HOST") or "").strip()
    if host:
        options["host"] = host

    _client = Posthog(
        project_token,
        enable_exception_autocapture=True,
        **options,
    )
    atexit.register(_shutdown)

    return _client


def _shutdown() -> None:
    # Flush queued events on exit, without ever failing or stalling the program.
    if _client is not None:
        with contextlib.suppress(Exception):
            _client.shutdown()
