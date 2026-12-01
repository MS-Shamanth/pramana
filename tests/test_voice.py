"""Spoken questions: listening keeps only what the pipeline heard, and silence is not a question."""

import numpy as np

from pramana.voice import MAX_S, SAMPLE_RATE, VoiceInput, holds_speech, level_dbfs, normalised

RNG = np.random.default_rng(0)


def tone(seconds: float, amplitude: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return (amplitude * 32767 * np.sin(2 * np.pi * 220 * t)).astype(np.int16)


def room(seconds: float, dbfs: float = -70.0) -> np.ndarray:
    """Background noise at about the raw microphone array's quiet-room level."""
    scale = 32768 * 10 ** (dbfs / 20)
    return (RNG.standard_normal(int(seconds * SAMPLE_RATE)) * scale).astype(np.int16)


def question(amplitude: float = 0.3) -> np.ndarray:
    return np.concatenate([room(1.0), room(1.5) + tone(1.5, amplitude), room(0.5)])


def test_level_finds_the_loudest_part():
    quiet = np.zeros(SAMPLE_RATE * 2, dtype=np.int16)
    assert level_dbfs(quiet) < -150
    assert -14 < level_dbfs(np.concatenate([quiet, tone(0.6)])) < -10  # 0.3 sine: -13.5 dBFS


def test_speech_must_stand_out_from_the_clips_own_background():
    assert holds_speech(question())
    assert holds_speech(question(amplitude=0.003))  # quiet speech, 30 dB above a quiet room
    assert not holds_speech(room(3.0))  # the room alone
    assert not holds_speech(tone(3.0))  # a steady sound with no change
    assert not holds_speech(np.zeros(SAMPLE_RATE * 3, dtype=np.int16))  # a muted microphone
    assert not holds_speech(question()[: SAMPLE_RATE // 4])  # too short


def test_quiet_speech_is_scaled_up_for_whisper():
    x = normalised(question(amplitude=0.01))
    assert 0.4 < np.percentile(np.abs(x), 99.9) <= 0.55
    loud = normalised(question(amplitude=0.9))
    assert np.abs(loud).max() <= 1.0


def test_only_audio_fed_while_listening_is_kept_and_capped():
    voice = VoiceInput(device="cpu")
    voice.feed(tone(1.0))  # before listening: ignored
    voice.start()
    for _ in range(30):
        voice.feed(tone(0.5))
    audio, _ = voice.stop()
    assert len(audio) == MAX_S * SAMPLE_RATE  # 12 s kept of 15 s fed
    assert not voice.listening
    voice.feed(tone(1.0))  # after stopping: ignored
    assert len(voice.stop()[0]) == 0


def test_silence_and_noise_words_are_not_questions(monkeypatch):
    voice = VoiceInput(device="cpu")
    monkeypatch.setattr(voice, "load", lambda: True)
    monkeypatch.setattr(voice, "_generate", lambda x: "Thank you.")
    assert voice.transcribe(room(3.0)) == ""  # nothing said: Whisper is not even asked
    assert voice.transcribe(question()) == ""  # Whisper's usual words for noise
    monkeypatch.setattr(voice, "_generate", lambda x: "Can you see me?")
    assert voice.transcribe(question()) == "Can you see me?"
