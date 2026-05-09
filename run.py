#!/usr/bin/env python3
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import load_config
from src.pipeline.runner import PipelineRunner


def main():
    parser = argparse.ArgumentParser(description="DSS - Data Synthesis & Selection Framework")
    parser.add_argument(
        "--config", "-c", default="config.yaml",
        help="Path to config file (default: config.yaml)"
    )
    parser.add_argument(
        "--module", "-m", choices=["synthesis", "validation", "evaluation", "selection"],
        help="Run a single module"
    )
    parser.add_argument(
        "--pipeline", "-p", action="store_true",
        help="Run the full pipeline"
    )
    args = parser.parse_args()

    if not args.module and not args.pipeline:
        parser.print_help()
        sys.exit(1)

    config = load_config(args.config)
    runner = PipelineRunner(config)

    if args.pipeline:
        runner.run_full()
    elif args.module:
        runner.run_module(args.module)


if __name__ == "__main__":
    main()
