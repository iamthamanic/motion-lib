"""Allow `python -m motionlib …` (agent / CI entrypoint)."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
