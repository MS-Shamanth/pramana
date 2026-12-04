import numpy as np
from conftest import still_samples, walking_samples

from pramana.config import MotionConfig
from pramana.perception.motion import MotionPerception, motion_features
from pramana.perception.windows import AudioWindower, MotionWindower


def test_audio_windows_end_on_grid_regardless_of_chunk_size():
    signal = np.arange(100_000, dtype=np.int64).astype(np.int16)
    results = {}
    for chunk in (160, 800, 1000, 7919):
        w = AudioWindower(window=32000, hop=8000)
        ends = []
        for start in range(0, len(signal), chunk):
            for end, window in w.push(start, signal[start : start + chunk]):
                assert len(window) == 32000
                assert np.array_equal(window, signal[end - 32000 : end])
                ends.append(end)
        results[chunk] = ends
    assert results[160] == [32000, 40000, 48000, 56000, 64000, 72000, 80000, 88000, 96000]
    assert all(ends == results[160] for ends in results.values())


def test_audio_window_never_spans_a_gap():
    w = AudioWindower(window=32000, hop=8000)
    ends = []
    for start in range(0, 40000, 800):
        ends += [e for e, _ in w.push(start, np.ones(800, np.int16))]
    # samples 40000-60000 are missing (dropout); the next window must start after the gap
    for start in range(60000, 100000, 800):
        ends += [e for e, _ in w.push(start, np.ones(800, np.int16))]
    assert 32000 in ends and 40000 in ends
    assert not any(40000 < e < 92000 for e in ends)
    assert 96000 in ends


def test_motion_windows_and_gap():
    w = MotionWindower(window_s=2.0, hop_s=0.5, min_samples=60)
    samples = still_samples(0.0, 5.0) + still_samples(20.0, 5.0, seq0=1000)
    ends = []
    for s in samples:
        ends += [end for end, _ in w.push(s)]
    assert ends[:3] == [2.0, 2.5, 3.0]
    assert 10.0 not in ends  # no windows inside the 15-second gap
    assert any(end > 21.5 for end in ends)


def test_walking_is_rhythmic_and_still_is_still():
    walking = motion_features(walking_samples(0.0, 2.0))
    assert walking["movement"] == "walking"
    assert 1.4 <= walking["step_hz"] <= 2.2
    still = motion_features(still_samples(0.0, 2.0, flat=False))
    assert still["movement"] == "still"
    assert still["tilt_deg"] > 80  # upright in a pocket


def test_phone_on_table_is_not_carried():
    cfg = MotionConfig(carried_history_s=10.0)
    perception = MotionPerception(cfg)
    flags = [
        r["carried"] for s in still_samples(0.0, 15.0, flat=True) for r in perception.process(s)
    ]
    assert flags[0] is None and flags[-1] is False
    perception.reset()
    walk = walking_samples(0.0, 15.0)
    flags = [r["carried"] for s in walk for r in perception.process(s)]
    assert flags[-1] is True


def test_phone_on_the_table_while_typing_is_not_carried():
    """Typing on the same table shakes a flat phone a little (s2, s3); it still lies there."""
    from pramana.types import MotionSample

    rng = np.random.default_rng(5)
    shaken = []
    for k in range(int(15 * 60)):
        t = k / 60.0
        lin = tuple(float(x) for x in rng.normal(0, 0.12, 3))  # std of |lin| about 0.08
        shaken.append(MotionSample(k, t, t + 0.05, t, (lin[0], lin[1], 9.81 + lin[2]), lin,
                                   tuple(float(x) for x in rng.normal(0, 0.3, 3))))  # fmt: skip
    perception = MotionPerception(MotionConfig())
    flags = [r["carried"] for s in shaken for r in perception.process(s)]
    assert flags[-1] is False
    # the same stillness held upright, as in a trouser pocket, is carried
    perception.reset()
    upright = [r["carried"] for s in still_samples(0.0, 15.0, flat=False)
               for r in perception.process(s)]  # fmt: skip
    assert upright[-1] is True
