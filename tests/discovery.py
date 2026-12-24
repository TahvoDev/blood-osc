"""Optional Linux LAN test with avahi-daemon, avahi-publish-service and websockets."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from queue import Queue
import shutil
from subprocess import Popen, PIPE, run
from tempfile import TemporaryDirectory
from threading import Thread

from websockets.sync.server import serve


class HostInfo(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path == "/?HOST_INFO"
        body = json.dumps({"WS_PORT": ws_port, "EXTENSIONS": {"LISTEN": True}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def stream(ws):
    commands.put(json.loads(ws.recv(timeout=5)))
    ws.ping(b"ping")
    ws.send([b"/gain\0\0\0", b",i\0\0\0\0\0*"])
    commands.put(json.loads(ws.recv(timeout=5)))
    ws.close()


commands = Queue()
with TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), HostInfo) as http, \
        serve(stream, "127.0.0.1", 0, compression=None) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    ws_port = server.socket.getsockname()[1]
    root = Path(tmp)
    (root / "osc").mkdir()
    (root / "probe").mkdir()
    for source in Path.cwd().glob("*.blood"):
        if source.is_file():
            shutil.copy(source, root / "osc")
    (root / "workspace.blood").write_text('Workspace { members: ["osc", "probe"] }')
    (root / "probe/package.blood").write_text(
        'Package { name: "probe", deps: [Dep { name: "osc", caps: [.Net, .Random] }] }')
    source = Path(__file__).with_suffix("") / "main.blood.in"
    (root / "probe/main.blood").write_text(
        source.read_text().replace("HTTP_PORT", str(http.server_port)).replace("SOCKET_PORT", str(ws_port)))
    run(["blood", "build", "probe.main", "-o", "./discover"], cwd=root, check=True)
    Thread(target=http.serve_forever, daemon=True).start()
    with Popen(["avahi-publish-service", "Blood OSC test", "_oscjson._tcp", str(http.server_port)],
               stderr=PIPE, text=True) as publisher:
        try:
            assert "Established" in publisher.stderr.readline()
            run(["./discover"], cwd=root, check=True, timeout=10)
            for action in ("LISTEN", "IGNORE"):
                assert commands.get(timeout=2) == {"COMMAND": action, "DATA": "/gain"}
        finally:
            publisher.terminate()
            http.shutdown()
    print("Avahi discovery, HOST_INFO and fragmented WebSocket OSC passed")
