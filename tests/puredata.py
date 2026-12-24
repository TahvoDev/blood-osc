"""Round-trip a message through Pure Data's oscformat and oscparse objects."""
from pathlib import Path
from subprocess import PIPE, STDOUT, run
from tempfile import TemporaryDirectory

from local_probe import release_echo


PATCH = r"""#N canvas 0 0 600 400 12;
#X obj 20 20 loadbang;
#X msg 20 60 connect 127.0.0.1 PORT;
#X obj 20 180 netsend -u -b;
#X obj 20 220 sel 1;
#X msg 200 60 42 0.5 studio;
#X obj 200 100 oscformat -f ifs mix gain;
#X obj 180 220 oscparse;
#X obj 180 260 print ECHO;
#X obj 380 60 delay 1000;
#X msg 380 100 \; pd quit;
#X connect 0 0 1 0;
#X connect 0 0 8 0;
#X connect 1 0 2 0;
#X connect 2 0 3 0;
#X connect 3 0 4 0;
#X connect 4 0 5 0;
#X connect 5 0 2 0;
#X connect 2 1 6 0;
#X connect 6 0 7 0;
#X connect 8 0 9 0;
"""


def main():
    with release_echo() as ((_, port), _pid), TemporaryDirectory() as temp:
        root = Path(temp)
        patch = root / "probe.pd"
        patch.write_text(PATCH.replace("PORT", str(port)))
        pd = run(["pd", "-noprefs", "-nogui", "-noaudio", "-nomidi", "-nrt",
                  "-open", patch], stdout=PIPE, stderr=STDOUT, text=True,
                 check=True, timeout=10)
        print(pd.stdout, end="")
        if pd.stdout.splitlines().count("ECHO: list mix gain 42 0.5 studio") != 1:
            raise ValueError("unexpected Pure Data response")


if __name__ == "__main__":
    main()
