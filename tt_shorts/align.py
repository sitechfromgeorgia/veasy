"""Word timings for a voice track we know the text of (forced alignment), for engines that don't
return them (Gemini TTS). Georgian uses a wav2vec2 CTC model with a Georgian character vocabulary.

Runs in the torch venv as its own process, so the render venv stays light:
  python -m tt_shorts.align <audio> <text file> <words.json> [lang]
Words with no letters the model knows ("AI", "83%") get times interpolated from their neighbours.
The same model also transcribes the track (greedy CTC) into <words>.heard.txt: speech.voice_qa() compares
it with the text the voice was given, to flag words the voice skipped or said differently ($0, no extra model).
"""
import json
import os
import sys

MODELS = {"ka": "xsway/wav2vec2-large-xlsr-georgian"}  # Apache-2.0; the WhisperX alignment default for ka
ALIGN_CHUNK_SECONDS = float(os.environ.get("SHORTS_ALIGN_CHUNK_SECONDS", "25"))


def chunk_bounds(samples, rate, seconds=None):
    """[(start, end)] sample windows for the CTC forward pass: 25 s windows keep a 1-2 minute script's attention
    memory bounded (the whole 3-minute audio in one forward pass is quadratic in the time steps)."""
    seconds = float(seconds or ALIGN_CHUNK_SECONDS)
    size = max(1, int(rate * seconds))
    return [(i, min(samples, i + size)) for i in range(0, samples, size)]


def load_wav(path, torch):
    """16-bit PCM WAV -> (channels x samples float tensor, rate) with the standard library: newer torchaudio
    needs torchcodec just to read a file, and Gemini's WAV is plain PCM."""
    import array
    import wave
    with wave.open(str(path)) as w:
        ch, rate, width, n = w.getnchannels(), w.getframerate(), w.getsampwidth(), w.getnframes()
        if width != 2:
            raise ValueError(f"{path}: {8 * width}-bit WAV, expected 16-bit PCM")
        pcm = array.array("h", w.readframes(n))
    x = torch.tensor(pcm, dtype=torch.float32) / 32768.0
    return x.reshape(-1, ch).T.contiguous(), rate


def align(audio, text, lang="ka"):
    import torch
    import torchaudio
    from torchaudio.functional import forced_align, merge_tokens
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

    name = MODELS[lang]
    proc = Wav2Vec2Processor.from_pretrained(name)
    model = Wav2Vec2ForCTC.from_pretrained(name).eval()
    vocab = proc.tokenizer.get_vocab()
    blank, sep = proc.tokenizer.pad_token_id, vocab.get("|")

    wav, sr = load_wav(audio, torch)
    wav = torchaudio.functional.resample(wav.mean(0), sr, 16000)
    parts = []
    with torch.inference_mode():
        for start, end in chunk_bounds(wav.shape[0], 16000):
            inputs = proc(wav[start:end].numpy(), sampling_rate=16000, return_tensors="pt").input_values
            parts.append(model(inputs).logits)
        emission = torch.log_softmax(torch.cat(parts, dim=1), dim=-1)
    sec_per_frame = wav.shape[0] / 16000 / emission.shape[1]
    align.heard = proc.batch_decode(emission.argmax(-1))[0]  # what the model hears, for the voice check

    words = text.split()
    targets, owner = [], []
    for i, w in enumerate(words):
        ids = [vocab[c] for c in w.lower() if c in vocab and vocab[c] not in (blank, sep)]
        if not ids:
            continue
        if targets and sep is not None:
            targets.append(sep)
            owner.append(-1)
        targets += ids
        owner += [i] * len(ids)
    if not targets:
        raise ValueError("nothing to align: no word has letters the model knows")
    path, scores = forced_align(emission, torch.tensor([targets], dtype=torch.int32), blank=blank)
    spans = merge_tokens(path[0], scores[0].exp(), blank=blank)  # its default blank=0 isn't this model's
    if len(spans) != len(targets):
        raise RuntimeError(f"alignment mismatch: {len(spans)} spans for {len(targets)} tokens")

    times = {}
    for span, i in zip(spans, owner):
        if i < 0:
            continue
        s, e = span.start * sec_per_frame, span.end * sec_per_frame
        a, b = times.get(i, (s, e))
        times[i] = (min(a, s), max(b, e))
    out, total = [], wav.shape[0] / 16000
    for i, w in enumerate(words):
        if i in times:
            s, e = times[i]
            if any(c.isalnum() and c.lower() not in vocab for c in w):  # "Microsoft-ის": only "ის" was heard
                s = out[-1]["end"] if out else 0.0
        else:  # no known letters: share the gap between the neighbours
            prev = max((times[j][1] for j in times if j < i), default=0.0)
            nxt = min((times[j][0] for j in times if j > i), default=total)
            s, e = prev, max(prev + 0.05, nxt)
        out.append({"text": w, "start": round(s, 3), "end": round(e, 3)})
    return out


if __name__ == "__main__":
    audio, text_file, out_file = sys.argv[1:4]
    lang = sys.argv[4] if len(sys.argv) > 4 else "ka"
    words = align(audio, open(text_file, encoding="utf-8").read(), lang)
    open(out_file, "w", encoding="utf-8").write(json.dumps(words, ensure_ascii=False, indent=1))
    open(out_file.rsplit(".", 1)[0] + ".heard.txt", "w", encoding="utf-8").write(getattr(align, "heard", ""))
    print(f"aligned {len(words)} words")
