"""Safe JSON read/write with atomic replacement, backups, validation, and recovery."""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

Validator = Callable[[Any], bool]


class JsonManager:
    """Handles atomic JSON persistence and recovery from corrupted files."""

    @staticmethod
    def write_atomic(path: Path, data: Any, backup: bool = False, indent: int = 2) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if backup and path.exists() and path.stat().st_size > 0:
            bak_path = path.with_suffix(path.suffix + ".bak")
            try:
                shutil.copy2(path, bak_path)
            except OSError as exc:
                logger.warning("Failed to create backup for %s: %s", path, exc)

        # Use a sibling temp file with standard open() so it inherits folder ACLs on Windows
        tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=indent, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    @staticmethod
    def read_safe(
        path: Path,
        default: Any = None,
        validator: Validator | None = None,
    ) -> tuple[Any, bool]:
        """Read and validate JSON, recovering from .bak if corrupted.

        Returns (data, recovered_flag).
        """
        path = Path(path)
        bak_path = path.with_suffix(path.suffix + ".bak")

        if not path.exists():
            if bak_path.exists():
                loaded = JsonManager._try_load(bak_path, validator)
                if loaded is not None:
                    logger.warning("Restored missing %s from backup", path)
                    JsonManager.write_atomic(path, loaded, backup=False)
                    return loaded, True
            return default, False

        loaded = JsonManager._try_load(path, validator)
        if loaded is not None:
            return loaded, False

        # Primary file is corrupt — preserve a copy for inspection, then try backup
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        corrupt_path = path.with_name(f"{path.stem}.corrupt.{stamp}{path.suffix}")
        try:
            shutil.copy2(path, corrupt_path)
            logger.error("Corrupted JSON preserved at %s", corrupt_path)
        except OSError as exc:
            logger.warning("Could not preserve corrupted file %s: %s", path, exc)

        if bak_path.exists():
            bak_loaded = JsonManager._try_load(bak_path, validator)
            if bak_loaded is not None:
                logger.warning("Recovered %s from backup", path)
                JsonManager.write_atomic(path, bak_loaded, backup=False)
                return bak_loaded, True

        return default, True

    @staticmethod
    def _try_load(path: Path, validator: Validator | None) -> Any | None:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError, ValueError):
            return None
        if validator is not None:
            try:
                if not validator(data):
                    return None
            except Exception:
                return None
        return data
