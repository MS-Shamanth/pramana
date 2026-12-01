"""check-replay compares the scene only over the steps both runs reached."""

from pramana.compare import compare_records


def scene(t, status="observed", p=0.9):
    return {"k": "s", "t": t, "facts": {"at_desk": {"v": "yes", "st": status, "p": p}}}


def test_a_final_step_only_the_replay_reached_is_not_a_difference():
    live = [scene(0.5), scene(1.0)]
    replay = [scene(0.5), scene(1.0), scene(1.5)]  # the recording stopped before this step ran
    report = {r.name: r for r in compare_records(live, replay)}["scene"]
    assert report.ok and report.compared == 2


def test_a_different_status_is_still_a_difference():
    report = {r.name: r for r in compare_records([scene(0.5)], [scene(0.5, "inferred")])}["scene"]
    assert not report.ok
    assert report.mismatches == ["0.5: at_desk yes/observed vs yes/inferred"]
