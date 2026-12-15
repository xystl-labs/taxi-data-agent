"""Small CLI; modules remain independently testable."""

import argparse
import json

from dotenv import load_dotenv

from .config import load_config
from .io import inspect_inputs, json_default


def main():
    parser = argparse.ArgumentParser(description="Taxi Data Agent")
    parser.add_argument("--config", default="configs/local.toml")
    parser.add_argument("--agent-mode", choices=["rules", "llm"], default="rules")
    parser.add_argument("--suite", choices=["questions", "additional", "demo"], default="questions")
    parser.add_argument("command", choices=["inspect", "etl", "train", "warehouse", "evaluate"])
    args = parser.parse_args()
    cfg = load_config(args.config)
    load_dotenv(cfg.root / ".env", override=False)
    if args.command == "inspect":
        result = inspect_inputs(cfg.raw_dir)
    elif args.command == "etl":
        from .etl import run_etl

        result = run_etl(cfg)
    elif args.command == "train":
        from .modeling import run_training

        result = run_training(cfg)
    elif args.command == "warehouse":
        from .warehouse import build_warehouse

        result = build_warehouse(cfg)
    else:
        from .evaluation import evaluate_agent

        result = evaluate_agent(cfg, mode=args.agent_mode, suite=args.suite)
    print(json.dumps(result, default=json_default, ensure_ascii=False, indent=2))
    if args.command == "evaluate" and result["passed"] != result["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
