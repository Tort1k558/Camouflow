"""What to do when a library of the program does not load."""

import sys

AGAIN = "Some files of CamouFlow are missing or damaged, maybe removed by an antivirus. Install CamouFlow again into the same folder: profiles stay"


def advice(developer: str) -> str:
    """A person with the packaged program has no pip; the command is only for those who run the source."""
    return AGAIN if getattr(sys, "frozen", False) else developer
