# GMI fixed-seat interactive handoff

## Purpose

Headless GMI currently returns an empty response because the Bash inspection tool is denied. This handoff keeps the account and media identity fixed while an owner-approved interactive read permission is available.

## Fixed identity

- account seat `agy07`
- home `/home/reggie/.local/share/agy-profiles/agy07`
- model `gemini-4-neon-high`
- no automatic seat switching
- no generation, no retry, no model fallback
- isolated workspace contains only a neutral `candidate.mp4`

## Exact candidate

`/home/reggie/文档/ChatGPT/AI-VIDEO/风格验证总览/city-pilot2/鞋子穿上修复/production/scene1/film.mp4`

Current SHA-256 is `e2f281c427f177f1392ddada113f62afd4c84d229784bb6da31e228cb11766a3`.

## Human-approved diagnostic command

```bash
set -euo pipefail
root="$(mktemp -d /tmp/gmi-agy07-interactive-XXXX)"
cp -- '/home/reggie/文档/ChatGPT/AI-VIDEO/风格验证总览/city-pilot2/鞋子穿上修复/production/scene1/film.mp4' "$root/candidate.mp4"
/home/reggie/vscode_folder/ai-account-hub/scripts/agy-profile.sh \
  '/home/reggie/.local/share/agy-profiles/agy07' \
  --model gemini-4-neon-high \
  --mode plan \
  --add-dir "$root" \
  --prompt-interactive \
  --output-format json \
  -p '只审查这个 exact 视频。你是普通观众，只输出 assembled GMI JSON。不要读取其他文件，不要提出修复建议。' \
  -- "$root/candidate.mp4"
```

The command must stop if the reviewer cannot be limited to the isolated workspace. The resulting response still requires SHA, scope, context, schema and assembled-GMI validation before it can enter any gate.
