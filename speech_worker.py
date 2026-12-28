"""Speech work in a process of its own (from 2.16.1): tell speakers apart, and Parakeet.

Both run inside a library that holds Python's lock for minutes. In the app itself every page stands still for that long. This file is
started by conversation.py, knows nothing of the app and imports nothing from it.

  stdin    one line of JSON {job, count, threads, samples, paths}, then the sound as 16 bit numbers. It stays open: its end means that the app
           is gone, and the process ends too. The sound never lies in a file for this.
  stdout   lines that begin with "@": {"share": 0.4}, at the end {"result": [...]} or {"error": "..."}
"""
import json
import os
import sys
import threading

RATE = 16000


def say(out, **k):
    out.write("@" + json.dumps(k, ensure_ascii=True) + "\n")
    out.flush()


def speakers(x, q, share):
    import sherpa_onnx as so
    p = q["paths"]
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=p["segmentation"]), num_threads=q["threads"]),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=p["voices"], num_threads=q["threads"]),
        clustering=so.FastClusteringConfig(num_clusters=q["count"] or -1, threshold=q["same_voice"]), min_duration_on=0.3, min_duration_off=0.5)
    if not cfg.validate():
        raise RuntimeError("models")

    def progress(done, total):
        share(done / max(1, total))
        return 0
    return [(s.start, s.end, s.speaker) for s in so.OfflineSpeakerDiarization(cfg).process(x, callback=progress).sort_by_start_time()]


def parakeet(x, q, share):
    """[(from, to, word)] for the passages in q["cuts"]."""
    import sherpa_onnx
    p = q["paths"]
    r = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=p["encoder"], decoder=p["decoder"], joiner=p["joiner"], tokens=p["tokens"], num_threads=q["threads"], model_type="nemo_transducer")
    out, C = [], q["cuts"]
    for a, b in zip(C, C[1:]):
        s = r.create_stream()
        s.accept_waveform(RATE, x[a:b])
        r.decode_stream(s)
        words, t0 = [], a / RATE
        for tok, t in zip(s.result.tokens, s.result.timestamps):
            if tok.startswith((" ", "▁")) or not words:
                words.append([t0 + t, t0 + t + 0.2, tok.strip(" ▁")])
            else:
                words[-1][1:] = [t0 + t + 0.1, words[-1][2] + tok]
        out += [w for w in words if w[2]]
        share(b / len(x))
    return out


def main():
    out = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)                                   # what the library prints does not mix with the answer
    try:
        if os.name != "nt":
            os.nice(10)
        import numpy as np
        src = sys.stdin.buffer
        q = json.loads(src.readline())
        raw = src.read(q["samples"] * 2)
        if len(raw) != q["samples"] * 2:
            return 1
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768

        def watch():
            src.read(1)
            os._exit(1)
        threading.Thread(target=watch, daemon=True).start()
        say(out, result={"speakers": speakers, "parakeet": parakeet}[q["job"]](x, q, lambda s: say(out, share=round(s, 4))))
        return 0
    except Exception as ex:
        import traceback
        traceback.print_exc()
        say(out, error=str(ex)[:200])
        return 1


if __name__ == "__main__":
    code = main()
    sys.stderr.flush()
    os._exit(code)                                  # the watching thread still sits on stdin
