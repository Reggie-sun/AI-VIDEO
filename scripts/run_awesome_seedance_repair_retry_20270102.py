"""Create a second fresh canonical repair root after KNOWN_NO_EFFECT."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from ai_video.production._state_commit_contracts import PreparedArtifact
from ai_video.production._dependency_authoring import build_authoring_dependency_projection
from ai_video.production._state_commit_common import prepare_dependency_graph_transition
from ai_video.production.dependency import build_dependency_graph, desired_fingerprints, resolve_dependency_state
from ai_video.production.project import load_production_project
from ai_video.production.state_commit import ProductionStateCommitter

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "runs/awesome-seedance-repair-20270102"
NEW_ROOT = ROOT / "runs/awesome-seedance-repair-20270102b"


def build() -> dict[str, str]:
    if NEW_ROOT.exists():
        raise RuntimeError(f"fresh retry root already exists: {NEW_ROOT}")
    source = load_production_project(SOURCE_ROOT / "project.yaml")
    source_qa = source.qa_policy
    NEW_ROOT.mkdir(parents=True)
    (NEW_ROOT / "state").mkdir()
    paths = {
        source.project.artifacts.brief.path,
        source.project.artifacts.story.path,
        source.project.artifacts.storyboard.path,
        *(item.path for item in source.project.artifacts.characters),
        *(item.path for item in source.project.artifacts.scenes),
        *(item.path for item in source.project.artifacts.shots),
        *(asset.artifact_path for asset in source.registry.assets),
    }
    for reference in source.project.source_provenance:
        if reference.reference.startswith("evidence/authoring-input/"):
            paths.add(Path(reference.reference))
    artifacts = []
    for path in sorted(paths, key=lambda item: item.as_posix()):
        payload = (SOURCE_ROOT / path).read_bytes()
        artifacts.append(PreparedArtifact(path, payload, hashlib.sha256(payload).hexdigest()))
    committer = ProductionStateCommitter(NEW_ROOT)
    committer.bootstrap_initial_state(
        attempt_id="awesome-seedance-repair-retry-bootstrap-20270102",
        project=source.project,
        registry=source.registry,
        artifacts=tuple(artifacts),
    )
    loaded = load_production_project(NEW_ROOT / "project.yaml")
    projection = build_authoring_dependency_projection(loaded)
    graph = build_dependency_graph(projection.nodes, projection.edges)
    states = resolve_dependency_state(graph, ()).states
    transition = prepare_dependency_graph_transition(
        expected_manifest_revision=1,
        base_dependency_graph=None,
        candidate_graph=graph,
        candidate_dependency_states=states,
        expected_desired_fingerprints=desired_fingerprints(graph),
    )
    committer.bootstrap_dependency_graph(
        attempt_id="awesome-seedance-repair-retry-graph-20270102",
        graph=graph,
        transition=transition,
        expected_desired_fingerprints=desired_fingerprints(graph),
    )
    loaded = load_production_project(NEW_ROOT / "project.yaml")
    if source_qa is None:
        raise RuntimeError("repaired QA policy is missing")
    committer.activate_qa_policy(
        source_qa,
        attempt_id="awesome-seedance-repair-retry-qa-20270102",
        expected_manifest_revision=loaded.manifest.manifest_revision,
    )
    package_source = SOURCE_ROOT / "creative/awesome-seedance-package"
    shutil.copytree(package_source, NEW_ROOT / "creative/awesome-seedance-package")
    evidence = NEW_ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    shutil.copy2(SOURCE_ROOT / "evidence/repair-preview-approval.json", evidence / "repair-preview-approval.json")
    return {"root": str(NEW_ROOT), "shot_hash": loaded.shots[0].content_hash}


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
