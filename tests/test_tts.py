"""ElevenLabs settings: the key comes from the environment or .env and is never reported."""

import pytest

from pramana import tts


def test_key_voice_and_model_from_dotenv(tmp_path, monkeypatch):
    for name in ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID", "ELEVENLABS_MODEL_ID"):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    env.write_text(
        '# comment\nELEVENLABS_API_KEY="sk_test_123"\nELEVENLABS_VOICE_ID=abc\n', "utf-8"
    )
    s = tts.settings(env)
    assert s == {"key": "sk_test_123", "voice": "abc", "model": tts.DEFAULT_MODEL}
    info = tts.info(env)
    assert info["provider"] == "elevenlabs" and "sk_test_123" not in str(info)
    monkeypatch.setenv("ELEVENLABS_API_KEY", "from_env")  # the environment wins
    assert tts.settings(env)["key"] == "from_env"


def test_without_a_key_nothing_is_sent(tmp_path, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    missing = tmp_path / "none.env"
    assert tts.info(missing)["provider"] == "browser"
    with pytest.raises(tts.TTSError, match="no ElevenLabs API key"):
        tts.synthesize("Nobody is speaking.", missing)
