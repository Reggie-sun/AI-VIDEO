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
    monkeypatch.setattr(gate, "scan", lambda _: ([0, 500000, 1000000], [1], 1500))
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
