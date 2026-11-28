import argparse
from pathlib import Path
import time
from typing import Optional

import httpx

from agent.api_client import BackendApiClient
from agent.config import AgentConfig, configure_agent_logging, load_config
from agent.job_receiver import process_claimed_job
from agent.printer_manager import BasePrinterBackend, build_printer_backend
from agent.status_reporter import StatusReporter


def run_single_cycle(
    *,
    config: AgentConfig,
    api: BackendApiClient,
    printer: BasePrinterBackend,
    reporter: StatusReporter,
    send_heartbeat: bool = True,
) -> bool:
    """Run one poll cycle: optional heartbeat + claim & process 1 job if available."""
    if send_heartbeat:
        printers = printer.list_printers()
        caps = printer.get_capabilities(config.default_printer)
        api.send_heartbeat(
            selected_printer=config.default_printer or (printers[0] if printers else None),
            printers=printers,
            capabilities=caps,
        )

    job = api.claim_next_job()
    if not job:
        return False

    return process_claimed_job(
        api=api,
        printer=printer,
        reporter=reporter,
        job=job,
        download_dir=config.download_dir,
        preferred_printer=config.default_printer,
        render_dpi=config.render_dpi,
        spooler_completion_timeout_seconds=config.spooler_completion_timeout_seconds,
        spooler_poll_interval_seconds=config.spooler_poll_interval_seconds,
    )


def run_agent_loop(config: AgentConfig, once: bool = False) -> None:
    logger = configure_agent_logging(config.log_dir)
    api = BackendApiClient(config)
    printer = build_printer_backend(config.test_mode, config.simulated_output_dir)
    reporter = StatusReporter(api)

    logger.info(
        "Starting SmartPrint Agent (device=%s, test_mode=%s, backend=%s)",
        config.device_code,
        config.test_mode,
        config.resolved_backend_url(),
    )

    last_heartbeat = 0.0
    backoff = config.poll_interval_seconds

    try:
        while True:
            now = time.monotonic()
            should_hb = (now - last_heartbeat) >= config.heartbeat_interval_seconds
            try:
                processed = run_single_cycle(
                    config=config,
                    api=api,
                    printer=printer,
                    reporter=reporter,
                    send_heartbeat=should_hb,
                )
                if should_hb:
                    last_heartbeat = now
                backoff = config.poll_interval_seconds
                if once:
                    break
                if not processed:
                    time.sleep(config.poll_interval_seconds)
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code in (401, 403):
                    logger.error(
                        "Device authentication failed (HTTP %s). Verify device_code and device_token in config.yaml (register a device in Owner Dashboard -> Printers & Agents).",
                        status_code,
                    )
                else:
                    logger.warning("Backend HTTP error (%s): %s. Retrying in %ss.", status_code, exc, backoff)
                if once:
                    raise
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
            except httpx.RequestError as exc:
                msg = str(exc)
                if "WRONG_VERSION_NUMBER" in msg or "SSL" in msg.upper():
                    logger.error(
                        "TLS/SSL connection failed (%s). If your local backend runs without HTTPS, set backend_url to http://127.0.0.1:8000/api/v1 in config.yaml.",
                        msg,
                    )
                else:
                    logger.warning("Transient backend communication error: %s. Retrying in %ss.", msg, backoff)
                if once:
                    raise
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
            except KeyboardInterrupt:
                logger.info("Print Agent shutting down gracefully.")
                break
    finally:
        api.close()


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SmartPrint Local Windows Print Agent")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"), help="Path to YAML config")
    parser.add_argument("--test-mode", action="store_true", help="Simulate printing without physical printer")
    parser.add_argument("--once", action="store_true", help="Run a single poll cycle and exit")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> None:
    args = parse_args(argv)
    test_override = True if args.test_mode else None
    cfg = load_config(args.config, test_mode_override=test_override)
    run_agent_loop(cfg, once=args.once)


if __name__ == "__main__":
    main()
