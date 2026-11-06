"""Reset the database and seed data to the start state of a demo beat.

Usage: python -m scripts.demo_reset --beat N   (run from server/)
"""
import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--beat", type=int, required=True, choices=range(1, 11))
    args = parser.parse_args()
    raise SystemExit(f"demo_reset for beat {args.beat}: not implemented yet (workstream A, day 3)")


if __name__ == "__main__":
    main()
