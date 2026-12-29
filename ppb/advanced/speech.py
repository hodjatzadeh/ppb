"""Local Kokoro ONNX speech. Never send scripts to a remote provider."""
from dataclasses import asdict, dataclass
from pathlib import Path
import re
from threading import Lock
import unicodedata
import wave

from ppb.advanced.runtime import atomic_output, missing_tool, tool, tool_path
from ppb.modular.prerequisites import KOKORO_ASSETS, model_root, speech_blockers


@dataclass(frozen=True)
class Voice:
    id: str
    accent: str
    gender: str


_GROUPS = {
    'af': 'heart alloy aoede bella jessica kore nicole nova river sarah sky',
    'am': 'adam echo eric fenrir liam michael onyx puck santa',
    'bf': 'alice emma isabella lily',
    'bm': 'daniel fable george lewis',
}
VOICES = {f'{code}_{name}': Voice(f'{code}_{name}',
                                  'en-US' if code[0] == 'a' else 'en-GB',
                                  'female' if code[1] == 'f' else 'male')
          for code, names in _GROUPS.items() for name in names.split()}


def voices():
    return [asdict(entry) for entry in VOICES.values()]


def segments(text):
    """Keep neural input bounded, without truncating long sentences or paragraphs."""
    for paragraph in re.split(r'\n\s*\n', text.strip()):
        chunk = ''
        for word in paragraph.split():
            if len(word) > 160:
                raise ValueError('A word exceeds 160 characters; break it into speakable pieces')
            candidate = (chunk + ' ' + word).strip()
            if len(candidate) > 185:
                yield chunk
                chunk = word
            else:
                chunk = candidate
                if len(chunk) > 75 and word.endswith(('.', '?', '!')):
                    yield chunk
                    chunk = ''
        if chunk:
            yield chunk


class KokoroSpeech:
    """Reuse one CPU session per instance and serialize access to phonemizers."""
    def __init__(self, model_dir=None):
        self.root = model_root(model_dir)
        self._engine = None
        self._lock = Lock()

    def _load(self):
        model, pack = (self.root / name for name in KOKORO_ASSETS)
        try:
            from kokoro_onnx import Kokoro
            import onnxruntime as ort
        except (ImportError, OSError) as exc:
            raise RuntimeError(f'Kokoro or ONNX Runtime failed to load: {exc}. See docs/WINDOWS_SMOKE.md.') from exc
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
        return Kokoro.from_session(session, str(pack))

    def generate(self, text, output, *, voice='af_heart', speed=1.0):
        if voice not in VOICES:
            raise ValueError('Select a Kokoro American or British voice from the catalog')
        if type(speed) not in (float, int) or not 0.75 <= speed <= 1.35:
            raise ValueError('Speech speed must be 0.75–1.35')
        if not isinstance(text, str) or not text.strip() or len(text) > 50_000:
            raise ValueError('Supply between 1 and 50,000 characters of English speech')
        if any(c.isalpha() and 'LATIN' not in unicodedata.name(c, '') for c in text):
            raise ValueError('Kokoro in PPB accepts English text only; use manual exchange for Persian')
        parts = list(segments(text))
        target = Path(output)
        if target.suffix.lower() not in ('.wav', '.mp3'):
            raise ValueError('Speech output must be WAV or MP3')
        if self._engine is None and (problems := speech_blockers(self.root)):
            raise RuntimeError(' '.join(problems))
        if target.suffix.lower() == '.mp3' and not tool_path('ffmpeg'):
            raise RuntimeError(missing_tool('ffmpeg'))
        import numpy as np
        with atomic_output(target) as candidate, self._lock:
            if self._engine is None:
                self._engine = self._load()
            raw = candidate if target.suffix.lower() == '.wav' else candidate.with_name('speech.wav')
            frames = 0
            with wave.open(str(raw), 'wb') as wav:
                wav.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
                for i, part in enumerate(parts):
                    samples, rate = self._engine.create(part, voice=voice, speed=speed, lang=VOICES[voice].accent.lower())
                    audio = np.asarray(samples).reshape(-1)
                    if not audio.size or rate != 24000 or not np.isfinite(audio).all():
                        raise RuntimeError('Kokoro produced invalid audio; check script and weights')
                    if i:
                        wav.writeframes(b'\0' * 5760)
                        frames += 2880
                    wav.writeframes((audio.clip(-1, 1) * 32767).astype('<i2').tobytes())
                    frames += len(audio)
            if raw != candidate:
                tool('ffmpeg', '-v', 'error', '-y', '-i', raw, '-threads', '2', '-codec:a', 'libmp3lame', '-q:a', '4', candidate)
        return {'output': str(target), 'voice': voice, 'durationMs': round(frames / 24)}
