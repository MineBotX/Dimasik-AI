"""Train the dedicated DimaCore Code checkpoint from a code-focused corpus.

The model architecture is shared with DimaCore Transformer; this entrypoint
creates a separate code-specialized checkpoint and never overwrites the
general-purpose checkpoint.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from train_dimacore_transformer import train


def main() -> None:
    parser = argparse.ArgumentParser(description="Обучение DimaCore Code")
    parser.add_argument("--data", default="training/code_corpus.txt")
    parser.add_argument("--output", default="brain/dimacore_code.pt")
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--save-every", type=int, default=250)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--target-100k", action="store_true",
                        help="использовать компактную конфигурацию на 100 672 параметра")
    args = parser.parse_args()
    config = train(
        args.data, args.output, args.steps, args.learning_rate, args.device,
        args.resume, args.save_every, 0.05, args.seed,
        target_100k=args.target_100k, target_150k=not args.target_100k,
    )
    print("DimaCore Code config:", config.to_dict())
    print("Checkpoint:", Path(args.output).resolve())


if __name__ == "__main__":
    main()
