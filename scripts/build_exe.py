"""Build standalone executables with PyInstaller (run: make build).

Produces dist/print-label-gui and dist/print-label (+ .exe on Windows).
PyInstaller cannot cross-compile: each OS builds its own binaries (see release.yml).
"""

import PyInstaller.__main__

COMMON = [
    "--onefile",
    "--noconfirm",
    "--clean",
    "--collect-data", "tsc_label",  # static/index.html
    "--copy-metadata", "tsc-label",  # version for --version
    "--specpath", "build",
]

for name, entry in (("print-label-gui", "gui_entry.py"), ("print-label", "cli_entry.py")):
    PyInstaller.__main__.run([*COMMON, "--name", name, f"packaging/{entry}"])
