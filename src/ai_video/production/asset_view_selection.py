"""Recommend the smallest set of observed images for a Shot's tracked subjects."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from ai_video.production.asset_observation import AssetObservation
from ai_video.production.reference_planning import plan_shot_references
from ai_video.production.reference_planning_contracts import (
    ReferenceAnchor,
    ReferencePlanningIntent,
    ReferenceRole,
    ReferenceSelection,
)
from ai_video.production.shot_camera_reference import camera_checks
from ai_video.production.subject_view_coverage import SubjectView
from ai_video.production.video_requirement import GenerationIntent


def _catalog(roots, candidates, selections, needs):
    """Reject ambiguous versions, contradictory labels and shared character bytes."""
    versions, descriptions, owners = (
        defaultdict(set),
        defaultdict(set),
        defaultdict(set),
    )
    # A pin may belong to an actor outside the camera track. A missing view
    # observation does not make that image available to a different owner.
    asset_owners, identity_pins = defaultdict(set), defaultdict(set)
    for selected in selections:
        need = needs.get(selected.need_id)
        if need and need.owner_id:
            asset_owners[selected.asset_id].add(need.owner_id)
            if need.role is ReferenceRole.IDENTITY:
                identity_pins[selected.asset_id].add(need.owner_id)
        if view := selected.subject_view:
            versions[selected.asset_id].add(view.asset_sha256)
            anchor = roots[view.subject_anchor_id]
            if anchor.role is ReferenceRole.IDENTITY:
                owners[view.asset_sha256].add(anchor.owner_id)
    rows = []
    for subject, anchor in roots.items():
        for obs in candidates.get(subject, ()):
            versions[obs.asset_id].add(obs.asset_sha256)
            owners[obs.asset_sha256].update(identity_pins[obs.asset_id])
            if not obs.usable:
                continue
            if anchor.owner_id:
                asset_owners[obs.asset_id].add(anchor.owner_id)
            rows.append((subject, obs))
            descriptions[subject, obs.asset_sha256].add(frozenset(obs.faces))
            if anchor.role is ReferenceRole.IDENTITY:
                owners[obs.asset_sha256].add(anchor.owner_id)

    by_subject = {s: {} for s in roots}
    rejected = set()
    for subject, obs in rows:
        digest = obs.asset_sha256
        if len(versions[obs.asset_id]) > 1:
            rejected.add(f"AMBIGUOUS_ASSET_VERSION:{obs.asset_id}")
        elif len(descriptions[subject, digest]) > 1:
            rejected.add(f"CONFLICTING_SUBJECT_VIEWS:{subject}:{digest}")
        elif roots[subject].role is ReferenceRole.IDENTITY and len(owners[digest]) > 1:
            rejected.add("INDEPENDENT_IDENTITY_BYTES_CONFLICT")
        elif len(asset_owners[obs.asset_id]) > 1:
            rejected.add(f"CONFLICTING_ASSET_OWNER:{obs.asset_id}")
        else:
            items = by_subject[subject]
            previous = items.get(obs.asset_id)
            if previous is None or _preference(obs) < _preference(previous):
                items[obs.asset_id] = obs
    # Do not bypass an unverified pin by introducing an alias of the same
    # bytes. All bindings of one subject + digest must describe the same view.
    for selected in selections:
        if view := selected.subject_view:
            group = by_subject[view.subject_anchor_id]
            if selected.asset_id not in group:
                for key, obs in list(group.items()):
                    if obs.asset_sha256 == view.asset_sha256:
                        del group[key]
    return by_subject, sorted(rejected)


def _preference(obs):
    return (
        -obs.confidence,
        obs.asset_id,
        obs.source,
        obs.faces,
        obs.subject,
        obs.details,
    )


def _selection(need_id, subject, obs):
    return ReferenceSelection(
        need_id=need_id,
        asset_id=obs.asset_id,
        subject_view=SubjectView(
            subject_anchor_id=subject,
            asset_sha256=obs.asset_sha256,
            faces=obs.faces,
            observation=obs,
        ),
    )


def _refresh(selections, catalog):
    """An authored ID and any existing digest are pins. Never trust authored faces."""
    verified, gaps = {}, []
    for key, item in selections.items():
        view = item.subject_view
        subject = view.subject_anchor_id if view else key
        if subject not in catalog:
            continue
        obs = catalog[subject].get(item.asset_id)
        if obs is None or (view and view.asset_sha256 != obs.asset_sha256):
            # Keep the pin for subsequent runs, but exclude it from coverage.
            gaps.append(f"UNVERIFIED_SUBJECT_VIEW:{key}:{item.asset_id}")
            continue
        selections[key] = _selection(key, subject, obs)
        verified[key] = obs.asset_sha256
    return verified, gaps


def _coverage(intent, verified):
    cameras, gaps = camera_checks(intent, bound_sha=verified)
    suggestions = [
        {"segment_id": camera["segment_id"], "anchor_id": row["anchor_id"], **view}
        for camera in cameras
        if isinstance(camera["subject_view_coverage"], list)
        for row in camera["subject_view_coverage"]
        for view in row["suggested_views"]
    ]
    return suggestions, gaps


@dataclass(frozen=True)
class _Image:
    asset_id: str
    covers: frozenset[tuple[str, str]]
    cost: int
    confidence: Decimal


def _images(catalog, missing, existing):
    # A single image can serve more than one compatible duty at no extra cost.
    coverage, confidence = defaultdict(set), {}
    for subject, faces in missing.items():
        for obs in catalog[subject].values():
            needed = faces.intersection(obs.faces)
            if needed:
                key = obs.asset_id
                coverage[key].update((subject, face) for face in needed)
                confidence[key] = min(confidence.get(key, 1.0), obs.confidence)

    # At most 63 distinct nonempty coverage sets per independent subject.
    best = {}
    for key in sorted(coverage, key=lambda k: (k not in existing, -confidence[k], k)):
        covers = frozenset(coverage[key])
        best.setdefault(
            covers,
            _Image(
                key, covers, int(key not in existing), Decimal(str(confidence[key]))
            ),
        )
    return sorted(best.values(), key=lambda image: (min(image.covers), image.asset_id))


@dataclass(frozen=True)
class _Choice:
    covered: frozenset[tuple[str, str]] = frozenset()
    cost: int = 0
    ids: tuple[str, ...] = ()
    confidence: Decimal = Decimal(0)

    def rank(self):
        return -len(self.covered), self.cost, len(self.ids), -self.confidence, self.ids


def _choose(images, budget=None):
    """Exact set cover. Forget a face after its last possible supplier.

    Two choices covering the same still-available faces with the same remaining
    budget can be extended identically. Only the better prefix needs to survive.
    Independent subjects therefore do not multiply the number of face states.
    """
    remaining = Counter(pair for image in images for pair in image.covers)
    choices = [_Choice()]
    for image in images:
        remaining.subtract(image.covers)
        best = {}
        for choice in choices:
            options = [choice]
            cost = choice.cost + image.cost
            if (
                budget is None or cost <= budget
            ) and not image.covers <= choice.covered:
                options.append(
                    _Choice(
                        choice.covered | image.covers,
                        cost,
                        tuple(sorted((*choice.ids, image.asset_id))),
                        choice.confidence + image.confidence,
                    )
                )
            for option in options:
                active = frozenset(pair for pair in option.covered if remaining[pair])
                key = active, option.cost if budget is not None else None
                if key not in best or option.rank() < best[key].rank():
                    best[key] = option
        choices = best.values()
    return min(choices, key=_Choice.rank)


def _for_subject(images, missing):
    """Drop redundant duties on images also chosen for another subject."""
    images.sort(
        key=lambda obs: (-len(missing.intersection(obs.faces)), _preference(obs))
    )
    counts = Counter(face for obs in images for face in obs.faces if face in missing)
    keep = []
    for obs in reversed(images):
        faces = missing.intersection(obs.faces)
        if any(counts[f] == 1 for f in faces):
            keep.append(obs)
        else:
            counts.subtract(faces)
    return reversed(keep)


def _extra_anchor(root: ReferenceAnchor, obs, reserved):
    # IDs must avoid the planner's auto: prefix and remain short for long root IDs.
    index = 1
    while (key := f"subject-view:{obs.asset_sha256[:16]}:{index}") in reserved:
        index += 1
    reserved.add(key)
    return root.model_copy(update={"anchor_id": key})


def _updated(intent, anchors, selections):
    planning = ReferencePlanningIntent.model_validate(
        {
            **intent.reference_planning.model_dump(),
            "anchors": tuple(anchors),
            "selections": tuple(selections.values()),
        }
    )
    return intent.model_copy(update={"reference_planning": planning})


def pin_edition_views(intent, candidates, pins):
    """Reinstate existing Shot choices before allocating any optional views."""
    plan = intent.reference_planning
    anchors = {a.anchor_id: a for a in plan.anchors}
    selections = {s.need_id: s for s in plan.selections}
    reserved = set(anchors) | set(selections) | {e.event_id for e in plan.events}
    gaps = []
    for subject, ids in pins.items():
        current = {
            s.asset_id
            for s in plan.selections
            if s.need_id == subject
            or (s.subject_view and s.subject_view.subject_anchor_id == subject)
        }
        observations = {obs.asset_id: obs for obs in candidates[subject]}
        if not current <= observations.keys():
            raise ValueError(
                "selected subject image outside the pinned edition and form"
            )
        for asset_id in ids:
            if asset_id in current:
                continue
            obs = observations.get(asset_id)
            if not obs or not obs.usable:
                gaps.append(f"UNVERIFIED_EDITION_VIEW:{subject}:{asset_id}")
                continue
            key = subject
            if key in selections:
                extra = _extra_anchor(anchors[subject], obs, reserved)
                key = extra.anchor_id
                anchors[key] = extra
            selections[key] = _selection(key, subject, obs)
    return _updated(intent, anchors.values(), selections), gaps


def select_views(
    intent: GenerationIntent,
    candidates: dict[str, list[AssetObservation]],
    *,
    max_images: int | None = None,
) -> tuple[GenerationIntent, dict]:
    """Prepare a new intent from eligible observations grouped by tracked anchor.

    The caller owns asset eligibility and subject matching. The limit applies to
    distinct selected model images across the Shot, including non-subject duties.
    The returned gaps must be resolved before relying on the proposed package.
    """
    if max_images is not None and (type(max_images) is not int or max_images < 0):
        raise ValueError("max_images must be a non-negative integer")
    plan = intent.reference_planning
    tracked = (
        {t.anchor_id for c in plan.camera_references for t in c.subjects}
        if plan
        else set()
    )
    selections = {s.need_id: s for s in plan.selections} if plan else {}
    needs = (
        {n.need_id: n for n in plan_shot_references(intent).needs} if selections else {}
    )
    existing = (
        {
            selections[need.need_id].asset_id
            for need in needs.values()
            if need.need_id in selections
            and need.mechanism
            in {"reference", "first_frame", "last_frame", "exact_time"}
        }
        if selections
        else set()
    )
    if not tracked:
        gaps = []
        if max_images is not None and len(existing) > max_images:
            gaps.append(f"ASSET_IMAGE_LIMIT_EXCEEDED:{len(existing)}:{max_images}")
        return intent, {
            "gaps": gaps,
            "selected": [],
            "suggested_views": [],
            "new_image_count": 0,
            "rejected": [],
        }

    anchors = list(plan.anchors)
    roots = {a.anchor_id: a for a in anchors if a.anchor_id in tracked}
    reserved = (
        {a.anchor_id for a in anchors}
        | {e.event_id for e in plan.events}
        | selections.keys()
    )
    catalog, rejected = _catalog(roots, candidates, plan.selections, needs)
    verified, gaps = _refresh(selections, catalog)
    suggestions, _ = _coverage(_updated(intent, anchors, selections), verified)
    missing = defaultdict(set)
    for row in suggestions:
        missing[row["anchor_id"]].add(row["face"])

    images = _images(catalog, missing, existing)
    choice = _choose(images)
    total = len(existing) + choice.cost
    if max_images is not None and total > max_images:
        gaps.append(f"ASSET_IMAGE_LIMIT_EXCEEDED:{total}:{max_images}")
        choice = _choose(images, max(0, max_images - len(existing)))

    pinned_views = {
        selections[key].subject_view.subject_anchor_id: selections[key].subject_view
        for key in verified
    }
    for subject, root in roots.items():
        offered = [
            catalog[subject][key] for key in choice.ids if key in catalog[subject]
        ]
        for obs in _for_subject(offered, missing[subject]):
            key = subject
            if key in selections:
                extra = _extra_anchor(root, obs, reserved)
                anchors.append(extra)
                key = extra.anchor_id
            selections[key] = _selection(key, subject, obs)
            verified[key] = obs.asset_sha256
        # An authored supplemental image can cover the whole track while the
        # primary anchor itself still needs an explicit image binding.
        if subject not in selections and subject in pinned_views:
            view = pinned_views[subject]
            selections[subject] = _selection(subject, subject, view.observation)
            verified[subject] = view.asset_sha256

    result = _updated(intent, anchors, selections)
    suggestions, conflicts = _coverage(result, verified)
    selected = [
        {
            "need_id": key,
            "anchor_id": selections[key].subject_view.subject_anchor_id,
            **selections[key].subject_view.observation.model_dump(mode="json"),
        }
        for key in verified
    ]
    return result, {
        "gaps": sorted(set(gaps + conflicts)),
        "selected": selected,
        "suggested_views": suggestions,
        "new_image_count": choice.cost,
        "rejected": rejected,
    }
