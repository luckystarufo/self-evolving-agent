#!/usr/bin/env python3
"""Entry point for the self-evolving agent. IMMUTABLE — do not modify."""

from __future__ import annotations

import logging
import sys

from config.settings import get_settings
from core.evolution import run_evolution_loop


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )


def main() -> None:
    setup_logging()
    logger = logging.getLogger("main")

    logger.info("╔══════════════════════════════════════╗")
    logger.info("║   Self-Evolving Agent v0.1.0         ║")
    logger.info("╚══════════════════════════════════════╝")

    settings = get_settings()
    logger.info("Project root: %s", settings.project_root)
    logger.info("Model: %s", settings.model_name)

    run_evolution_loop(settings)


if __name__ == "__main__":
    main()
