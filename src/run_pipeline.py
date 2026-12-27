"""Single-command production pipeline orchestrator for Zippto Night Owl."""
from __future__ import annotations

import logging
import time

from src.clean_data import build_clean_dataset
from src.experiment_and_bonus import run_experiment_and_bonus
from src.generate_report import build_pdf
from src.run_questions_and_economics import run_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger(__name__)


def run_pipeline() -> None:
    """Execute cleaning, SQL questions, unit economics, experiment/bonus models, and PDF report."""
    t0 = time.perf_counter()
    stages = [
        ("1. Clean & validate raw dataset", build_clean_dataset),
        ("2. Compute 12 SQL answers & unit economics", run_all),
        ("3. Run experiment readout & bonus models", run_experiment_and_bonus),
        ("4. Generate publication PDF report", build_pdf),
    ]
    for label, fn in stages:
        s0 = time.perf_counter()
        logger.info("Starting: %s", label)
        fn()
        logger.info("Completed %s in %.2fs", label, time.perf_counter() - s0)
    logger.info("Full pipeline completed cleanly in %.2fs", time.perf_counter() - t0)


if __name__ == "__main__":
    run_pipeline()
