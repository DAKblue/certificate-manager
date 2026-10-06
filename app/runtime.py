"""Runtime paths for data stored beside the running application executable."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    database: Path
    attachments: Path
    backups: Path
    exports: Path
    logs: Path

    @classmethod
    def under(cls, root: Path) -> "RuntimePaths":
        root = Path(root).expanduser().resolve()
        return cls(
            root=root,
            database=root / "app.db",
            attachments=root / "attachments",
            backups=root / "backups",
            exports=root / "exports",
            logs=root / "logs",
        )


_configured_paths: RuntimePaths | None = None


def application_directory() -> Path:
    """Return the original onefile EXE directory, or project root in source mode."""
    # Nuitka onefile keeps the original EXE path in argv[0]; __file__ and
    # sys.executable may refer to the extracted runtime directory.
    argv0 = Path(sys.argv[0]).expanduser() if sys.argv else Path()
    if argv0.suffix.casefold() == ".exe":
        return argv0.resolve().parent

    compiled = globals().get("__compiled__")
    containing_dir = getattr(compiled, "containing_dir", None)
    if containing_dir:
        return Path(containing_dir).expanduser().resolve()

    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        if executable.suffix.casefold() == ".exe":
            return executable.expanduser().resolve().parent

    return Path(__file__).resolve().parents[1]


def configure_runtime(root: Path | None = None, *, create: bool = True) -> RuntimePaths:
    """Configure data paths; never fall back to AppData, cwd, or another folder."""
    global _configured_paths
    paths = RuntimePaths.under(root or application_directory())
    if create:
        for directory in (paths.root, paths.attachments, paths.backups, paths.exports, paths.logs):
            directory.mkdir(parents=True, exist_ok=True)
    _configured_paths = paths
    return paths


def get_runtime_paths() -> RuntimePaths:
    """Use configured paths or the directory containing the original EXE."""
    if _configured_paths is not None:
        return _configured_paths
    return RuntimePaths.under(application_directory())
