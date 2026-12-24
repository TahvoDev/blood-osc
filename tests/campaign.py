"""Build a standalone test in a disposable copy and bound its CPU time and memory."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import shutil
import sys


def campaign(template):
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for source in Path(__file__).resolve().parents[1].glob("*.blood"):
            if source.is_file():
                shutil.copy(source, root)
        shutil.copy(template, root / "campaign.blood")
        run(["blood", "build", "osc.main", "--release", "-o", "./campaign"],
            cwd=root, check=True, timeout=120)
        run(["/usr/bin/time", "-f", "%e s elapsed, peak RSS %M KiB",
             "timeout", "-k", "5s", "180s", "prlimit", "--as=536870912", "./campaign"],
            cwd=root, check=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python tests/campaign.py TEST.blood.in ...")
    for name in sys.argv[1:]:
        campaign(Path(name))
