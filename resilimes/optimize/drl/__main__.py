"""Train a few updates and print the losses. No secrets, no full-fab run."""

from __future__ import annotations

import argparse

from resilimes.optimize.drl.train import train_numpy


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-train the numpy dispatch policy")
    parser.add_argument("--updates", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--steps", type=int, default=16)
    args = parser.parse_args()
    result = train_numpy(updates=args.updates, seed=args.seed, rollout_steps=args.steps)
    print(f"updates={result['updates']} finite={result['finite']} losses={result['losses']}")


if __name__ == "__main__":
    main()
