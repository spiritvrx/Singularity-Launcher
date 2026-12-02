from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from launcher_window import LauncherWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Singularity Launcher")
    app.setOrganizationName("Singularity")

    window = LauncherWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())