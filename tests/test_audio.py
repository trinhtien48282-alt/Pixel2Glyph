"""AudioDecoder on generated media (a WAV tone; no user files)."""

import wave

import numpy as np
import pytest
from PIL import Image

from pixel2glyph.core.decoder import MediaError, MediaNotFoundError
from pixel2glyph.playback.audio import FRAME_BYTES, SAMPLE_RATE, AudioDecoder

SECOND_BYTES = SAMPLE_RATE * FRAME_BYTES


def write_tone(path, seconds=1.0, rate=44100):
    """A mono 440 Hz sine WAV."""
    t = np.arange(int(seconds * rate)) / rate
    samples = (0.5 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


def total_bytes(path, start=0.0):
    with AudioDecoder(path) as decoder:
        return sum(len(chunk) for chunk in decoder.chunks(start))


def test_decodes_whole_file_to_48k_stereo(tmp_path):
    path = tmp_path / "tone.wav"
    write_tone(path, seconds=1.0)
    assert total_bytes(path) == pytest.approx(SECOND_BYTES, rel=0.03)


def test_chunks_are_whole_sample_frames_and_not_silent(tmp_path):
    path = tmp_path / "tone.wav"
    write_tone(path)
    with AudioDecoder(path) as decoder:
        chunks = list(decoder.chunks())
    assert all(len(chunk) % FRAME_BYTES == 0 for chunk in chunks)
    samples = np.frombuffer(b"".join(chunks), dtype=np.int16)
    assert np.abs(samples).max() > 10_000


def test_start_offset_drops_the_earlier_audio(tmp_path):
    path = tmp_path / "tone.wav"
    write_tone(path, seconds=1.0)
    assert total_bytes(path, start=0.5) == pytest.approx(SECOND_BYTES / 2, rel=0.05)


def test_start_past_the_end_gives_no_audio(tmp_path):
    path = tmp_path / "tone.wav"
    write_tone(path, seconds=1.0)
    assert total_bytes(path, start=5.0) == 0


def test_missing_file_raises_typed_error(tmp_path):
    with pytest.raises(MediaNotFoundError):
        AudioDecoder(tmp_path / "nope.wav")


def test_file_without_audio_raises_media_error(tmp_path):
    path = tmp_path / "still.gif"
    frames = [Image.new("RGB", (8, 8), (40 * i, 0, 0)) for i in range(3)]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=100)
    with pytest.raises(MediaError):
        AudioDecoder(path)


def test_garbage_file_raises_media_error(tmp_path):
    path = tmp_path / "junk.wav"
    path.write_bytes(b"this is not audio" * 20)
    with pytest.raises(MediaError):
        AudioDecoder(path)
