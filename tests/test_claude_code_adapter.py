from __future__ import annotations

import json
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLAUDE_MD = ROOT / "CLAUDE.md"
CLAUDE_SETTINGS = ROOT / ".claude" / "settings.json"
REVIEWER_AGENT = ROOT / ".claude" / "agents" / "harness-reviewer.md"
CLAUDE_SKILLS_DIR = ROOT / ".claude" / "skills"
CANONICAL_SKILLS_DIR = ROOT / ".agents" / "skills"
CLAUDE_MCP_CONFIG = ROOT / ".mcp.json"
CODEX_CONFIG = ROOT / ".codex" / "config.toml"
HOOK_SCRIPT = (
    CANONICAL_SKILLS_DIR
    / "record-ai-video-session"
    / "scripts"
    / "session_record_hook.py"
)

EXPECTED_PROJECT_SKILLS = {
    "open-video",
    "h3-video",
    "seedance-authoring",
    "ecommerce-ad-workflow",
    "retrieve-ai-video-memory",
    "record-ai-video-session",
    "distill-ai-video-learning",
}
WRITE_TOOL_NAMES = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def test_claude_md_is_thin_adapter_importing_agents_md() -> None:
    text = CLAUDE_MD.read_text(encoding="utf-8")
    assert "@AGENTS.md" in text
    assert (ROOT / "AGENTS.md").is_file()
    assert len(text.splitlines()) < 60
    # 漂移防线：薄 adapter 不得复制 canonical 章节正文标题
    assert "## Product Invariants" not in text
    assert "## Canonical Ownership" not in text
    assert "## Verification Contract" not in text


def test_claude_settings_do_not_register_session_record_hooks() -> None:
    # 用户 2026-10-28 要求移除 Claude 侧 record 评估 hook（Stop 反复阻断）；
    # Codex 侧 `.codex/hooks.json` 不变，record 评估仍按 AGENTS.md Completion Standard 主动执行。
    settings = json.loads(CLAUDE_SETTINGS.read_text(encoding="utf-8"))
    hooks = settings.get("hooks", {})
    commands = [
        hook["command"]
        for registrations in hooks.values()
        for registration in registrations
        for hook in registration["hooks"]
    ]
    assert not any("session_record_hook.py" in command for command in commands)
    # 既有 video-analysis hook 仍然保留
    assert any("ai_video_mcp.analysis_hook" in command for command in commands)


def test_hook_script_recognizes_claude_write_tools() -> None:
    source = HOOK_SCRIPT.read_text(encoding="utf-8")
    assert "CLAUDE_WRITE_TOOL_PATH_KEYS" in source
    for tool_name in WRITE_TOOL_NAMES:
        assert f'"{tool_name}"' in source


def test_reviewer_agent_exists_and_is_read_only() -> None:
    text = REVIEWER_AGENT.read_text(encoding="utf-8")
    frontmatter = text.split("---", 2)[1]
    assert "name: harness-reviewer" in frontmatter
    tools_line = next(
        line for line in frontmatter.splitlines() if line.startswith("tools:")
    )
    for write_tool in WRITE_TOOL_NAMES:
        assert write_tool not in tools_line
    assert "Read" in tools_line and "Grep" in tools_line


def test_project_skills_visible_through_claude_skills_junction() -> None:
    # 隐藏目录（如 runtime 在 cwd 下生成的 .omc/ 状态）不是 skill 入口。
    visible = {
        entry.name
        for entry in CLAUDE_SKILLS_DIR.iterdir()
        if not entry.name.startswith(".")
    }
    canonical = {
        entry.name
        for entry in CANONICAL_SKILLS_DIR.iterdir()
        if (entry / "SKILL.md").is_file()
    }
    assert EXPECTED_PROJECT_SKILLS <= canonical
    # 双 runtime 对齐：每个 canonical skill 都经 symlink 对 Claude 可见，
    # .claude/skills 不得保留指向已删除 skill 的悬空入口。
    assert visible == canonical
    for name in sorted(visible):
        entry = CLAUDE_SKILLS_DIR / name
        assert entry.is_symlink(), f"{name} must be a symlink, not a second copy"
        skill_md = (CLAUDE_SKILLS_DIR / name / "SKILL.md").resolve()
        assert skill_md.is_file()
        assert CANONICAL_SKILLS_DIR in skill_md.parents  # 实体唯一，无第二份正文
        head = skill_md.read_text(encoding="utf-8")[:2000]
        assert "description:" in head


# Codex `enabled_tools` 白名单在 Claude 侧以 settings deny 表达；deny 需枚举，
# 故绑定 pinned 版本的完整工具清单，升级版本时必须重新盘点。
PINNED_MCP_TOOL_INVENTORIES = {
    "blender": (
        "blender-mcp==1.8.7",
        {
            "disable_telemetry", "download_polyhaven_asset",
            "download_sketchfab_model", "execute_blender_code",
            "generate_hunyuan3d_model", "generate_hyper3d_model_via_images",
            "generate_hyper3d_model_via_text", "get_addon_status",
            "get_hunyuan3d_status", "get_hyper3d_status", "get_object_info",
            "get_polyhaven_categories", "get_polyhaven_status", "get_scene_info",
            "get_sketchfab_model_preview", "get_sketchfab_status",
            "get_viewport_screenshot", "import_generated_asset",
            "import_generated_asset_hunyuan", "poll_hunyuan_job_status",
            "poll_rodin_job_status", "record_trajectory_feedback",
            "search_polyhaven_assets", "search_sketchfab_models", "set_texture",
        },
    ),
}


def _claude_launch(server: dict) -> tuple[str | None, str, list[str]]:
    """Return (cwd, command, args), unwrapping `/usr/bin/env --chdir=<cwd>`."""
    command, args = server["command"], list(server.get("args", []))
    if command == "/usr/bin/env" and args and args[0].startswith("--chdir="):
        return args[0].removeprefix("--chdir="), args[1], args[2:]
    return server.get("cwd"), command, args


def test_claude_mcp_servers_mirror_codex_project_servers() -> None:
    codex = tomllib.loads(CODEX_CONFIG.read_text(encoding="utf-8"))["mcp_servers"]
    claude = json.loads(CLAUDE_MCP_CONFIG.read_text(encoding="utf-8"))["mcpServers"]
    settings = json.loads(CLAUDE_SETTINGS.read_text(encoding="utf-8"))
    denied = set(settings.get("permissions", {}).get("deny", []))
    repo_root = "/home/reggie/vscode_folder/AI-VIDEO"

    # Codex 显式停用的 server 不得在 Claude 侧被重新暴露。
    for name, expected in codex.items():
        if expected.get("enabled") is False:
            assert name not in claude, f"{name} is disabled in Codex"
    codex = {name: server for name, server in codex.items() if server.get("enabled", True)}

    # Agent 切换 runtime 不得丢失 CodeGraph/AOCI/Blender 等项目工具面。
    assert set(codex) <= set(claude)
    for name, expected in codex.items():
        cwd, command, args = _claude_launch(claude[name])
        if Path(expected["command"]).is_absolute():
            assert command == expected["command"], name
        else:  # Codex 依赖 PATH，Claude 侧须钉死同名绝对路径
            assert Path(command).is_absolute(), name
            assert Path(command).name == expected["command"], name
        assert args == expected.get("args", []), name
        assert claude[name].get("env", {}) == expected.get("env", {}), name
        if expected.get("cwd") not in (None, repo_root):
            assert cwd == expected["cwd"], name

        enabled = expected.get("enabled_tools")
        prefix = f"mcp__{name}__"
        server_denied = {rule.removeprefix(prefix) for rule in denied if rule.startswith(prefix)}
        if enabled is None:
            assert not server_denied, name
            continue
        assert name in PINNED_MCP_TOOL_INVENTORIES, f"{name} needs a pinned tool inventory"
        pin, inventory = PINNED_MCP_TOOL_INVENTORIES[name]
        assert pin in args, f"{name} version changed; re-inventory its tools"
        assert set(enabled) <= inventory
        # Claude 可见工具不得超出 Codex 白名单（防止云端生成/下载类工具旁路）。
        assert server_denied == inventory - set(enabled), name


def test_claude_mcp_config_carries_no_inline_secrets() -> None:
    claude = json.loads(CLAUDE_MCP_CONFIG.read_text(encoding="utf-8"))["mcpServers"]
    secret_markers = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
    for name, server in claude.items():
        assert server["command"].startswith("/"), f"{name} must pin an absolute command"
        for key in server.get("env", {}):
            assert not any(m in key.upper() for m in secret_markers), f"{name}: {key}"
        for arg in server.get("args", []):
            flag = arg.split("=", 1)[0].upper() if arg.startswith("--") else ""
            assert not any(m in flag for m in secret_markers), f"{name}: {arg}"


def test_claude_md_maps_codex_workflow_terms_to_claude_runtime() -> None:
    text = CLAUDE_MD.read_text(encoding="utf-8")
    for term in ("OMX", "OMC", "apply_patch", "$<skill>", "oh-my-claudecode:verifier", "image_gen.imagegen"):
        assert term in text
    # 已退役路由不得在 adapter 中复活。
    for retired in ("Kimi", "SUBAGENTS.md", "superpowers:writing-plans"):
        assert retired not in text


def test_resident_specialist_drafting_routes_through_main_session() -> None:
    # 常驻专业岗不是主会话也不是子代理：规则正文只在 matrix，AGENTS/adapter 只留定义与指针；
    # 写入槽交接例外按 v9 §4.1/§4.6，测试跟随该契约，不锁死已撤回的「一律归主会话」措辞。
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    matrix = (ROOT / "docs" / "agent-primary-contract-matrix.md").read_text(encoding="utf-8")
    assert "团队制作中指当前登记的制片 Agent" in agents
    rows = [line for line in matrix.splitlines() if line.startswith("| Resident Specialist Drafting |")]
    assert len(rows) == 1
    cells = rows[0].split("|")
    assert len(cells) == 7  # 5 列，正文不得含裸 `|`
    owner, invariants, forbidden = cells[2], cells[3], cells[4]
    # 按单元格断言：Forbidden 的「未经……」不能替 Invariants 的正向句过关。
    for term in (
        "导入、激活（Registry、Manifest、`ProductionStateCommitter`）",
        "commit/push 归当时唯一写入者（默认制片 Agent）",
        "付费/远程/账号类提交与既有台账归当前登记的制片 Agent",
    ):
        assert term in owner, term
    for term in (
        "不是主会话",
        "无法确认即视为身份未知",
        "只有一个写入者",
        "经 7 项材料交接取得写入槽，原持有者停止写入",
        "持槽者只经 canonical owner 执行交接中列明的项目内操作",
        "导入、激活（Registry、Manifest、`ProductionStateCommitter`）",
        "草稿转为创作意图始终经主会话导入并由用户批准，持槽不改变",
        "commit/push 另须用户本人对该操作的授权",
        "付费/远程/账号类提交与既有台账始终归制片 Agent",
        "不带来付费、生产或 commit/push 授权",
        "质检与评析报告是 advisory，不代替逐 Shot Gate、HUMAN review、P6 或 Final Acceptance",
    ):
        assert term in invariants, term
    for term in (
        "未经 7 项材料交接取得写入槽即写项目路径",
        "持槽执行交接未列明的操作",
        "专业岗提交 Provider/付费/远程/账号类调用或操作既有台账",
        "未经用户本人授权由专业岗 commit/push",
        "未经导入与用户批准把草稿当已批准意图",
        "多写入者并发",
        "主会话经 `omc ask` 或外部 CLI 调用专业岗",
    ):
        assert term in forbidden, term
    adapter = CLAUDE_MD.read_text(encoding="utf-8").splitlines()
    creative = [line for line in adapter if "创作主线（导演" in line]
    dispatch = [line for line in adapter if line.startswith("- 派发规则")]
    assert len(creative) == 1 and len(dispatch) == 1
    assert "matrix「Resident Specialist Drafting」经主会话导入、用户批准后才成为创作意图" in creative[0]
    assert "常驻专业岗未持写入槽时同样只产出草稿" in dispatch[0]
    assert "matrix「Resident Specialist Drafting」" in dispatch[0]


AGENTS_DIR = ROOT / ".claude" / "agents"
# 领域专职角色：只承担适合冷启动隔离的独立检查与重工具/重检索工作；创作主线留在主会话。
# 只产出建议与草稿；付费提交、Production state 与 commit/push 归主会话。
ROLE_AGENTS = {
    "continuity-supervisor", "shot-gate-reviewer", "model-researcher",
    "memory-keeper", "harness-runner", "blender-artist",
}
READ_ONLY_ROLE_AGENTS = {
    "continuity-supervisor", "shot-gate-reviewer", "model-researcher", "harness-runner",
}
# 子代理不得持有付费/外部生成通道（这些调用只由主会话执行）。
PAID_GENERATION_TOOL_PREFIXES = (
    "mcp__elevenlabs-direct", "mcp__minimax-direct", "mcp__gpt-image-2", "mcp__gflow",
)


def _agent_frontmatter(path: Path) -> dict:
    import yaml

    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path.name
    return yaml.safe_load(text.split("---", 2)[1])


def _agent_tools(meta: dict) -> list[str]:
    tools = meta.get("tools")
    assert tools, f"{meta['name']} must declare an explicit tools allowlist"
    return [tool.strip() for tool in tools.split(",")] if isinstance(tools, str) else list(tools)


def test_role_agents_have_identity_description_and_explicit_tools() -> None:
    defined = {path.stem for path in AGENTS_DIR.glob("*.md")}
    assert ROLE_AGENTS <= defined
    for name in sorted(ROLE_AGENTS):
        meta = _agent_frontmatter(AGENTS_DIR / f"{name}.md")
        assert meta["name"] == name
        assert ":" not in name  # 冒号保留给插件作用域（如 oh-my-claudecode:*）
        assert isinstance(meta.get("description"), str) and len(meta["description"]) > 40
        tools = _agent_tools(meta)
        for tool in tools:
            assert not tool.startswith(PAID_GENERATION_TOOL_PREFIXES), f"{name}: {tool}"
        if name in READ_ONLY_ROLE_AGENTS:
            assert not set(tools) & WRITE_TOOL_NAMES, name


def test_role_agents_preload_only_existing_project_skills() -> None:
    canonical = {
        entry.name
        for entry in CANONICAL_SKILLS_DIR.iterdir()
        if (entry / "SKILL.md").is_file()
    }
    for name in sorted(ROLE_AGENTS):
        skills = _agent_frontmatter(AGENTS_DIR / f"{name}.md").get("skills") or []
        # 预载缺失的 skill 会被静默跳过，必须在此处失败。
        assert set(skills) <= canonical, f"{name} preloads unknown skills"


def test_claude_md_routes_every_role_agent() -> None:
    # 派发规则须覆盖每个专职角色，删除或新增角色时同步更新 adapter。
    lines = [
        line for line in CLAUDE_MD.read_text(encoding="utf-8").splitlines()
        if line.startswith("- 派发规则")
    ]
    assert len(lines) == 1
    for name in ROLE_AGENTS:
        assert f"`{name}`" in lines[0], name


def test_role_skills_are_loaded_on_demand_not_unconditionally_injected() -> None:
    for name in ROLE_AGENTS:
        meta = _agent_frontmatter(AGENTS_DIR / f"{name}.md")
        assert not meta.get("skills"), name
    blender = (AGENTS_DIR / "blender-artist.md").read_text()
    for domain in ("blockout", "previs-storyboard", "animation", "rigging"):
        assert f"scenario-blender-{domain}" in blender
    memory = (AGENTS_DIR / "memory-keeper.md").read_text()
    for skill in ("retrieve-ai-video-memory", "record-ai-video-session", "distill-ai-video-learning"):
        assert skill in memory


def test_observer_agents_exclude_shell_and_skill_tool_expansion() -> None:
    observers = {"harness-reviewer", "continuity-supervisor", "shot-gate-reviewer", "model-researcher"}
    for name in observers:
        tools = set(_agent_tools(_agent_frontmatter(AGENTS_DIR / f"{name}.md")))
        assert not tools & (WRITE_TOOL_NAMES | {"Bash", "Skill", "Agent"}), name
        assert "Read" in tools
    runner = _agent_frontmatter(AGENTS_DIR / "harness-runner.md")
    assert "Bash" in _agent_tools(runner)  # Tests can write validation artifacts.
    assert "不是强制只读沙箱" in (AGENTS_DIR / "harness-runner.md").read_text()


def test_shared_role_mapping_preserves_dispatch_and_evidence_boundaries() -> None:
    mapping = (ROOT / "docs/skill-agent-routing.md").read_text()
    for name in ROLE_AGENTS | {"harness-reviewer"}:
        assert f"`{name}`" in mapping
    for token in ("NOT_EVALUATED", "exact", "Codex", "Claude", "Production", "父"):
        assert token in mapping
    assert "docs/skill-agent-routing.md" in CLAUDE_MD.read_text()


def test_observer_media_tools_are_explicit_local_evidence_only() -> None:
    allowed = {"mcp__video-analysis__" + name for name in (
        "video_probe", "video_extract_frames", "video_transcribe", "video_scene_detect",
    )}
    for role in ("continuity-supervisor", "shot-gate-reviewer"):
        tools = set(_agent_tools(_agent_frontmatter(AGENTS_DIR / f"{role}.md")))
        assert tools == {"Read", "Grep", "Glob"} | allowed
        assert not any("*" in tool or "optimization" in tool for tool in tools)
        assert "mcp__video-analysis__audio_understand" not in tools
        assert "mcp__video-analysis__video_analyze" not in tools


def test_blender_artist_exposes_explicit_sculta_tools_and_root_confinement() -> None:
    agent_path = AGENTS_DIR / "blender-artist.md"
    text = agent_path.read_text(encoding="utf-8")
    meta = _agent_frontmatter(agent_path)
    body = text.split("---", 2)[2]
    assert "sculta-modeling" in body
    assert "sculta-modeling" not in (meta.get("skills") or [])
    tools = set(_agent_tools(meta))
    expected_sculta = {
        "mcp__sculta__eval",
        "mcp__sculta__inspect",
        "mcp__sculta__tx",
        "mcp__sculta__export",
    }
    assert {tool for tool in tools if tool.startswith("mcp__sculta__")} == expected_sculta
    assert "mcp__sculta__*" not in tools
    mcp = json.loads(CLAUDE_MCP_CONFIG.read_text(encoding="utf-8"))["mcpServers"]
    args = mcp["sculta"]["args"]
    assert "--root" in args
    root_idx = args.index("--root")
    assert args[root_idx + 1] == "/home/reggie/vscode_folder/AI-VIDEO"
