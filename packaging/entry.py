"""PyInstaller entry point (plain .py so --console is honoured)."""

from vnipaste.app import main

if __name__ == "__main__":
    raise SystemExit(main())
