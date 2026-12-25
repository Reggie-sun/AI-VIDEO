"""Pure active Shot projection checks for historical project evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production.dependency import (
    _shot_projection_fingerprints,
    build_dependency_graph,
    desired_fingerprints,
)
from ai_video.production.models import (
    DependencyGraphSnapshot,
    DependencyGraphSnapshotPointer,
    DependencyLifecycle,
    DependencyNode,
    DependencyNodeKind,
    DependencyNodeState,
    DependencySemanticRole,
    FingerprintContribution,
    LoadedProductionProject,
    ProjectDependencyEvidence,
    RenderDependencyEvidence,
    Shot,
    StateCommitStatus,
    VersionedArtifact,
)


def _invalid(message: str) -> AiVideoError:
    return AiVideoError(
        code=ErrorCode.PRODUCTION_PROJECT_INVALID,
        user_message=message,
        retryable=False,
    )


def verify_retired_render_unit(bundle, graph, load_graph, load_render_state) -> None:
    """Bind retained history to its committed origin graph, not a row count."""
    kinds = {DependencyNodeKind.COMPOSITION_SPEC, DependencyNodeKind.RESOLVED_TIMELINE,
        DependencyNodeKind.RENDERER_SOURCE, DependencyNodeKind.RENDER}
    active_ids = {node.node_id for node in graph.nodes}
    states = tuple(state for state in bundle.manifest.dependency_states
        if state.node_id not in active_ids
        and state.lifecycle is DependencyLifecycle.SUPERSEDED
        and isinstance(state.applied_evidence, RenderDependencyEvidence)
        and state.applied_evidence.pointer == bundle.manifest.active_render_state)
    if any(node.kind in kinds for node in graph.nodes) or len(states) != 4:
        raise _invalid("Active render evidence must match the Manifest-selected render state.")
    revisions = {state.graph_revision_id for state in states}
    if len(states) != 4 or len(revisions) != 1:
        raise _invalid("Retired render history must preserve one complete origin unit.")
    origin_revision = next(iter(revisions))
    selected = load_render_state(bundle, bundle.manifest.active_render_state)
    pointers = {
        attempt.candidate_dependency_graph for attempt in bundle.manifest.attempts
        if attempt.status is StateCommitStatus.SUCCEEDED
        and attempt.operation == "render_state"
        and attempt.attempt_id == selected.attempt_id
        and attempt.candidate_render_state == bundle.manifest.active_render_state
        and attempt.candidate_project == selected.project
        and attempt.candidate_registry == selected.registry
        and attempt.renderer_selection is not None
        and attempt.renderer_selection.timeline_fingerprint == selected.timeline_fingerprint
        and attempt.candidate_dependency_graph is not None
        and attempt.candidate_dependency_graph.revision_id == origin_revision
    }
    if len(pointers) != 1:
        raise _invalid("Retired render history has no exact committed origin graph.")
    origin = load_graph(bundle.root, next(iter(pointers)))
    nodes = tuple(node for node in origin.nodes if node.kind in kinds)
    if len(nodes) != 4 or {node.kind for node in nodes} != kinds:
        raise _invalid("Retired origin graph does not contain one complete render unit.")
    by_id = {node.node_id: node for node in nodes}
    if {state.node_id for state in states} != set(by_id):
        raise _invalid("Retired render history node identities differ from the origin graph.")
    desired = desired_fingerprints(origin)
    for state in states:
        node, evidence = by_id[state.node_id], state.applied_evidence
        if (not isinstance(evidence, RenderDependencyEvidence)
                or evidence.pointer != bundle.manifest.active_render_state
                or evidence.artifact_id != node.artifact_id
                or evidence.artifact_fingerprint != desired[node.node_id]
                or state.applied_fingerprint != desired[node.node_id]
                or state.desired_fingerprint != desired[node.node_id]):
            raise _invalid("Retired render history does not match its origin evidence.")


def matching_evidence_artifacts(
    artifacts: tuple[VersionedArtifact, ...], artifact_id: str
) -> tuple[VersionedArtifact, ...]:
    """Return exact artifact/Shot identity matches from reopened project bytes."""

    return tuple(
        artifact
        for artifact in artifacts
        if artifact.artifact_id == artifact_id
        or (isinstance(artifact, Shot) and artifact.shot_id == artifact_id)
    )


def historical_origin_graph_pointer(
    bundle: LoadedProductionProject,
    evidence: ProjectDependencyEvidence,
) -> DependencyGraphSnapshotPointer | None:
    """Select the unique durable graph provenance for historical evidence."""

    if evidence.pointer.revision >= bundle.manifest.active_project.revision:
        return None
    attempts = tuple(
        attempt
        for attempt in bundle.manifest.attempts
        if attempt.status is StateCommitStatus.SUCCEEDED
        and attempt.base_project == evidence.pointer
        and attempt.candidate_project is not None
        and attempt.candidate_project.revision > evidence.pointer.revision
        and attempt.base_dependency_graph is not None
        and attempt.candidate_dependency_graph is not None
    )
    if len(attempts) != 1:
        raise _invalid("Historical Shot dependency evidence provenance is invalid.")
    return attempts[0].base_dependency_graph


def verify_active_shot_projection_evidence(
    bundle: LoadedProductionProject,
    evidence: ProjectDependencyEvidence,
    node: DependencyNode,
    graph: DependencyGraphSnapshot | None,
    state: DependencyNodeState | None,
    origin: Shot,
    origin_graph: DependencyGraphSnapshot | None,
) -> None:
    """Verify exact historical applied identity against one active Shot node."""

    if node.semantic_role not in SHOT_PROJECTION_ROLES:
        raise _invalid("Shot dependency evidence semantic role is invalid.")
    if graph is None or state is None or origin_graph is None:
        raise _invalid("Active Shot dependency evidence requires graph state.")
    active_nodes = tuple(item for item in graph.nodes if item.node_id == node.node_id)
    active_desired = desired_fingerprints(graph)
    if (
        len(active_nodes) != 1
        or active_nodes[0] != node
        or state.node_id != node.node_id
        or state.graph_revision_id != graph.revision_id
        or state.desired_fingerprint != active_desired[node.node_id]
        or state.applied_evidence != evidence
        or state.applied_fingerprint != evidence.artifact_fingerprint
    ):
        raise _invalid("Shot dependency evidence state binding is invalid.")

    current_matches = tuple(
        current
        for current in bundle.shots
        if current.artifact_id == evidence.artifact_id
        or current.shot_id == evidence.artifact_id
    )
    if len(current_matches) != 1:
        raise _invalid("Current Shot dependency artifact is ambiguous.")
    current = current_matches[0]
    if (
        node.artifact_revision != current.revision
        or evidence.pointer.revision > bundle.manifest.active_project.revision
        or origin.revision > current.revision
        or (
            evidence.pointer.revision == bundle.manifest.active_project.revision
            and evidence.pointer != bundle.manifest.active_project
        )
        or (origin.revision == current.revision and origin != current)
    ):
        raise _invalid("Project dependency evidence chronology is invalid.")

    key = f"shot.{node.semantic_role.value}"
    current_expected = {
        key: _shot_projection_fingerprints(current)[node.semantic_role]
    }
    contributions = {item.key: item.fingerprint for item in node.contributions}
    if contributions != current_expected:
        raise _invalid("Project dependency evidence projection is invalid.")

    origin_expected = {key: _shot_projection_fingerprints(origin)[node.semantic_role]}
    origin_node = node.model_copy(
        update={
            "artifact_revision": origin.revision,
            "contributions": tuple(
                FingerprintContribution(key=item_key, fingerprint=fingerprint)
                for item_key, fingerprint in sorted(origin_expected.items())
            ),
        }
    )
    historical_nodes = tuple(
        item for item in origin_graph.nodes if item.node_id == node.node_id
    )
    if (
        len(historical_nodes) != 1
        or historical_nodes[0] != origin_node
        or desired_fingerprints(origin_graph).get(node.node_id)
        != evidence.artifact_fingerprint
    ):
        raise _invalid("Historical Shot dependency evidence is invalid.")
    hypothetical_graph = build_dependency_graph(
        tuple(
            origin_node if item.node_id == node.node_id else item
            for item in graph.nodes
        ),
        graph.edges,
    )
    # A changed local projection must still bind under the current incoming
    # desired dependencies. An unchanged projection may instead use its exact
    # durable origin graph when an upstream dependency moved.
    if (
        desired_fingerprints(hypothetical_graph)[node.node_id]
        != evidence.artifact_fingerprint
        and origin_expected != current_expected
    ):
        raise _invalid("Historical Shot dependency evidence is invalid.")


def verify_active_versioned_artifact_evidence(
    bundle: LoadedProductionProject,
    evidence: ProjectDependencyEvidence,
    node: DependencyNode,
    graph: DependencyGraphSnapshot | None,
    state: DependencyNodeState | None,
    origin: VersionedArtifact,
    current: VersionedArtifact,
    origin_graph: DependencyGraphSnapshot | None,
) -> None:
    """Verify current and historical Character/Scene applied evidence exactly."""

    if graph is None or state is None or origin_graph is None:
        raise _invalid("Active project dependency evidence requires graph state.")
    kind = node.node_id.split(":", 2)[1] if ":" in node.node_id else ""
    key = f"{kind}.semantic"
    current_expected = {key: current.content_hash}
    contributions = {item.key: item.fingerprint for item in node.contributions}
    active_nodes = tuple(item for item in graph.nodes if item.node_id == node.node_id)
    if (
        len(active_nodes) != 1
        or active_nodes[0] != node
        or state.node_id != node.node_id
        or state.graph_revision_id != graph.revision_id
        or state.desired_fingerprint != desired_fingerprints(graph)[node.node_id]
        or state.applied_evidence != evidence
        or state.applied_fingerprint != evidence.artifact_fingerprint
        or node.artifact_revision != current.revision
        or contributions != current_expected
        or evidence.pointer.revision > bundle.manifest.active_project.revision
        or origin.revision > current.revision
        or (
            evidence.pointer.revision == bundle.manifest.active_project.revision
            and evidence.pointer != bundle.manifest.active_project
        )
        or (origin.revision == current.revision and origin != current)
    ):
        raise _invalid("Project dependency evidence state binding is invalid.")
    origin_nodes = tuple(item for item in origin_graph.nodes if item.node_id == node.node_id)
    if (
        len(origin_nodes) != 1
        or origin_nodes[0].artifact_revision != origin.revision
        or {item.key: item.fingerprint for item in origin_nodes[0].contributions}
        != {key: origin.content_hash}
        or desired_fingerprints(origin_graph).get(node.node_id)
        != evidence.artifact_fingerprint
    ):
        raise _invalid("Historical project dependency evidence is invalid.")
SHOT_PROJECTION_ROLES = frozenset(
    {
        DependencySemanticRole.VOICE,
        DependencySemanticRole.VISUAL,
        DependencySemanticRole.COMPOSITION,
    }
)


@dataclass
class DependencyVerificationCache:
    """Per-call cache avoiding O(N^2) YAML/registry/render reloads inside one read."""

    project_artifacts: dict[
        tuple[Path, int, str, str], tuple[Any, tuple[VersionedArtifact, ...]]
    ] = field(default_factory=dict)
    registries: dict[tuple[Path, str, str, str], Any] = field(default_factory=dict)
    render_states: dict[tuple[Path, int, str, str], Any] = field(default_factory=dict)
    graphs: dict[tuple[Path, str, str, str], DependencyGraphSnapshot] = field(
        default_factory=dict
    )
    timelines: dict[tuple[Path, str], Any] = field(default_factory=dict)
    desired: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)

    @staticmethod
    def project_key(pointer: Any) -> tuple[Path, int, str, str]:
        return (
            Path(pointer.path),
            pointer.revision,
            pointer.content_hash,
            pointer.file_sha256,
        )

    @staticmethod
    def registry_key(pointer: Any) -> tuple[Path, str, str, str]:
        return (
            Path(pointer.path),
            pointer.revision_id,
            pointer.content_hash,
            pointer.file_sha256,
        )

    @staticmethod
    def render_key(pointer: Any) -> tuple[Path, int, str, str]:
        return (
            Path(pointer.path),
            pointer.revision,
            pointer.content_hash,
            pointer.file_sha256,
        )

    @staticmethod
    def graph_key(pointer: Any) -> tuple[Path, str, str, str]:
        return (
            Path(pointer.path),
            pointer.revision_id,
            pointer.content_hash,
            pointer.file_sha256,
        )

    def get_desired(self, graph: DependencyGraphSnapshot) -> dict[str, str]:
        key = (graph.revision_id, graph.content_hash)
        cached = self.desired.get(key)
        if cached is None:
            cached = desired_fingerprints(graph)
            self.desired[key] = cached
        return cached

    @classmethod
    def seed_from_bundle(
        cls,
        bundle: LoadedProductionProject,
        graph: DependencyGraphSnapshot | None = None,
    ) -> DependencyVerificationCache:
        cache = cls()
        artifacts: tuple[VersionedArtifact, ...] = (
            bundle.brief,
            bundle.story,
            *bundle.characters,
            *bundle.scenes,
            bundle.storyboard,
            *bundle.shots,
        )
        cache.project_artifacts[cls.project_key(bundle.manifest.active_project)] = (
            bundle.project,
            artifacts,
        )
        cache.registries[cls.registry_key(bundle.manifest.active_registry)] = (
            bundle.registry
        )
        if graph is not None and bundle.manifest.active_dependency_graph is not None:
            cache.graphs[cls.graph_key(bundle.manifest.active_dependency_graph)] = graph
        return cache

    def get_or_load(self, bucket: dict, key: Any, loader: Any) -> Any:
        if key in bucket:
            return bucket[key]
        value = loader()
        bucket[key] = value
        return value


def get_cached(cache: DependencyVerificationCache | None, attr: str, key: Any, loader: Any) -> Any:
    if cache is None:
        return loader()
    return cache.get_or_load(getattr(cache, attr), key, loader)
