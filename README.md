# ![blood-osc — Open Sound Control](docs/banner.jpg)

Open Sound Control for [Blood](https://blood-lang.org/), with a binary codec, UDP I/O, SLIP stream framing, address pattern matching, native IPv4 service discovery, OSCQuery HTTP client and server support, and WebSocket subscriptions. Tested on Linux x86-64 with Blood 0.0.21.

## Install

Add this dependency to the `deps` list in your Blood package and run `blood pkg lock`. Commit the generated lockfile to pin the revision.

```blood
Dep {
    name: "osc"
    source: .Git { url: "https://github.com/TahvoDev/blood-osc.git", tag: "v0.2.1" }
    caps: [.Net, .Random]
}
```

## Send and receive

```blood
namespace demo

pub fn send_gain() needs { std.sys.Net } fails { std.sys.IoError, std.Malformed } {
    let socket = std.sys.bind_udp(std.sys.SocketAddr.localhost(0))?
    defer std.sys.Net.close_quiet(move socket)
    let packet = osc.Packet.Message("/mix/gain", [osc.Arg.Float(0.5)])
    let _ = osc.send_to(socket, std.sys.SocketAddr.localhost(9000), packet)?
}
```

Call from a `provide { std.sys.Host }` block. Bind a listening socket with `std.sys.bind_udp` and call `osc.receive(socket)?` to get a datagram with `packet` and `sender` fields. See the [loopback echo program](tests/live/main.blood.in).

For other transports, `osc.encode(packet)?` returns a byte vector and `osc.decode(bytes)?` parses one complete packet. Invalid packets fail with `std.Malformed`. The codec checks lengths, alignment, zero padding, address syntax, type tags and trailing bytes. It allows up to 32 nested bundle levels and 32 array levels. Strings accept UTF-8 without embedded NUL.

For untrusted data, use `osc.decode_limited(bytes, limit)?` alongside a byte limit. It charges one unit per packet plus one per type tag byte after the comma, including both array delimiters. This bounds the number of decoded values even when tags carry no payload. The budget is shared across all children of a bundle.

- `Packet.Message(address, args)` carries a vector of `Arg` values.
- `Packet.Bundle(time, packets)` preserves order and nesting. Time is a raw unsigned 64-bit NTP timetag. Use `1` for immediate delivery. The application schedules execution.
- `osc.matches("/mix//{gain,pan}", "/mix/1/gain")` matches across path levels. Patterns also support `*`, `?`, sets, ranges and negated sets. Wildcards operate on bytes, as in ASCII OSC paths.
- `osc.frame(bytes)` adds SLIP escaping and both END bytes. Accumulate one complete frame including its delimiters before calling `osc.unframe(frame)?`. Skip empty frames between packets.

| Wire tags | Blood Arg variants, in order |
| --- | --- |
| `i f s b` | Int(i32), Float(f32), Text(str), Blob(Vec&lt;u8&gt;) |
| `T F N I t` | True, False, Nil, Impulse, Time(u64) |
| `h d S c r m` | Long(i64), Double(f64), Symbol(str), Char(u32), Color(u32), Midi(u32) |
| `[ ... ]` | Array(Vec&lt;Arg&gt;) |

Color uses packed RGBA and MIDI uses port, status, data1, data2, most significant byte first.

## OSCQuery

```blood
namespace demo

pub fn query_once() needs { std.sys.Net } fails { std.sys.IoError, std.Malformed } {
    let tree = osc.Tree.new("Studio", 9000)
    tree.add("/mix/gain", "f", 3)?
    tree.set("/mix/gain", "VALUE", "[0.5]")?
    tree.set("/mix/gain", "RANGE", "[{\"MIN\":0,\"MAX\":1}]")?
    let listener = std.sys.Net.listen(std.sys.SocketAddr.localhost(8080), std.sys.ListenOptions {})?
    defer std.sys.Net.close_quiet(move listener)
    tree.serve_one(listener)?
}
```

The tree describes a UDP endpoint on port 9000. Your application owns that socket and keeps the tree in sync. The example serves one blocking GET on TCP port 8080. Call `serve_one` in a loop for successive requests. It closes each connection and caps request headers at 16 KiB. For concurrent clients or read deadlines, use your own HTTP server and pass its raw request target to `tree.get(target)`. Return the resulting `status` and `body` with content type `application/json`.

| GET target | Result |
| --- | --- |
| `/` | Full recursive tree with FULL_PATH and CONTENTS |
| `/?HOST_INFO` | Server name, UDP port, transport and extension flags |
| `/mix/gain` | Method, type, access and metadata |
| `/mix/gain?VALUE` | `{"VALUE":[0.5]}` |
| `/mix?TYPE` | `{}` for a pure container |
| `/missing` | HTTP 404 |

Register paths up to 64 segments deep. Supply type tags without a comma. ACCESS is 0 for no access, 1 for read, 2 for write and 3 for both. Registration creates parent containers and replacing a method clears its optional metadata. A VALUE query on an unreadable method returns 204. Unknown attributes return 400.

`set` accepts VALUE, RANGE, DESCRIPTION, TAGS, EXTENDED_TYPE, UNIT, CRITICAL, CLIPMODE and OVERLOADS. Supply a JSON fragment, including quotes around string values. The library validates JSON syntax. The application must align values and metadata with the declared OSC types, including nested arrays.

## OSCQuery client

Call `osc.query(addr, path, attribute)?` with a TCP socket address, a decoded path and an attribute name. It escapes both components and returns the same `Response` type as `tree.get`. Check `status` before calling `json()?`. Empty responses such as 204 have no JSON document.

```blood
let addr = std.sys.SocketAddr.localhost(8080)
let host = osc.query(addr, "/", "HOST_INFO")?
let tree = osc.query(addr, "/", "")?
let value = osc.query(addr, "/mix/gain", "VALUE")?
if value.status == 200 {
    let json = value.json()?
    // Inspect the VALUE array with json.get("VALUE").
}
```

Each call opens one blocking HTTP connection. The reader accepts Content-Length, chunked and close-delimited bodies with a 16 KiB header limit and an 8 MiB body limit. Use `osc.read_response(fd)?` to read a response on your own connection. These helpers use plain HTTP and have no built-in read deadlines.

## Native IPv4 mDNS and DNS-SD

Use `.Query` for `_oscjson._tcp.local` (HTTP port) and `.Udp` for `_osc._udp.local` (OSC port). A browser caches PTR, SRV and A records across datagrams, including compressed names. Supply monotonic seconds to both calls so expired records disappear. TTL zero removes a record immediately.

```blood
let fd = osc.mdns_socket()?
defer std.sys.Net.close_quiet(move fd)
let browser = osc.Browser.new(.Query)
osc.browse(fd, .Query)?
while true {
    let data = std.bytes.Bytes.new()
    let _ = std.sys.Net.recv_from(fd, mut data, 65535)?
    let now = std.sys.Clock.now() / 1000000000
    browser.ingest(data, now) catch { _ => continue }
    for service in browser.services(now)? {
        // service.address() is the HTTP endpoint for this browser.
        let host = osc.query(service.address(), "/", "HOST_INFO")?
        // Select a service and stop browsing when ready.
        return
    }
}
```

The example blocks until discovery. In an event loop, schedule repeat queries and call `browser.resolve(fd, now)?` periodically to request missing SRV and A records. The browser tracks up to 1,024 records and one IPv4 address per host. It uses the default multicast interface. When UDP 5353 is busy, `mdns_socket()` falls back to an ephemeral port for active queries with unicast replies. In this mode, refresh by polling since unsolicited announcements won't arrive.

For advertising and passive listening, use a socket bound to UDP 5353. On Linux with Avahi already running, use the [shared socket example](examples/shared_mdns.blood.in) in your application with `ffi: Ffi {}` and `provide { std.sys.Host, std.os.Libc }`. The core package needs no FFI grant.

```blood
let service = osc.Service {
    name: "Studio", kind: .Query, host: "studio",
    ip: std.sys.Ipv4Addr.parse("192.168.1.20")?, port: 8080
}
service.announce(fd, 120)?
let data = std.bytes.Bytes.new()
let from_peer = std.sys.Net.recv_from(fd, mut data, 65535)?
service.respond(fd, from_peer.addr, data, 120)?
```

Choose a unique instance name, a single host label without `.local`, and a reachable interface address. The application owns the receive loop, periodic announcements and conflict handling. Call `service.announce(fd, 0)?` before shutdown. Announcements include an empty TXT record. The responder answers multicast and legacy unicast queries.

## WebSocket subscriptions

Client and server use blocking TCP sockets. Keep one `WebSocket` per connection and close its descriptor on exit. Grant `.Random` for client handshakes and frame masks. Use the advertised WS_IP and WS_PORT when present, otherwise use the OSCQuery HTTP address.

```blood
let fd = std.sys.Net.connect(addr, .None)?
defer std.sys.Net.close_quiet(move fd)
let ws = osc.WebSocket.client(fd, addr)?
ws.subscribe(fd, "/mix/gain", true)?
match ws.receive(fd)? {
    .Osc(packet) => (), // Handle a decoded OSC message or bundle.
    .Text(text) => (),  // Handle JSON notifications.
    .Closed => return,
}
ws.subscribe(fd, "/mix/gain", false)?
ws.close(fd)?
```

On the server, call `tree.websocket_port(port)` to advertise LISTEN and WS_PORT in HOST_INFO. Zero disables advertising. Run a dedicated WebSocket listener alongside the existing HTTP listener. After accepting a peer, upgrade it with `osc.WebSocket.server(peer)?`. Pass incoming text events to `ws.command(tree, text)?` to apply LISTEN and IGNORE. Only registered readable methods can be subscribed to, and paths match exactly.

When a value changes, update the tree and call `ws.publish(peer, tree, "/mix/gain", [osc.Arg.Float(0.5)])?` for each connection. It returns true when it sent a binary OSC message. The application schedules command reads and updates. The library handles fragmentation, ping/pong and close frames and limits each incoming message to 8 MiB. Binary messages also have a shared decoding budget of 65,536 units as described above. Discard connection state on errors or disconnects. Reconnect and resubscribe to resume streaming.

## Performance

Every driver builds the same 32-byte `/mix` message, encodes it, decodes it and checks the address and arguments. **blood-osc handled 5.04 million round trips per second** on one logical CPU. No packets crossed the network.

![Million round trips per second, median of ten runs. oscpack 12.08, blood-osc 5.04, liblo 3.77, rosc 2.46 and go-osc 0.65.](docs/throughput.svg)

**Can you reuse the input buffer immediately?** With blood-osc, yes. The decoded packet owns its address and arguments. Rust’s rosc and Go’s go-osc also return independent messages. liblo allocates the arguments, but this driver reads the address from the wire buffer.

oscpack was fastest here. It writes into a stack buffer and reads the address and string directly from it. That works well for immediate processing. To keep those values, you’d need to keep the buffer or copy them. This test does neither. It measures each API as used, so it can’t tell us how much of the gap comes from ownership or validation.

See the [drivers, raw results and reproduction steps](docs/verification.md#codec-throughput) or the separate [UDP measurements](docs/verification.md#sustained-udp-echo).

## Verification

[GitHub Actions](https://github.com/TahvoDev/blood-osc/actions/workflows/test.yml) runs these checks on pushes to main and pull requests while the repository is public. You can also start a run manually from the Actions tab.

To run locally, start in the repository root with Blood and Clang 16+ on PATH.

```sh
blood check
blood lint
blood test
blood test --release
python -m venv .venv
.venv/bin/python -m pip install python-osc==1.10.3
.venv/bin/python tests/interop.py
.venv/bin/python tests/live.py --local
.venv/bin/python tests/live.py
```

The [fixture test](tests/interop.py) rebuilds a nested packet with python-osc, checks Blood's decoded values, then parses an independently constructed Blood packet with python-osc and compares the bytes. The [live test](tests/live.py) exchanges 129 UDP packets over loopback using a temporary consumer package. Use `--local` to test the checkout or omit it to fetch the published `v0.2.1` release. CI runs both.

CI also runs the [discovery test](tests/discovery.py). This optional local test builds the local package, briefly advertises a test service via Avahi and uses loopback HTTP and WebSocket servers. With avahi-daemon running and avahi-publish-service installed, run `.venv/bin/python -m pip install websockets==17.4` followed by `.venv/bin/python tests/discovery.py`.

For longer checks, `tests/run_fuzz.sh` runs the seeded parser fuzz suite (2,000,000 inputs per parser by default), and `python tests/campaign.py tests/expansion.blood.in` exercises the bounded WebSocket expansion path. See [docs/verification.md](docs/verification.md) for the recorded results, including sustained UDP stress and the five-library codec comparison.

Protocol references include the [OSC 1.0 specification](https://opensoundcontrol.stanford.edu/spec-1_0.html), [OSC 1.1 paper and notes](https://opensoundcontrol.stanford.edu/spec-1_1.html) and [Vidvox OSCQuery proposal](https://github.com/Vidvox/OSCQueryProposal).

## License

[MIT](LICENSE)
