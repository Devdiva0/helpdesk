"""Helpdesk RL Environment package initialization."""
import os
from pathlib import Path


def load_env(env_path: Path = None) -> None:
    """Load key=value pairs from .env into os.environ without overriding existing vars."""
    path = env_path or Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return

    try:
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=path, override=False)
        return
    except ImportError:
        pass

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key and key not in os.environ and value != "":
            os.environ[key] = value


load_env()
