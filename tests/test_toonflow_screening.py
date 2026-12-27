"""External review belongs to the named reviewer of these exact audiovisual bytes."""
import asyncio
from copy import deepcopy
import json

import pytest

from scripts import toonflow_production as production, toonflow_screening as gate
from scripts.toonflow_bridge import digest
from scripts.toonflow_media import checksum
from scripts.toonflow_session import BridgeError


@pytest.fixture
def setup(tmp_path, monkeypatch):
    video = tmp_path / "review.mp4"
    video.write_bytes(b"candidate")
    spec = dict(director="director", editor="editor", reviewers=["one", "two"], goal="One reveal")
    (tmp_path / "brief.json").write_text(json.dumps(spec))
    monkeypatch.setattr(gate, "scan", lambda _: ([0, 500000, 1000000], [1], 1500, []))
    sha = checksum(video)
    req = gate.request(video, sha, spec)
    reports = {}
    for name in spec["reviewers"]:
        rows = [dict(topic=t, start_ms=200, end_ms=900, finding="visible " + t,
                     verdict="pass", action=None, instruction=None)
                for t in [*gate.TOPICS, "cut-1"]]
        reports[name] = dict(request=digest(req), reviewer=name, viewing="full_av_1x", observations=rows)
    return video, sha, req, reports


def test_complete_review_still_cannot_sign_acceptance(setup):
    _, _, req, reports = setup
    result = gate.verdict(req, reports)
    assert result["decision"] == "READY_FOR_REVIEW"
    assert result["final_acceptance"] == "NOT_EVALUATED"


def test_cannot_pool_incomplete_senses_or_vote_away_veto(setup):
    _, _, req, reports = setup
    reports["one"]["viewing"] = "frames"
    reports["two"]["viewing"] = "audio"
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"
    reports["two"]["viewing"] = "full_av_1x"
    reports["one"]["observations"][-1].update(
        verdict="fail", action="recut", instruction="Keep both hands in one shot")
    result = gate.verdict(req, reports)
    assert result["decision"] == "REJECT"
    assert result["repairs"][0]["topic"] == "cut-1"


@pytest.mark.parametrize("problem", ["no_answer", "missing_cut", "missing_audio", "uncertain", "timeout"])
def test_no_silent_pass(setup, problem):
    _, _, req, reports = setup
    a = reports["one"]
    if problem == "no_answer":
        del reports["one"]
    elif problem == "timeout":
        a.update(viewing="unavailable", observations=[])
    elif problem == "uncertain":
        a["observations"][0]["verdict"] = "not_evaluated"
    else:
        for review in reports.values():
            review["observations"].pop(-1 if problem == "missing_cut" else -2)
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"


@pytest.mark.parametrize("edit", [dict(start_ms=True), dict(start_ms=-1), dict(end_ms=1600),
                                  dict(end_ms=500), dict(verdict="fail"), dict(finding=" "),
                                  dict(action="submit"), dict(topic="invented")])
def test_false_evidence_rejected(setup, edit):
    _, _, req, reports = setup
    reports["one"]["observations"][-1].update(edit)
    with pytest.raises(BridgeError):
        gate.verdict(req, reports)


def test_invalid_roster_stops_before_production(setup, monkeypatch):
    video, _, req, _ = setup
    root = video.parent
    (root / "brief.json").write_text(json.dumps(dict(req["brief"], reviewers=["director"])))
    monkeypatch.setattr(production, "produce", lambda *_: pytest.fail("provider work"))
    with pytest.raises(BridgeError, match="分开"):
        asyncio.run(production.produce_and_return(None, board=None, folder=root, production={}, screening=root))


def test_replay_same_bytes_never_erases_rejection(setup):
    video, sha, req, reports = setup
    root = video.parent
    screen = lambda: gate.screen(root, video, sha, publish=lambda: pytest.fail("sent"))
    with pytest.raises(BridgeError, match="停止回传"):
        screen()
    report = reports["one"]
    report["observations"][0].update(verdict="fail", instruction="reorder the reveal", action="recut")
    answers = root / sha / "answers"
    (answers / "one.json").write_text(json.dumps(report))
    with pytest.raises(BridgeError, match="停止回传"):
        screen()
    assert json.loads((root / sha / "decision.json").read_text())["decision"] == "REJECT"
    (answers / "one.json").unlink()
    renamed = root / "renamed.mp4"
    video.rename(renamed)
    assert gate.screen(root, renamed, sha)["decision"] == "REJECT"
    renamed.write_bytes(b"new-audio")
    assert gate.screen(root, renamed, checksum(renamed))["decision"] == "NOT_EVALUATED"


def test_wrong_version_or_reviewer(setup):
    video, sha, req, reports = setup
    for key in ("sha256", "timeline", "brief"):
        stale = deepcopy(req)
        stale[key] = dict(req["brief"], goal="different goal") if key == "brief" else "other"
        with pytest.raises(BridgeError):
            gate.verdict(stale, reports)
    reports["one"]["reviewer"] = "two"
    with pytest.raises(BridgeError):
        gate.verdict(req, reports)


def test_corrected_media_is_the_one_reviewed(setup):
    video, sha, req, reports = setup
    root = video.parent
    src = root / "source.mp4"
    src.write_bytes(b"original")
    packet = dict(source={"sha256": checksum(src)}, review={"sha256": sha}, change=None)
    (root / "review.json").write_text(json.dumps(packet))
    calls = []
    def publish():
        return production.finish_job(job=dict(source=str(src), folder=str(root), sha256=checksum(src)),
                                     screening=root, board=lambda **kw: calls.append(kw))
    with pytest.raises(BridgeError, match="停止回传"):
        publish()
    assert not calls
    for name, answer in reports.items():
        (root / sha / "answers" / (name + ".json")).write_text(json.dumps(answer))
    publish()
    assert len(calls) == 1
    video.write_bytes(b"different")
    with pytest.raises(BridgeError):
        publish()
    assert len(calls) == 1

def test_specialists_can_divide_work_but_need_one_integrated_reviewer(setup):
    _, _, req, reports = setup
    reports["one"]["observations"] = reports["one"]["observations"][:-1]
    reports["two"]["viewing"] = "frames"
    reports["two"]["observations"] = reports["two"]["observations"][-1:]
    assert gate.verdict(req, reports)["decision"] == "READY_FOR_REVIEW"
    reports["one"]["viewing"] = "partial"
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"


def test_separate_browser_reopens_exact_votes(setup):
    video, sha, req, reports = setup
    root = video.parent
    gate.screen(root, video, sha)
    folder = root / sha
    for name, answer in reports.items():
        (folder / "answers" / (name + ".json")).write_text(json.dumps(answer))
    with pytest.raises(BridgeError):
        gate.verify_for_board(root, sha)
    gate.screen(root, video, sha)
    gate.verify_for_board(root, sha)
    reports["one"]["observations"][0]["finding"] = "different"
    (folder / "answers" / "one.json").write_text(json.dumps(reports["one"]))
    with pytest.raises(BridgeError):
        gate.verify_for_board(root, sha)


def test_malformed_or_duplicate_report_cannot_replace_review(setup):
    video, sha, req, reports = setup
    root = video.parent
    gate.screen(root, video, sha)
    (root / sha / "answers" / "one.json").write_text('{"viewing":"partial","viewing":"full_av_1x"}')
    with pytest.raises(BridgeError, match="重复"):
        gate.screen(root, video, sha)


def test_black_interval_uses_pts_and_keeps_edge_fades_reviewable():
    import numpy as np

    frames = np.array([[120]*100, [16]*98+[70]*2, [0]*100, [17]*100, [0]*100])
    times = [0, 33333, 66000, 245000, 800000]
    windows = gate.visual_checks(times, frames, [0, 20, 16, 17, 17], 1000)
    assert [(w["topic"], w["start_ms"], w["end_ms"]) for w in windows] == [
        ("black-1", 33, 245), ("black-4", 800, 1000)]
    assert gate.visual_checks([0, 50000], frames[1:3], [0, 0], 199) == []


def test_dark_hold_is_not_reported_twice():
    import numpy as np

    still = np.full((8, 10), 50)
    times = [i * 100000 for i in range(8)]
    assert [w["topic"] for w in gate.visual_checks(times, still, [0]*8, 800)] == ["hold-0"]
    assert [w["topic"] for w in gate.visual_checks(times, still*0, [0]*8, 800)] == ["black-0"]


def reviewed(setup, basis="motion"):
    video, sha, req, reports = setup
    req["checks"] = [dict(topic="check-step", start_ms=300, end_ms=750,
                          question="是否能看见落脚", basis=basis)]
    for a in reports.values():
        a["request"] = digest(req)
    return req, reports, dict(topic="check-step", start_ms=300, end_ms=750,
        verdict="pass", finding="撤脚落回站台后才接住帽子", action=None, instruction=None)


def test_timed_check_cannot_be_cleared_with_stills_or_wrong_time(setup):
    req, reports, observation = reviewed(setup)
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"
    reports["one"]["viewing"] = "frames"
    reports["one"]["observations"].append(observation)
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"
    reports["two"]["observations"].append(dict(observation, start_ms=301))
    with pytest.raises(BridgeError, match="完整"):
        gate.verdict(req, reports)
    reports["two"]["observations"][-1] = observation
    assert gate.verdict(req, reports)["decision"] == "READY_FOR_REVIEW"
    objection = dict(observation, verdict="fail", finding="脚始终在画外", action="pickup",
                     instruction="拍到门槛、鞋底和落点")
    reports["one"]["observations"][-1] = objection
    assert gate.verdict(req, reports)["decision"] == "REJECT"


def test_audio_check_requires_listening(setup):
    req, reports, row = reviewed(setup, basis="audio")
    reports["one"].update(viewing="frames", observations=[row])
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"
    reports["one"]["viewing"] = "audio"
    assert gate.verdict(req, reports)["decision"] == "READY_FOR_REVIEW"


@pytest.mark.parametrize("bad", [{"end_ms": 1570}, {"basis": "other"}, {"start_ms": False},
                                 {"id": "../escape"}, {"question": " "}])
def test_bad_brief_window_before_review(setup, bad):
    video, sha, req, _ = setup
    root = video.parent
    window = dict(id="step", start_ms=120, end_ms=560, question="是否落地", basis="motion")
    (root/"brief.json").write_text(json.dumps(dict(req["brief"], checks=[window | bad])))
    with pytest.raises(BridgeError):
        gate.screen(root, video, sha)


@pytest.mark.parametrize("rejected", [True, False])
def test_v1_replay_must_not_erase_veto_or_reuse_approval(setup, rejected):
    video, sha, req, _ = setup
    root = video.parent
    folder = root/sha
    folder.mkdir()
    prev = dict(req, schema="toonflow-screening/1")
    del prev["checks"]
    old = json.dumps(prev)
    (folder/"request.json").write_text(old)
    state = dict(decision="REJECT" if rejected else "READY_FOR_REVIEW", request=digest(prev))
    (folder/"decision.json").write_text(json.dumps(state))
    if rejected:
        (folder/"rejected.json").write_text(json.dumps(state))
    with pytest.raises(BridgeError):
        gate.verify_for_board(root, sha)
    result = gate.screen(root, video, sha)
    assert result["decision"] == ("REJECT" if rejected else "NOT_EVALUATED")
    assert (folder/"request.json").read_text() == old
    assert (folder/"v2"/"request.json").exists() == (not rejected)
    with pytest.raises(BridgeError):
        gate.screen(root, video, sha, publish=lambda: pytest.fail("sent"))

@pytest.mark.parametrize("index", [1, 3, 19])
def test_abrupt_edge_requires_review_not_an_automatic_veto(index):
    import numpy as np

    frames = np.full((20, 50), 98)
    times = [i * 41667 for i in range(20)]
    differences = [1] * 20
    differences[index] = 35
    only, = gate.visual_checks(times, frames, differences, 833)
    assert only["topic"] == f"flash-{index}"
    assert 0 <= only["start_ms"] < only["end_ms"] <= 833
    differences[index-1] = 25
    assert not gate.visual_checks(times, frames, differences, 833)


def action_plan(setup):
    from tests.test_director_preflight import action_case
    from scripts.director_preflight import inspect_draft

    video, sha, req, reports = setup
    root = video.parent
    data, raw, path, _ = action_case(root)
    result = inspect_draft(data, action_board=path, draft_bytes=raw)
    report = root / "rehearsal.json"
    report.write_text(json.dumps(result))
    binding = {"rehearsal_sha256": checksum(report), "video_sha256": sha,
               "windows": {"turn": [320, 900]}}
    (root / "brief.json").write_text(json.dumps(dict(req["brief"], action_plan=binding)))
    req = gate.request(video, sha, gate.brief(root))
    for answer in reports.values():
        answer["request"] = digest(req)
    return req, reports


def test_action_plan_carries_cast_and_events_through_board(setup):
    video, sha, _, _ = setup
    root = video.parent
    req, reports = action_plan(setup)
    w, = req["checks"]
    assert w["topic"] == "check-turn" and w["actors"] == ["host"] and w["basis"] == "motion"
    assert gate.verdict(req, reports)["decision"] == "NOT_EVALUATED"
    reports["one"]["observations"].append(dict(topic="check-turn", start_ms=0, end_ms=1500,
        finding="手触及门后撤离", action=None, instruction=None, verdict="pass",
        events_ms={"contact": 320, "release": 899}))
    gate.screen(root, video, sha)
    for name, a in reports.items():
        (root / sha / "answers" / (name + ".json")).write_text(json.dumps(a))
    assert gate.screen(root, video, sha)["decision"] == "READY_FOR_REVIEW"
    gate.verify_for_board(root, sha)
    (root / "rehearsal.json").write_text("{}")
    with pytest.raises(BridgeError, match="排演已变化"):
        gate.verify_for_board(root, sha)


@pytest.mark.parametrize("stamp", [None, {}, {"contact": 400}, {"contact": 555, "release": 555},
    {"contact": 590, "release": 340}, {"contact": 319, "release": 520},
    {"contact": 500, "release": 900}, {"contact": True, "release": 599}])
def test_whole_film_answer_cannot_hide_missing_or_reversed_action(setup, stamp):
    req, reports = action_plan(setup)
    row = dict(topic="check-turn", start_ms=0, end_ms=1500, finding="完整",
               action=None, instruction=None, verdict="pass")
    if stamp is not None:
        row["events_ms"] = stamp
    reports["one"]["observations"].append(row)
    with pytest.raises(BridgeError):
        gate.verdict(req, reports)


@pytest.mark.parametrize("change", ["missing", "other_media", "collide", "gap"])
def test_handoff_cannot_drop_action_or_change_media(setup, change):
    video, sha, _, _ = setup
    root = video.parent
    req, _ = action_plan(setup)
    spec = gate.read(root / "brief.json")
    plan = spec["action_plan"]
    if change == "missing":
        plan["windows"] = {}
    elif change == "other_media":
        plan["video_sha256"] = "a"*64
    elif change == "collide":
        spec["checks"] = [dict(id="turn", start_ms=1, end_ms=300, basis="audio", question="another")]
    else:
        path = root / "rehearsal.json"
        path.write_text(json.dumps(dict(gate.read(path), design_gaps=["turn"])))
        plan["rehearsal_sha256"] = checksum(path)
    (root / "brief.json").write_text(json.dumps(spec))
    with pytest.raises(BridgeError):
        gate.screen(root, video, sha)
