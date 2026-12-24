"""Pace sequenced UDP datagrams independently of replies. Linux only."""
from array import array
from math import ceil
from pathlib import Path
from select import select
from time import monotonic_ns
import socket
import struct

from local_probe import release_echo

RATE = 6000
SECONDS = 60
SECOND = 1_000_000_000
PREFIX = b"/stress\0,i\0\0"


def rss(pid):
    status = Path(f"/proc/{pid}/status").read_text()
    return int(status.split("VmRSS:")[1].split()[0])


def exercise(sock, pid):
    total = RATE * SECONDS
    timestamps = array("q", [0]) * total
    latencies = []
    sent = duplicates = malformed = 0
    samples = [rss(pid)]
    start = monotonic_ns()
    deadline = start + (SECONDS + 3) * SECOND
    while len(latencies) < total:
        now = monotonic_ns()
        if now >= deadline:
            break
        if now - start >= len(samples) * SECOND:
            samples.append(rss(pid))
        while sent < total and sent * SECOND // RATE <= now - start:
            packet = PREFIX + struct.pack(">i", sent)
            timestamps[sent] = monotonic_ns()
            sock.send(packet)
            sent += 1
        due = start + sent * SECOND // RATE if sent < total else deadline
        if not select([sock], [], [], max(0, due - monotonic_ns()) / SECOND)[0]:
            continue
        data = sock.recv(65535)
        received = monotonic_ns()
        if len(data) != 16 or not data.startswith(PREFIX):
            malformed += 1
            continue
        seq, = struct.unpack_from(">i", data, 12)
        if not 0 <= seq < sent:
            malformed += 1
        elif timestamps[seq] == 0:
            duplicates += 1
        else:
            latencies.append(received - timestamps[seq])
            timestamps[seq] = 0

    elapsed = (monotonic_ns() - start) / SECOND
    samples.append(rss(pid))
    count = len(latencies)
    print(f"{elapsed:.4f}s sent={sent} echoed={count} loss={sent-count} "
          f"{duplicates=} {malformed=} rate={count/elapsed:.2f}/s")
    print(f"RSS KiB start={samples[0]} peak_sample={max(samples)} "
          f"end={samples[-1]} growth={samples[-1]-samples[0]}")
    latencies.sort()
    for p in (50, 95, 99, 99.9, 100):
        if count:
            print(f"RTT p{p} {latencies[ceil(count*p/100)-1]/1000:.1f} us")
    if count != total or duplicates or malformed:
        raise SystemExit("incomplete or invalid UDP exchange")


if __name__ == "__main__":
    with release_echo() as (address, pid), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(address)
        sock.setblocking(False)
        exercise(sock, pid)
