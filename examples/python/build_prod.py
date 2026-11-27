"""Build a production-only zipapp using the standard library.

Only the dst_demo package is copied. tests/, this builder, and README.md are
absent from the resulting archive. Ordinary Python call overhead still exists.
"""

import argparse
from pathlib import Path
import shutil
import tempfile
import zipapp


def build(output: Path) -> None:
    package = Path(__file__).resolve().parent / "dst_demo"
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary)
        shutil.copytree(package, staging / "dst_demo", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        zipapp.create_archive(staging, target=output, main="dst_demo.__main__:main", compressed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Package only production Python code")
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
