"""Build and launch the C++ flood simulator using the local CMake toolchain."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def find_executable(build_dir: Path) -> Path | None:
    names = ("flood_simulator.exe", "flood_simulator")
    candidates = [build_dir / name for name in names]
    candidates.extend(build_dir / config / name for config in ("Release", "Debug") for name in names)
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--build-dir", default=str(ROOT / "build"))
    options, simulator_arguments = parser.parse_known_args()

    build_dir = Path(options.build_dir).expanduser().resolve()
    executable = find_executable(build_dir)

    if not options.skip_build:
        cmake = shutil.which("cmake")
        if cmake is None:
            print("Error: CMake is required. Install CMake 3.20 or newer.", file=sys.stderr)
            return 2
        commands = [
            [cmake, "-S", str(ROOT), "-B", str(build_dir), "-DBUILD_TESTING=ON"],
            [cmake, "--build", str(build_dir), "--config", "Release", "--parallel"],
        ]
        for command in commands:
            completed = subprocess.run(command, cwd=ROOT, check=False)
            if completed.returncode != 0:
                return completed.returncode
        executable = find_executable(build_dir)

    if executable is None:
        print("Error: flood_simulator was not found. Build the project or omit --skip-build.", file=sys.stderr)
        return 2

    completed = subprocess.run([str(executable), *simulator_arguments], cwd=ROOT, check=False)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
