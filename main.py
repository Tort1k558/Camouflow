"""Compatibility wrapper for launching the application."""

from __future__ import annotations


def main():
    from app.main import main as run_application
    run_application()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--report-version":
        # A freshly downloaded update proves that it starts. Qt is loaded because it is what usually fails.
        import json
        import PyQt6.QtQml  # noqa: F401
        from app.version import APP_VERSION
        with open(sys.argv[2], "w", encoding="utf-8") as output:
            json.dump({"version": APP_VERSION}, output)
        sys.exit(0)
    if len(sys.argv) == 4 and sys.argv[1] == "--apply-update":
        from pathlib import Path
        from app.updater import apply_update
        sys.exit(apply_update(Path(sys.argv[2]), int(sys.argv[3])))
    if len(sys.argv) == 4 and sys.argv[1] == "--check-python-runtime":
        from app.python_runtime_check import check_runtime
        sys.exit(check_runtime(sys.argv[2], sys.argv[3]))
    if len(sys.argv) == 4 and sys.argv[1] == "--check-native-runtime":
        from app.python_runtime_check import check_runtime
        sys.exit(check_runtime("native", sys.argv[3], native_store=sys.argv[2]))
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from app.cli import main as cli_main
        sys.exit(cli_main(sys.argv[2:]))
    main()
