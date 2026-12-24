"""Compare complete OSC message round trips with liblo and oscpack."""
from pathlib import Path
from statistics import median
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from time import perf_counter
import shlex
import shutil
import sys

from local_probe import prepare_workspace


def main(oscpack):
    sources = Path(__file__).with_suffix("").resolve()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        prepare_workspace(root)
        shutil.copy(sources / "main.blood.in", root / "probe/main.blood")
        run(["blood", "build", "probe.main", "--release", "-o", "./blood-osc"],
            cwd=root, check=True)
        flags = check_output(["pkg-config", "--cflags", "--libs", "liblo"], text=True)
        run(["g++", "-O3", "-DNDEBUG", "-I", oscpack, sources / "native.cpp",
             *[oscpack / "osc" / f"Osc{name}.cpp" for name in
               ("Types", "OutboundPacketStream", "ReceivedElements")],
             *shlex.split(flags), "-o", root / "native"], check=True)
        commands = {"blood-osc": ["./blood-osc"], "liblo": ["./native", "liblo"],
                    "oscpack": ["./native", "oscpack"]}
        samples = {name: [] for name in commands}
        order = list(commands)
        for trial in range(7):
            for name in order:
                start = perf_counter()
                result = check_output(commands[name], cwd=root, timeout=60)
                elapsed = perf_counter() - start
                if int(result) != 499999500000:
                    raise ValueError((name, result))
                if trial:
                    samples[name].append(round(1_000_000 / elapsed))
            order = order[1:] + order[:1]
        for name, rates in samples.items():
            print(name, rates, "median round trips/s", median(rates))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
