"""Exercise the published GitHub package as an external Blood dependency."""
from pathlib import Path
from subprocess import Popen, PIPE, run
from tempfile import TemporaryDirectory
import socket

from pythonosc.osc_bundle_builder import OscBundleBuilder
from pythonosc.osc_bundle import OscBundle
from pythonosc.osc_message import OscMessage
from pythonosc.osc_message_builder import OscMessageBuilder


def corpus():
    for n in range(1, 65):
        builder = OscMessageBuilder(address=f"/channel/{n}")
        builder.add_arg(-(2**31) if n % 2 else 2**31 - 1, "i")
        builder.add_arg(2**63 - n if n % 2 else -(2**63), "h")
        builder.add_arg(-n / 3, "f")
        builder.add_arg(n / 7, "d")
        builder.add_arg("é" * (n % 5) + "a" * (n % 4), "s")
        builder.add_arg(bytes(range(n)), "b")
        builder.add_arg([n, [True, False]], ["i", ["T", "F"]])
        message = builder.build()
        yield message
        bundle = OscBundleBuilder(1700000000.5 + n)
        bundle.add_content(message)
        yield bundle.build()
    yield OscMessageBuilder(address="/quit").build()


def exchange(port):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect(("127.0.0.1", port))
        for count, original in enumerate(corpus(), start=1):
            sock.send(original.dgram)
            wire = sock.recv(65535)
            assert wire == original.dgram, count
            if isinstance(original, OscBundle):
                returned = OscBundle(wire)
                assert returned.timestamp == original.timestamp
                assert returned.content(0).params == original.content(0).params
            else:
                returned = OscMessage(wire)
                assert returned.address == original.address
                assert returned.params == original.params
    print(f"{count} live UDP exchanges passed")


with TemporaryDirectory() as temp:
    for template in Path(__file__).with_suffix("").glob("*.in"):
        (Path(temp) / template.stem).write_bytes(template.read_bytes())
    run(["blood", "pkg", "lock"], cwd=temp, check=True)
    run(["blood", "build", "-o", "./probe"], cwd=temp, check=True)
    with Popen(["./probe"], cwd=temp, stdout=PIPE) as probe:
        try:
            exchange(int(probe.stdout.readline()))
            assert probe.wait(timeout=3) == 0
        finally:
            if probe.poll() is None:
                probe.kill()
