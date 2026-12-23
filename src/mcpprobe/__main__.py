"""Allow ``python -m mcpprobe ...`` as an alias for the ``mcpprobe`` CLI."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
