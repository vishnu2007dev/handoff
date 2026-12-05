"""Allow `python -m handoff ...` (works where pip's .exe launchers are blocked)."""

import sys

from handoff.cli import main

sys.exit(main())
