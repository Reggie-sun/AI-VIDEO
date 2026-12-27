"""Offline delivery and recovery boundaries. No browser, network, provider or credentials."""
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import numpy as np
import pytest

from scripts import toonflow_delivery as delivery
from scripts import toonflow_media as media
from scripts import toonflow_production as production
from scripts.toonflow_session import PageClient, BridgeError


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def test_local_repair_preserves_samples_outside_window():
    rate = 48000
    arr = np.zeros((4*rate, 2), dtype="<f4")
    for t in (1.92, 2.04):
        arr[round(rate*t):round(rate*t)+100:2] = .25
    fx = np.zeros((rate, 2), dtype="<f4")
    fx[:100:2] = .4
    assert len(media.impacts(arr, rate, 1.75, 2.58)) == 2
    changed = media.patch(arr, rate, 2., .3, fx, 0., .5)
    assert media.impacts(changed, rate, 1.75, 2.58)[0]["time"] == 2
    assert len(media.impacts(changed, rate, 1.75, 2.58)) == 1
    assert np.array_equal(arr[:84000], changed[:84000])
    assert np.array_equal(arr[123840:], changed[123840:])
    assert media.impacts(arr, rate, 1.75, 2.58)[0]["time"] == 1.92


@pytest.mark.parametrize("cue,bed,offset,gain", [(0, 1, 0, .3), (2, 2, 0, .3),
    (2, .5, .9, .3), (2, .5, 0, float("nan")), (2, .5, 0, 2)])
def test_invalid_edit_stops(cue, bed, offset, gain):
    with pytest.raises(BridgeError):
        media.patch(np.zeros((192000, 2)), 48000, cue, bed, np.zeros((48000, 2)), offset, gain)


def test_clip_retrieval_never_resubmits_or_overwrites(tmp_path):
    received = []
    data = b"video data"
    profile = Obj(node_id="node", project_id="project")
    class Transport:
        def verify_account(self, **kw):
            assert kw["profile"] is profile

        def read_operation(self, **kw):
            return dict(operationRef=kw["submit_id"], state="succeeded", submissionOutcome="accepted",
                        resources=[dict(sourceProjectId="project", resourceId="resource")])

        def read_node(self, **kw):
            return {"node": dict(nodeId="node", projectId="project", status="success",
                                 currentResourceId="resource")}

        def download_resource(self, **kwargs):
            received.append(kwargs["resource_id"])
            kwargs["sink"].write(data)
            return len(data), sha(data)

    dest = tmp_path / "source.mp4"
    opts = dict(profile=profile, submit_id="old", resource_id="resource", expected=sha(data),
                destination=dest, transport=Transport())
    with pytest.raises(BridgeError):
        production.restore_jimeng(**dict(opts, resource_id="wrong"))
    assert production.restore_jimeng(**opts) == dest
    assert production.restore_jimeng(**opts) == dest
    dest.write_bytes(b"user version")
    with pytest.raises(BridgeError):
        production.restore_jimeng(**opts)
    assert dest.read_bytes() == b"user version" and received == ["resource"]


def test_review_stage_is_exclusive_and_no_follow(tmp_path):
    src = tmp_path / "test.mp4"
    src.write_bytes(b"frame")
    node = "1" * 36
    h = media.checksum(src)
    delivery.stage_media(tmp_path, node, src, h)
    delivery.stage_media(tmp_path, node, src, h)
    staged = tmp_path / "assets" / node / (h + ".mp4")
    staged.write_bytes(b"manual")
    with pytest.raises(BridgeError):
        delivery.stage_media(tmp_path, node, src, h)
    assert staged.read_bytes() == b"manual"
    (tmp_path / "assets" / ("2"*36)).symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError):
        delivery.stage_media(tmp_path, "2"*36, src, h)
    with pytest.raises(BridgeError):
        delivery.stage_media(tmp_path, "../work", src, h)


def test_wrong_target_and_old_nodes_never_set_video():
    client = PageClient(None, lambda: "page", "work")
    with pytest.raises(BridgeError):
        client.new_review("work.json")
    with pytest.raises(BridgeError):
        client.add_review_node("work.json", "other", 10, video=True)
    with pytest.raises(BridgeError):
        client.initialize_video("work.json", "old", "0"*64)


def test_unknown_add_never_reconciled_from_label():
    bridge = Obj(client=None)
    with pytest.raises(BridgeError, match="未确认新增"):
        delivery.reconcile(bridge, {"canvas": "AI候选-审片-abc.json", "phase": "adding", "nodes": []})


def test_wrong_packet_or_picture_stops_before_canvas(tmp_path, monkeypatch):
    src = tmp_path/"review.mp4"
    src.write_bytes(b"media")
    row = dict(sha256=media.checksum(src), tool="video-analysis.video_analyze",
               final_acceptance="NOT_EVALUATED", picture="original")
    doc = tmp_path/"review.json"
    doc.write_text(json.dumps({"schema":"toonflow-review/1","source":row,"review":row,"change":None}))
    monkeypatch.setattr(delivery, "picture", lambda p: "wrong")
    with pytest.raises(BridgeError, match="版本变化"):
        delivery.review_inputs(tmp_path, "0"*64, src)
    with pytest.raises(BridgeError, match="画面版本"):
        delivery.review_inputs(tmp_path, media.checksum(doc), src)


@pytest.mark.parametrize("state", ["outcome_unknown", "interrupted", "submit_intent"])
def test_an_unrelated_unknown_blocks_all_new_submissions(state):
    entry = Obj(status=Obj(value=state), video_generation_state=Obj(phase=Obj(value=state)))
    service = Obj(_load=lambda: Obj(manifest=Obj(attempts=[entry])))
    with pytest.raises(BridgeError):
        production.ensure_known(service)


def test_fail_closed_on_incomplete_review():
    class Fake:
        def position(self):
            return Obj(next_action="validate", attempt_id="a")

        async def evaluate(self, **kw):
            return Obj(all_required_observed_pass=False)

        def execute(self, **kw):
            pytest.fail("a failed review must not activate")
    with pytest.raises(BridgeError, match="逐镜"):
        asyncio.run(production.produce(Fake(), session=None, adjudicate=None,
            limits_for=None, submission_for=None, render_options=None, guard=lambda _: True,
            max_submissions=1))


def test_no_blind_resubmission():
    pending = Obj(next_action="submit", attempt_id="a")
    calls = []
    service = Obj(position=lambda: pending, _load=lambda: Obj(manifest=Obj(attempts=[])),
                  execute=lambda **kwargs: calls.append(kwargs["action"]))
    with pytest.raises(BridgeError, match="重复提交"):
        asyncio.run(production.produce(service, session=None, adjudicate=None,
            limits_for=None, submission_for=lambda _: {}, render_options=None,
            guard=lambda _: True, max_submissions=2))
    assert calls == ["submit"]


def test_good_original_does_not_get_another_hit(tmp_path, monkeypatch):
    path = tmp_path / "source.mp4"
    path.write_bytes(b"unchanged")
    h = media.checksum(path)
    monkeypatch.setattr(media, "analyze", lambda *args: {"sha256": h, "one_attack_near_cue": True})
    packet = media.prepare(path, h, tmp_path / "packet", 7.25, {"gain": .25})
    assert packet["change"] is None
    assert (tmp_path / "packet/review.mp4").read_bytes() == path.read_bytes()


def test_user_stops_worker_after_reservation_before_submit():
    pos = Obj(next_action="submit", attempt_id="one")
    service = Obj(position=lambda: pos, _load=lambda: Obj(manifest=Obj(attempts=[])))
    guard = iter((True, False))
    with pytest.raises(BridgeError, match="输入已变化"):
        asyncio.run(production.produce(service, session=None, adjudicate=None, limits_for=None,
            submission_for=lambda _: {}, render_options=None, guard=lambda _: next(guard),
            max_submissions=1))


def test_explicit_repair_bound_to_failed_shot():
    pos = Obj(next_action="stop", attempt_id="bad", shot_id="s1")
    service = Obj(position=lambda: pos, _load=lambda: Obj(manifest=Obj(attempts=[])))
    opts = dict(session=None, adjudicate=None, limits_for=lambda p: "bounded",
                submission_for=None, render_options=None, guard=lambda _: True, max_submissions=1,
                max_steps=1, repair=dict(predecessor="bad", shot="other", interventions=("motion",)))
    with pytest.raises(BridgeError):
        asyncio.run(production.produce(service, **opts))
    opts["repair"]["shot"] = "s1"
    repairs = []
    def start(**args):
        repairs.append(args)
        return Obj(next_action="submit", attempt_id="successor")
    service.start_repair = start
    with pytest.raises(TimeoutError):
        asyncio.run(production.produce(service, **opts))
    assert repairs == [{"limits": "bounded", "interventions": ("motion",)}]


def test_finish_replays_review_without_calling_models(tmp_path, monkeypatch):
    src = tmp_path / "mov.mp4"
    src.write_bytes(b"exact")
    h = media.checksum(src)
    folder = tmp_path / "existing"
    folder.mkdir()
    (folder / "review.mp4").write_bytes(src.read_bytes())
    manifest = folder / "review.json"
    manifest.write_text(json.dumps(dict(source={"sha256": h}, review={"sha256": h}, change=None)))
    job = dict(source=str(src), folder=str(folder), sha256=h)
    monkeypatch.setattr(production, "prepare", lambda *a, **kw: pytest.fail("must not rerun"))
    def screened(root, path, expected, timeline, *, publish):
        assert root == tmp_path and path == folder / "review.mp4" and expected == h
        return publish()
    monkeypatch.setattr(production, "screen", screened)
    response = production.finish_job(job=job, board=lambda **kwargs: kwargs, screening=tmp_path)
    assert response["packet_sha256"] == media.checksum(manifest)
    assert response["source"] == src
    with pytest.raises(BridgeError):
        production.finish_job(screening=tmp_path, job=job | {"run": True}, board=None)
    with pytest.raises(BridgeError):
        production.finish_job(screening=tmp_path, job=job | {"cue": 5.0}, board=None)


def test_readback_of_user_replaced_video_is_rejected(tmp_path, monkeypatch):
    nid = "1" * 36
    review = {"count": 2, "canvas": "clip.json", "nodes": [
        {"kind": "review", "id": nid, "label": "review", "hash": "b"*64},
        {"kind": "note", "id": "note", "label": "notes", "hash": "c"*64}]}
    monkeypatch.setattr(delivery, "candidates", lambda *args: review["nodes"])
    monkeypatch.setattr(delivery, "details", lambda *args: [
        dict(id=nid, label="review", type="remote-videoNode",
             outputs={"video": {"value": {"url":"assets/user.mp4", "mimeType":"video/mp4"}}}),
        dict(id="note", label="notes")])
    with pytest.raises(BridgeError, match="视频回读"):
        delivery.verify_nodes(Obj(client=None, workspace=tmp_path), review)


def test_publication_does_not_proceed_during_takeover(tmp_path):
    args = Obj(unit="shot1", key="v1")
    with pytest.raises(BridgeError, match="接管"):
        delivery.review_board(Obj(state={"held": {"shot1": True}}), args)


def test_replay_missing_output_never_writes(tmp_path):
    src = tmp_path / "video.mp4"
    src.write_bytes(b"ok")
    folder = tmp_path / "job"
    folder.mkdir()
    with pytest.raises(BridgeError, match="未完整落盘"):
        production.return_review(screening=tmp_path, source=src, expected=media.checksum(src), folder=folder,
                                 board=lambda **kwargs: pytest.fail())
