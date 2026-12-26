"""Shot-specific advice over the existing reference plan and selection.

Nothing in this view is a new need, an asset binding or a routing decision.
"""

from collections import Counter

from ai_video.production._video_requirement_routing import requirement_mode
from ai_video.production.reference_planning_contracts import (
    ReferenceRole as Role,
    ShotFacet as Facet,
)
from ai_video.production.shot_camera_reference import camera_moves
from ai_video.production.video_contracts import binding_counts_satisfy_constraints

_UNKNOWN = "NOT_EVALUATED"
_GUIDES = {
    Role.MOTION: ("motion_video", "先确认已有视频引导主体动作还是运镜，再对照方向、轨迹和节奏。"),
    Role.CAMERA_PATH: ("camera_path_video", "核对同段运镜的起幅、路径和落幅，单张机位图只能说明一个视点。"),
    Role.CAMERA_VIEW: ("camera_view", "用机位图核对画面朝向、景别和遮挡关系。"),
}


def _review_recommendations(intent, plan, performance):
    authored = intent.reference_planning
    cameras = authored.camera_references if authored else ()
    events = authored.events if authored else ()
    facets = set(plan.facets)
    motion = intent.primary_camera_motion
    kind = motion.movement_kind.value if motion else intent.camera_intent.movement
    samples = [camera.sampled_motion() or {} for camera in cameras]
    moving = camera_moves(intent) or any(any(s.values()) for s in samples)
    translated = (motion and kind.startswith(("truck_", "dolly_", "orbit_", "crane_", "pedestal_"))) or any(
        s.get("translation") for s in samples
    )
    if performance is None:
        actors = intent.performance_intent.character_directions if intent.performance_intent else ()
        visible = [a.character_id for a in actors if a.visibility == "visible"]
    else:
        visible = [track["character_id"] for track in performance.get("actor_tracks", ())]
    rows = []

    def review(kind, reason, kinds=(), **details):
        rows.append({
            "kind": kind, "reason": reason, "availability": "review_only",
            "event_ids": [e.event_id for e in events if e.kind in kinds], **details,
        })

    if moving and not any(c.path for c in cameras):
        review("camera_path_review", "对照构图变化排演机位路径。若仍不清楚，再评估同方向运镜视频。",
               ("composition",))
    if translated:
        review("parallax", "选近、远两层固定标记核对相对位移。单个前景掠过不足以验证视差。",
               ("composition", "occlusion"))
    if (Facet.OCCLUSION in facets or any(e.kind == "appearance" for e in events)
            or (moving and any(e.kind == "composition" for e in events))):
        review("occlusion_reveal", "对照遮挡前、遮挡中和揭示后的构图，分清主体让位与移动机位的作用。",
               ("composition", "occlusion", "appearance", "blocking"))
    if (facets & {Facet.CONTACT, Facet.SUSTAINED_CONTACT, Facet.SUPPORT_TRANSFER}
            or (authored and authored.asset_interaction)):
        review("contact", "用接触姿态核对手位和支撑点。涉及承重交接时，连续核对握稳、受力、卸力和松手。",
               ("contact", "force", "impact"))
    if visible or Facet.EMOTIONAL_CHANGE in facets:
        review("performance", "按出镜人物对照表演节点。视线、呼吸或反应节奏难辨时，再审看表演视频。",
               ("performance",), character_ids=visible)
    if (kind in {"locked", "locked-off"} and not moving and not any(c.path for c in cameras)
            and plan.structure == "continuous" and plan.motion_reference_level == "none"
            and facets <= {Facet.STABLE, Facet.DIALOGUE, Facet.IDENTITY}
            and len(set(visible) | set(intent.identity_continuity.character_ids)) <= 1
            and not (authored and authored.asset_interaction)
            and all(e.kind == "composition" for e in events)):
        review("fixed_shot", "保留已选构图和身份参考，用文字交代表演与环境，不因时长增加动作视频或白模。")
    if not rows and not any(n.role in _GUIDES for n in plan.needs):
        review("authored_states", "先按现有锚点与事件状态审看，尚无依据增加连续参考。")
    return rows


def _slot_gaps(variant, counts, requested_roles, generation_mode):
    """Check role and count evidence only. Router owns request feasibility."""
    if variant is None:
        return []
    gaps = []
    if generation_mode is not None and requirement_mode(generation_mode) != variant.mode:
        gaps.append("SELECTED_MODE_MISMATCH")
    media = {role: cap for cap in variant.media_capabilities for role in cap.roles}
    limits = {role: cap.max_count for role, cap in media.items()}
    limits["reference"] = variant.max_reference_count
    constraints = variant.binding_cardinality_constraints
    counts_fit = counts is not None and binding_counts_satisfy_constraints(constraints, counts)
    for role in sorted(set(counts or ()) | requested_roles):
        limit = limits.get(role)
        if ((role not in variant.allowed_image_roles and role not in media) or limit == 0
                or any(role in c.roles and c.max_count == 0 for c in constraints)):
            gaps.append(f"ROLE_UNSUPPORTED:{role}")
            continue
        if counts is None:
            continue
        if limit is not None and counts[role] > limit:
            gaps.append(f"SLOT_LIMIT_EXCEEDED:{role}")
        elif role in requested_roles and (
            counts[role] == limit or (counts_fit and not binding_counts_satisfy_constraints(
                constraints, {**counts, role: counts[role] + 1}
            ))
        ):
            gaps.append(f"NO_FREE_SLOT:{role}")
    if counts is not None:
        if variant.required_first_frame and not counts["first_frame"]:
            gaps.append("FIRST_FRAME_REQUIRED")
        for role, capability in media.items():
            if counts[role] < capability.min_count:
                gaps.append(f"MINIMUM_SLOTS_UNMET:{role}")
        if not counts_fit:
            gaps.append("BINDING_CARDINALITY_CONFLICT")
    return gaps


def dynamic_reference_advice(intent, plan, *, performance, assets, planned_roles,
                             bindings, missing, variant, generation_mode=None):
    """Keep candidate supply, planned inputs and selected capability separate."""
    authored = intent.reference_planning
    declared = {s.need_id: s.asset_id for s in authored.selections} if authored else {}
    bound = dict(bindings)
    counts = Counter(planned_roles) if assets is not None else None
    candidates = _UNKNOWN if assets is None else [
        a.asset_id for a in assets
        if a.role.value in {"existing_video", "video_reference"} and a.mime_type.startswith("video/")
        and a.asset_id not in bound.values() and a.asset_id not in declared.values()
    ]
    rows = []
    requested_roles = {
        n.mechanism for n in plan.needs
        if n.mechanism in {"first_frame", "last_frame", "reference", "reference_video"}
        and n.need_id not in bound and (n.priority == "required" or n.need_id in declared)
    }
    has_path = any(n.role is Role.CAMERA_PATH for n in plan.needs)
    for need in plan.needs:
        if need.role not in _GUIDES:
            continue
        kind, reason = _GUIDES[need.role]
        if need.role is Role.MOTION and has_path:
            kind = "action_video"
            reason = "先核对已有动作视频的方向、接触顺序与节奏。运镜片段不能代替主体动作。"
        if need.mechanism == "review_only":
            availability = "review_only"
        elif need.need_id in bound:
            availability = "selected"
        else:
            availability = _UNKNOWN if assets is None else "unbound"
            requested_roles.add(need.mechanism)
        rows.append({
            "kind": kind, "need_id": need.need_id, "segment_id": need.segment_id,
            "reason": reason, "priority": need.priority, "availability": availability,
            "declared_asset_id": declared.get(need.need_id),
            "selected_asset_id": bound.get(need.need_id),
        })
    rows.extend(_review_recommendations(intent, plan, performance))
    slot_gaps = _slot_gaps(variant, counts, requested_roles, generation_mode)
    options = []
    if variant is None and (requested_roles or counts):
        options.append("先核对选定型号和输入模式的参考职责、容量及组合限制。")
    if any(gap.startswith(("MISSING_REFERENCE:", "AMBIGUOUS_REFERENCE:")) for gap in missing):
        options.append("按缺口核对素材角色和来源，补齐缺失参考或在多个候选中明确选定。")
    if slot_gaps:
        options.extend((
            "保留已选输入，仅把未选的可选建议用于离线排演。",
            "必要职责无法同时容纳时，交导演复核兼容模式和参考包，改动后重新预览认可。",
        ))
    if "reference_video" in requested_roles:
        options.append("先复核已有视频的授权、轴线和动作范围，合适时由导演明确分配职责。")
        if plan.whitebox_decision == "reuse_motion_first":
            options.append("已有片段不适用时，再考虑用最小场景排演连续动作和机位。")
    return {
        "advisory_only": True,
        "planned_mode": generation_mode.value if generation_mode is not None else _UNKNOWN,
        "selected_mode": variant.mode.value if variant is not None else _UNKNOWN,
        "planned_slot_counts": dict(counts) if counts is not None else _UNKNOWN,
        "unassigned_video_asset_ids": candidates,
        "slot_check": "roles_and_counts_only" if variant is not None else _UNKNOWN,
        "recommendations": rows,
        "gaps": [*missing, *slot_gaps],
        "options": options,
        "actual_quality": _UNKNOWN,
    }
