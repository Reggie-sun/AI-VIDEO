from __future__ import annotations

from pathlib import Path
import re

import yaml

from ai_video.production.jimeng_models import (
    CLI_JIMENG_MODELS,
    JIMENG_INPUT_MODE_SPECS,
    JIMENG_MODEL_SPECS,
)


ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / ".agents" / "skills" / "seedance-authoring"
SKILL_PATH = SKILL_ROOT / "SKILL.md"
OPEN_VIDEO_SKILL_PATH = ROOT / ".agents" / "skills" / "open-video" / "SKILL.md"
OVERLAY_VERSIONS = ("2.0", "2.5", "2.6")
REFERENCE_NAMES = {
    "authoring-common.md",
    *(f"seedance-{version}.md" for version in OVERLAY_VERSIONS),
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_seedance_authoring_is_a_minimal_progressively_loaded_skill() -> None:
    expected_files = {
        SKILL_PATH,
        *(SKILL_ROOT / "references" / name for name in REFERENCE_NAMES),
    }

    assert SKILL_ROOT.is_dir()
    assert {path for path in expected_files if not path.is_file()} == set()
    # OMC hook metadata is runtime state, not part of the shipped Skill package.
    assert {
        path for path in SKILL_ROOT.rglob("*")
        if path.is_file() and ".omc" not in path.relative_to(SKILL_ROOT).parts
    } == expected_files

    text = _read(SKILL_PATH)
    match = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match is not None
    frontmatter = yaml.safe_load(match.group(1))
    assert frontmatter["name"] == "seedance-authoring"
    description = frontmatter["description"]
    assert description.startswith("Use when ")
    assert "approved AI-VIDEO Shot" in description
    assert "prompt and reference authoring" in description
    assert "Seedance" in description

    linked = set(re.findall(r"references/([a-z0-9.-]+\.md)", text))
    assert linked == REFERENCE_NAMES


def test_dispatch_keeps_modes_as_profiles_and_versions_fail_closed() -> None:
    text = _read(SKILL_PATH)
    normalized = " ".join(text.split())

    assert "T2V" in text
    assert "I2V" in text
    assert "R2V" in text
    assert "FLF2V" in text
    assert "edit" in text
    assert "extend" in text
    assert "mode profile" in text
    assert "MUST NOT dispatch a mode-specific Skill" in text
    assert "Load `references/authoring-common.md`" in text
    assert "exactly one version overlay" in text
    loading = text.split("## Progressive Loading")[1].split("## Mode Profile")[0]
    for version in OVERLAY_VERSIONS:
        assert f"references/seedance-{version}.md" in loading
    assert "第一版 authoring package 有意不支持 Seedance 1.5/1.0" in text
    assert "unknown, future, mixed, or stale" in normalized
    assert "fail closed" in text


def test_jimeng_26_is_explicit_cli_only_and_matches_registered_limits() -> None:
    from ai_video.production.jimeng_contracts import JimengProfile

    skill = _read(SKILL_PATH)
    selection = skill.split("## Authorized Version Selection")[1].split("## Resolution Defaults")[0]
    assert "15秒及以内（含15秒）的Shot使用Seedance 2.0，超过15秒使用2.5" in selection
    loading = skill.split("## Progressive Loading")[1].split("## Mode Profile")[0]
    overlay = _read(SKILL_ROOT / "references" / "seedance-2.6.md")
    assert "明确选定" in loading and "JimengCliTransport" in loading
    assert "browser_supported=False" in overlay
    assert "UNQUALIFIED" in overlay
    duration = JimengProfile.model_json_schema()["properties"]["duration_seconds"]
    for model in ("seedance_2.6", "seedance_2.6_flash"):
        spec = JIMENG_MODEL_SPECS[model]
        assert f"`{model}`" in loading
        assert model in CLI_JIMENG_MODELS and not spec.browser_supported
        assert spec.production_qualification == "UNQUALIFIED"
        limits = (spec.max_materials, spec.max_images, spec.max_audios, spec.max_videos)
        row = f"| `{model}` | {' / '.join(spec.resolutions)} | {' / '.join(map(str, limits))} |"
        assert row in overlay.splitlines()
        assert f"{duration['minimum']}–{min(duration['maximum'], spec.max_seconds)} 秒" in overlay
        assert f"{spec.prompt_max_characters} 个 UTF-16" in overlay


def test_jimeng_26_checks_compiled_prose_and_native_materials() -> None:
    from ai_video.production.jimeng_cli import translate_prompt_to_cli
    from ai_video.production.jimeng_contracts import JimengMaterial

    overlay = _read(SKILL_ROOT / "references" / "seedance-2.6.md")
    for key in (
        *JIMENG_INPUT_MODE_SPECS, "native_text_mapping", "prompt.binding", "exact_compiled_request",
        "prompt.text", "actual_model_inputs", "character_directions", "performance_control",
        "composition", "visual_state", "purpose",
    ):
        assert f"`{key}`" in overlay
    materials = tuple(
        JimengMaterial(
            index=i, kind=kind, asset_id=kind, storage_id=f"ref-{i}",
            asset_sha256="a" * 64, size_bytes=12,
            duration_millis=None if kind == "image" else 3000,
        )
        for i, kind in enumerate(("image", "audio", "video"))
    )
    markers = re.findall(r"\{\{(?:image|audio|video):\d+\}\}", overlay)
    text, refs = translate_prompt_to_cli(" ".join(markers), materials, input_mode="multimodal")
    assert refs == ["res:ref-0", "res:ref-1", "res:ref-2"]
    assert text == "{{res:ref-0}} {{res:ref-1}} {{res:ref-2}}"


def test_skill_keeps_runtime_and_production_authority_outside() -> None:
    text = _read(SKILL_PATH)

    assert "runtime_skill_calls = 0" in text
    for owner in (
        "capability registry",
        "Shot Contract",
        "Provider adapter",
        "ProductionStateCommitter",
        "continuity engine",
        "Harness",
    ):
        assert owner in text
    for forbidden in (
        "MUST NOT select a Provider",
        "MUST NOT submit, poll, fetch, retry, or recover",
        "MUST NOT create an asset manifest",
        "MUST NOT activate or accept media",
    ):
        assert forbidden in text

def test_common_knowledge_uses_semantic_roles_and_observed_state() -> None:
    text = _read(SKILL_ROOT / "references" / "authoring-common.md")

    for concept in (
        "first_frame",
        "last_frame",
        "reference_image",
        "motion reference",
        "must_not_transfer",
        "accepted observed state",
        "direct operation wording",
    ):
        assert concept in text


def test_version_overlays_are_authoring_only_and_defer_runtime_facts() -> None:
    for version in OVERLAY_VERSIONS:
        text = _read(SKILL_ROOT / "references" / f"seedance-{version}.md")
        assert "authoring-only" in text
        assert "current AI-VIDEO capability/profile" in text
        assert "doubao-" not in text
        assert "Provider payload" not in text


def test_canonical_routing_selects_seedance_without_expanding_higgsfield() -> None:
    agents = _read(ROOT / "AGENTS.md")
    playbook = _read(ROOT / ".agent" / "context" / "control-plane-playbook.md")

    assert "相关操作前 MUST 按 concern 读取" in agents
    assert (
        ".agent/context/control-plane-playbook.md#1-creative-skill-routing-and-preflight"
        in agents
    )
    assert "首次 creative prompt/contract/script 前读取" in agents
    assert "`seedance-authoring` MUST use" in playbook
    assert "approved Shot + requirement + selected Seedance" in playbook
    assert "Non-Seedance guidance 用 `higgsfield`" in playbook
    assert "-> seedance-authoring:" in playbook
    assert "MUST NOT direct-dispatch" in playbook
    for retired in (
        "higgsfield-seedance",
        "higgsfield-seedance-2-5",
        "higgsfield-seedance-vfx",
        "higgsfield-troubleshoot",
    ):
        assert retired in playbook


def test_selected_profile_preserves_exact_runtime_identity() -> None:
    text = _read(SKILL_PATH)

    assert "exact selected Seedance model/profile identity" in text
    assert (
        "exact model/profile identity + version family + mode + runtime surface"
        in text
    )


def test_design_branch_routes_raw_creative_input_to_director_before_seedance() -> None:
    seedance = _read(SKILL_PATH)
    open_video = _read(OPEN_VIDEO_SKILL_PATH)
    playbook = _read(ROOT / ".agent" / "context" / "control-plane-playbook.md")

    assert "DIRECTOR_PREFLIGHT_REQUEST" in seedance
    assert "prompt presence 不等于" in seedance
    assert "模糊方向" in seedance
    assert "完整 draft prompt" in seedance
    assert "coverage_strategy=single_take|multi_shot" in seedance
    assert "不得按时长阈值选择" in seedance
    assert "MUST NOT" in seedance
    assert "one uninterrupted shot" in seedance
    assert "creative_input_kind" in open_video
    assert "missing" in open_video
    assert "direction" in open_video
    assert "draft_prompt" in open_video
    assert "A user prompt is raw input, not approval" in open_video
    assert "feasibility input, not a creative branch" in open_video
    assert "validate_director_coverage.py" in open_video
    assert "strategy_source=agent_directed" in open_video
    assert "Raw Creative Input Director Strategy Gate" in playbook
    assert "prompt presence" in playbook
    assert "VIDEO_EXTEND" in playbook
    assert "时长阈值" in playbook


def test_seedance_is_technical_adaptation_not_a_second_creative_pass() -> None:
    skill = _read(SKILL_PATH)
    assert "## Technical Adaptation Only" in skill
    assert "不得自动二次创作" in skill
    assert "保存上游创作原文、实际 native prompt 与必要技术差异" in skill
    assert "修复方案由 `open-video` 的默认 awesome-seedance 流程提出" in skill
    common = _read(SKILL_ROOT / "references" / "authoring-common.md")
    assert "技术核对清单，不是默认改写模板" in common
    for version in OVERLAY_VERSIONS:
        overlay = _read(SKILL_ROOT / "references" / f"seedance-{version}.md")
        assert "不得据本 overlay 自动改写" in overlay
