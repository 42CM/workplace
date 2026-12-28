"""The real way of telling speakers apart, with network: loads the program part and the models like the first conversation does, then counts the voices.

    python werkzeuge/tests/speakertest.py          with the Python of work/place, because the program part is installed there

The sound is the public example of sherpa-onnx with four speakers (57 seconds). About one minute, about 100 MB."""
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("BRIEFING_DATA", tempfile.mkdtemp(prefix="wp-speakertest-"))
sys.path.insert(0, str(ROOT))
import conversation as C  # noqa: E402

SOUND = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/0-four-speakers-zh.wav"

if __name__ == "__main__":
    d, step, stop = Path(tempfile.mkdtemp()), lambda share: None, lambda: False
    print("Baustein fehlt:", C.sherpa_missing())
    C.install_sherpa()
    assert not C.sherpa_missing()
    for name in ("segmentation", "voices"):
        C.fetch(name, d / "models", step, stop)
    urllib.request.urlretrieve(SOUND, d / "sound.wav")
    x, t = C.load(d / "sound.wav"), time.time()
    found = {s[2] for s in C.speakers(x, d / "models", 0, step, stop)}
    print("%d Stimmen in %d Sekunden Ton, gerechnet in %d Sekunden" % (len(found), len(x) / C.RATE, time.time() - t))
    assert len(found) == 4, found
