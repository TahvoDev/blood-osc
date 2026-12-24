"""Prepare a temporary Blood consumer of the current checkout."""
from contextlib import contextmanager
from pathlib import Path
from subprocess import PIPE, Popen, run
from tempfile import TemporaryDirectory
import selectors
import socket
import shutil


def prepare_workspace(root):
    (root / "osc").mkdir()
    (root / "probe").mkdir()
    for source in Path(__file__).resolve().parents[1].glob("*.blood"):
        if source.is_file():
            shutil.copy(source, root / "osc")
    (root / "workspace.blood").write_text('Workspace { members: ["osc", "probe"] }')
    (root / "probe/package.blood").write_text(
        'Package { name: "probe", deps: [Dep { name: "osc", caps: [.Net, .Random] }] }')


def build_echo(root):
    """Build the release UDP echo server in a fresh temporary workspace."""
    prepare_workspace(root)
    shutil.copy(Path(__file__).parent / "live/main.blood.in", root / "probe/main.blood")
    run(["blood", "build", "probe.main", "--release", "-o", "./echo"],
        cwd=root, check=True, timeout=120)


@contextmanager
def release_echo():
    """Yield a loopback address and PID, always reaping the child."""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        build_echo(root)
        with Popen(["./echo"], cwd=root, stdout=PIPE) as echo:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(echo.stdout, selectors.EVENT_READ)
                    if not selector.select(5):
                        raise TimeoutError("echo startup")
                    port = int(echo.stdout.readline())
                yield ("127.0.0.1", port), echo.pid
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.sendto(b"/quit\0\0\0,\0\0\0", ("127.0.0.1", port))
                if echo.wait(timeout=3):
                    raise RuntimeError("echo failed")
            finally:
                if echo.poll() is None:
                    echo.kill()
