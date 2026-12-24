# Verification on Linux x86-64

Except for the refreshed codec benchmark below, these measurements apply to the checkout with the bundle depth and WebSocket expansion fixes. The machine had an Intel Core i5-8400 and ran Blood 0.0.21 with Clang 18.0.3. Run the commands from the repository root, one at a time. The network probes build temporary consumers and use ephemeral loopback ports.

## Codec properties

```sh
BLOOD_NO_VERDICT_CACHE=1 blood test -k property --show-output
```

The [generator](../property_tests.blood) used seed `0x5eed0c5c0dec0de1`. All 100,000 trials passed, with 122,266 packet nodes and 277,673 arguments across all 16 variants. Every thousandth trial used 32 array levels, 32 bundle levels or both. Separate cases tested rejection at level 33. The oracle compares recursive values, including floating-point bits, then checks byte-identical re-encoding. This covers signed zero and NaN payloads without relying on floating-point equality.

## Parser fuzzing

```sh
tests/run_fuzz.sh
```

The [fuzz tests](../fuzz_tests.blood) and [helpers](../fuzz_support.blood) use fixed SplitMix64 seeds and combine raw random bytes, valid-corpus corruption, insertion/deletion/truncation and parser-shaped structured inputs. The [runner](../tests/run_fuzz.sh) executes one parser at a time in release mode under `nice -n 19` with a 120-second timeout. All four runs exited zero with no crashes, hangs or oracle mismatches:

| Parser | Seed | Inputs | Output summary | Loop time | Peak RSS |
| --- | ---: | ---: | --- | ---: | ---: |
| OSC `decode` | 11463099802975148233 | 2,000,000 | `accepted=341336 rejected=1658664 mismatches=0` | 417 ms | 164,484 KiB |
| mDNS `requested` + `ingest` | 11885347492975706375 | 2,000,000 | `ingest_ok=1138125 ingest_err=861875 services_total=45117 oracle_errors=0` | 898 ms | 150,176 KiB |
| SLIP `unframe` | 13240936929862573082 | 2,000,000 | `accepted=1147393 rejected=852607 valid_checked=699086 mismatches=0` | 541 ms | 135,288 KiB |
| WebSocket `receive` | 11400714819323198485 | 2,000,000 | `semantic_checked=599942 text_ok=193481 osc_ok=31633 mismatches=0` | 959 ms | 215,052 KiB |

The OSC oracle requires accepted arbitrary inputs to re-encode byte-for-byte. SLIP requires `frame(unframe(data)) == data`. mDNS checks accepted calls and service iteration. WebSocket checks text, OSC, fragmentation and frame validation against `/dev/null`, without network traffic. Valid control frames reach a response write that reports `IoError` on `/dev/null`, so its `closed_ok` count is zero; header and payload validation is still exercised.

## WebSocket expansion

```sh
python tests/campaign.py tests/expansion.blood.in
```

The release [campaign probe](../tests/expansion.blood.in) feeds `WebSocket.receive` an 8 MiB binary frame containing an OSC message with almost one `True` tag per byte. It runs under a 180-second timeout and a 512 MiB virtual-memory limit. With the shared 65,536-unit decode budget, the receiver rejects the frame in 0.02 s with 26,696 KiB peak RSS. The same probe against the pre-fix checkout peaked at 321,424 KiB before failing. Standalone `osc.decode` remains available for larger trusted packets.

## Live applications

```sh
python tests/puredata.py
python tests/stress.py
```

[Pure Data](../tests/puredata.py) 0.55-2 ran headless with audio and MIDI disabled. Its `oscformat -f ifs` object sent a UDP message to Blood. After Blood decoded and re-encoded it, Pure Data's `oscparse` printed `ECHO: list mix gain 42 0.5 studio`. The probe requires `pd` on PATH. The existing python-osc fixture and 129 local UDP exchanges also passed.

A separate manual check built liblo 0.32 `oscsend` and `oscdump` from source. `oscsend 127.0.0.1 <port> /interop/from_liblo ifsThd 42 1.5 hello -5000000000 -1.25` reached the Blood echo through a loopback relay; the 60-byte echo was byte-identical and `oscdump -L <port>` printed `eed765dd.b66ba493 /interop/from_liblo ifsThd 42 1.500000 "hello" #T -5000000000 -1.250000`. This was a one-off check rather than an automated test.

## Sustained UDP echo

The [load driver](../tests/stress.py) paced 16-byte `/stress` messages with unique int32 sequence IDs for 60 seconds. It sent independently of replies, checked every returned address, tag and ID, and allowed three seconds for late replies. On loopback the release server echoed 360,000 of 360,000 messages at 6,000/s with zero duplicates or malformed replies. Its sampled RSS grew from 2,164 to 2,180 KiB (+16 KiB, one-second sampling).

| Median RTT | p95 | p99 | p99.9 | Maximum |
| ---: | ---: | ---: | ---: | ---: |
| 42.6 µs | 111.2 µs | 160.3 µs | 523.4 µs | 9.782 ms |

Times include Python scheduling and both UDP directions. A separate run of the original checkout also returned all 360,000 messages with 16 KiB RSS growth. Neither run establishes a maximum rate or predicts loss over a physical network.

## Codec throughput

The [driver](../tests/bench.py) times one million in-memory round trips per process. Each iteration constructs `/mix` with an increasing int32, float32 `0.5` and string `gain`, encodes it, decodes it and checks the address, argument types, count, float and string. The driver rejects any process whose decoded integers do not sum to 499,999,500,000. The 32 bytes comprise 8 each for the padded address, type tags, two numbers together and padded string.

### What each driver does

| Driver | Where the decoded values live |
| --- | --- |
| [oscpack](../tests/bench/native.cpp) | Writes to a 128-byte stack buffer. The address and string point into that buffer. |
| [blood-osc](../tests/bench/main.blood.in) | Returns an owned packet. The [decoder](../codec.blood) checks the address, UTF-8 text, zero padding, argument budget and end of input. |
| [liblo](../tests/bench/native.cpp) | Allocates input and decoded messages and a wire buffer. The driver reads the address from the buffer and arguments from the decoded message. |
| [rosc](../tests/bench/rust/main.rs) | Builds an owned packet with Rust strings and a vector of arguments. `decode_udp` parses bytes in memory and returns another owned packet. |
| [go-osc](../tests/bench/go/main.go) | Returns an independent message. The timed loop includes converting the encoded byte slice to the string required by `ParsePacket`. |

The drivers consume the values immediately. None retains messages across iterations. Ownership, validation, compiler optimizations, runtime and allocation strategies all vary together. These results cannot isolate any one cost or predict performance on bundles, malformed input or network traffic.

### Reproduce the comparison

Install Blood, Clang, liblo 0.32 with pkg-config metadata, G++ and the [oscpack source tree](https://github.com/rossbencina/oscpack/tree/3e7e3a102e316d75fe176885a6dd08f216f2eac0). The extended run also needs Cargo, Rust and Go. Select an available logical CPU.

```sh
taskset -c 4 python tests/bench.py /path/to/oscpack --extended
```

The chart uses blood-osc [9479fd8](https://github.com/TahvoDev/blood-osc/commit/9479fd82c509fb546180e4260afb8ce1a2ced8a2) on an Intel Core i5-8400 running Linux x86-64. Builds used Blood 0.0.21 in release mode with Clang 22.0.0 (ROCm), GCC `-O2` for liblo, G++ 16.2.1 `-O3` for the C++ driver and oscpack, Rust 1.100.0 in release mode for [rosc 0.11.4](https://docs.rs/rosc/0.11.4/rosc/) and Go 1.27.3 for [go-osc cec5a8a](https://github.com/hypebeast/go-osc/tree/cec5a8a1e5f5e7ad4d40df8f5a5e36148e8ac128).

Each library gets one discarded warmup followed by two full rotations through all starting positions. This gives ten samples per library with `--extended` or six for the original three libraries without it. Rates include process startup and shutdown. Builds are outside the timer.

| Library | Median round trips/s | Ten runs in order (round trips/s) |
| --- | ---: | --- |
| oscpack | 12,076,541 | 12159959, 12149848, 12029532, 12025838, 12130534, 12057307, 12057633, 12095449, 12166608, 12011023 |
| blood-osc | 5,044,325 | 5042596, 5039180, 5043952, 5046888, 5044698, 5049396, 5047617, 5043000, 5047189, 5043708 |
| liblo | 3,772,483 | 3776263, 3727367, 3776389, 3724408, 3726874, 3777344, 3773616, 3777337, 3771350, 3718807 |
| rosc | 2,460,623 | 2460691, 2460555, 2461055, 2462560, 2461888, 2461221, 2439416, 2436500, 2453840, 2460137 |
| go-osc | 646,763 | 635931, 635643, 640576, 648321, 650003, 640739, 649992, 648308, 645218, 648409 |

### Earlier blood-osc profiling

The timed loop includes checking the decoded arguments. Compared with [the previous version](https://github.com/TahvoDev/blood-osc/commit/eccfca588d3f78757aca25b7914f0b97416901cc), Blood's allocation profiler reported three allocations per iteration, down from seven. Direct comparisons of scalar `Arg` values eliminated four allocations in those checks.

To isolate the codec changes, a separate run matched the decoded `Float` and `Text` variants and compared their contents directly in both versions. Median time for one million iterations fell from 214.3 ms to 187.5 ms over six interleaved runs, a 14% throughput gain. The chart uses the original scalar comparisons.
