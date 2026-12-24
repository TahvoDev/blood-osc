"""Run from the package root with python-osc==1.10.3 installed."""
from pathlib import Path
import os
import subprocess
from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.osc_bundle_builder import OscBundleBuilder, IMMEDIATELY
from pythonosc.osc_bundle import OscBundle

def reference():
    msg = OscMessageBuilder(address="/mix/1")
    for tag, value in zip("ifsbhdTFNrm", [-42, 0.5, "café", b"\xc0\xdb\x00",
                                            -5000000000, -1.25, True, False, None,
                                            0xff008080, (1, 144, 60, 127)], strict=True):
        msg.add_arg(value, tag)
    msg.add_arg([7, "ok"], ["i", "s"])
    child = OscBundleBuilder(IMMEDIATELY)
    child.add_content(OscMessageBuilder(address="/ping").build())
    bundle = OscBundleBuilder(IMMEDIATELY)
    bundle.add_content(msg.build())
    bundle.add_content(child.build())
    return bundle.build()

expected = reference()
fixture = Path("tests/python.osc")
if not fixture.exists():
    fixture.write_bytes(expected.dgram)
assert fixture.read_bytes() == expected.dgram
out = Path(".blood/blood.osc")
out.unlink(missing_ok=True)
subprocess.run(["blood", "test", "-k", "interop"], check=True,
               env={**os.environ, "BLOOD_NO_VERDICT_CACHE": "1"})
actual = OscBundle(out.read_bytes())
assert actual.content(0).address == "/mix/1"
assert actual.content(0).params == expected.content(0).params
assert actual.content(1).content(0).address == "/ping"
assert actual.dgram == expected.dgram
print("python-osc ↔ Blood: values and bytes agree")
