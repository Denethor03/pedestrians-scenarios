"""Kept for backwards compatibility.

This used to be a diverging copy of ``scenarios/cli.py`` (e.g. without
``--yes``). The CLI that is actually registered in ``pedestrians_scenarios.cli``
is ``scenarios/cli.py``; import everything from there so there is one source of truth.
"""
from .cli import *  # noqa: F401,F403
from .cli import (  # noqa: F401
    add_common_subcommand_args,
    add_scenarios_cli_args,
    register_scenarios_command,
    scenarios_generate_command,
)
