"""Recognise your voice: after "Jarvis, learn my voice" (three sentences, once), buddy only obeys you.
Off until you enrol; "Jarvis, forget my voice" turns it off again.

A WeSpeaker CAM++ model (VoxCeleb, ~28 MB) turns each utterance into a voice fingerprint, run with
onnxruntime; the features (Kaldi-style 80-band log-mel fbank) are computed here with numpy.
BUDDY_VOICE_MATCH (default 0.45) is how alike a voice must be to yours: raise it if others get through,
lower it if it ignores you.
"""
import os
import urllib.request

import numpy as np

MODEL = os.path.expanduser("~/.freefall/models/speaker-campplus.onnx")
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "wespeaker_en_voxceleb_CAM%2B%2B.onnx")
VOICE = os.path.expanduser("~/.freefall/voice.npy")
RATE = 16000


def _mel_banks(n_mels=80, n_fft=512, rate=RATE, low=20.0, high=None):
    high = high or rate / 2
    mel = lambda f: 1127.0 * np.log(1.0 + f / 700.0)
    lo, hi = mel(low), mel(high)
    centers = np.linspace(lo, hi, n_mels + 2)
    freqs = mel(np.arange(n_fft // 2 + 1) * rate / n_fft)
    banks = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(n_mels):
        left, center, right = centers[m], centers[m + 1], centers[m + 2]
        up = (freqs - left) / (center - left)
        down = (right - freqs) / (right - center)
        banks[m] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = _mel_banks()
_WINDOW = np.hamming(400).astype(np.float32)


def fbank(samples):
    """16 kHz float samples (-1..1) -> (frames, 80) log-mel features, Kaldi defaults, mean removed."""
    x = np.asarray(samples, dtype=np.float32) * 32768.0  # the model was trained on int16-scale audio
    if len(x) < 400:
        return np.zeros((0, 80), dtype=np.float32)
    n = 1 + (len(x) - 400) // 160
    idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)  # remove DC
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)  # pre-emphasis
    frames = frames * _WINDOW
    power = np.abs(np.fft.rfft(frames, n=512)) ** 2
    feats = np.log(np.maximum(power @ _BANKS.T, np.finfo(np.float32).eps))
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)


class VoiceID:
    def __init__(self, threshold=None):
        self.threshold = float(threshold or os.environ.get("BUDDY_VOICE_MATCH", "0.45"))
        self.session = None
        self.owner = np.load(VOICE) if os.path.exists(VOICE) else None

    @property
    def enrolled(self):
        return self.owner is not None

    def _model(self):
        if self.session is None:
            if not os.path.exists(MODEL):  # first enrolment downloads it (~28 MB)
                os.makedirs(os.path.dirname(MODEL), exist_ok=True)
                urllib.request.urlretrieve(MODEL_URL, MODEL + ".part")
                os.replace(MODEL + ".part", MODEL)
            import onnxruntime
            self.session = onnxruntime.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
        return self.session

    def embed(self, samples):
        feats = fbank(samples)
        if len(feats) < 120:  # under ~1.2 s ("Yes."): too short to judge, so it is never rejected
            return None
        e = self._model().run(["embs"], {"feats": feats[None]})[0][0]
        return e / (np.linalg.norm(e) + 1e-9)

    def score(self, samples):
        """How alike this voice is to the enrolled one (-1..1), or None when it can't tell."""
        if self.owner is None:
            return None
        e = self.embed(samples)
        return None if e is None else float(e @ self.owner)

    def is_owner(self, samples):
        """True / False, or None when not enrolled or the clip is too short to judge."""
        s = self.score(samples)
        return None if s is None else s >= self.threshold

    def enroll(self, clips):
        embs = [e for e in (self.embed(c) for c in clips) if e is not None]
        if len(embs) < 2:
            return False
        owner = np.mean(embs, axis=0)
        self.owner = owner / np.linalg.norm(owner)
        os.makedirs(os.path.dirname(VOICE), exist_ok=True)
        np.save(VOICE, self.owner)
        return True

    def forget(self):
        self.owner = None
        if os.path.exists(VOICE):
            os.remove(VOICE)


def selftest():
    t = np.arange(RATE) / RATE
    f = fbank(0.1 * np.sin(2 * np.pi * 440 * t))
    assert f.shape == (98, 80) and abs(float(f.mean())) < 1e-3
    assert fbank(np.zeros(100)).shape == (0, 80)


if __name__ == "__main__":
    selftest()
    print("voiceid selftest ok")
