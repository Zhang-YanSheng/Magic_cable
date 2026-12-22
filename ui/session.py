"""Saving and loading the state of the UI (session.json)."""

import json
import os


def load_session(path):
    """Return the saved session as a dictionary, or an empty one if there is no file.

    Raises ValueError if the file is not valid JSON.
    """
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as file:
        session = json.load(file)
    if not isinstance(session, dict):
        raise ValueError("the session file does not contain a JSON object")
    return session


def save_session(path, session):
    """Write the session to path.

    The file is written under a temporary name first and then renamed, so a
    crash during saving never leaves a half-written session.json.
    """
    temporary_path = path.with_name(path.name + ".tmp")
    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(session, file, indent=2)
    os.replace(temporary_path, path)
