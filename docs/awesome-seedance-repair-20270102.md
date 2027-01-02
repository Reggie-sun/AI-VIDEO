# Awesome Seedance Fresh Repair Attempt

修复 prompt 已按 GMI 指出的定格、动作力度、声音匹配和结尾问题重写。
repaired Shot 通过了 public bootstrap、dependency graph、QA final-text mapping
和 canonical prepare。

随后创建了 fresh canvas、fresh node 和 fresh attempt。canonical 提交在
reference upload 阶段停止，`ProductionStateCommitter` 已记录
`paid_provider_known_no_effect`，没有进入 provider generation，也没有生成新的
MP4。旧失败 MP4 没有复用。

- project `361b95f1-66c7-4e81-8990-ce6ef4d612da`
- node `node_a1rep202702`
- attempt `awesome-seedance-repair-20270102`
- request `37fa21c8bbaac6ed73a09f307903f47ec81761da9d07476cbd51c2830c617d27`
- evidence `runs/awesome-seedance-repair-20270102/evidence/repair-preflight.json`

因此新的 semantic、GMI 和 HUMAN receipt 不能生成，默认 route 继续 BLOCKED。

## Fresh5 canonical repair

在修好 QA final-text mapping 后，fresh5 使用了新的短 authored prompt，明确要求从
第 0 帧持续肩膀、前臂和呼吸运动，单次轻链声和渐隐结尾。新的 canonical root、画布、
node 和 attempt 均未复用上述失败状态。

- root `runs/awesome-seedance-repair-fresh5-20270102`
- project `8c6c2ad1-4a39-4b70-87eb-99a1f1f03d44`
- node `node_a1rpf705xy`
- attempt `awesome-seedance-repair-fresh5-paid-20270102`
- request hash `044679c6fca53f6fe3a9ac46e88cdfca797e5c3fcaae0275e1d42de70c865aee`
- Shot content hash `afb032b5c8362e948da7beb364e80f60873d922a605d8cfd777f469121f8ce65`
- MP4 `/home/reggie/vscode_folder/AI-VIDEO/runs/awesome-seedance-repair-fresh5-20270102/state/video-generation/fetch/files/c12e1ef78684d7dbf8519c6127de277e4c71ae59675f6350c226e26278b0dd08.mp4`
- MP4 SHA-256 `c12e1ef78684d7dbf8519c6127de277e4c71ae59675f6350c226e26278b0dd08`

Technical semantic evidence passed SHA-256, ffprobe and ffmpeg decode. Gemini audio-understanding
is recorded at `runs/awesome-seedance-repair-fresh5-20270102/evidence/gemini-audio-understanding.json`.
The GMI retry for this exact SHA returned `PASS` at
`runs/awesome-seedance-repair-fresh5-20270102/evidence/gmi-blind-review-retry.json`.
The first GMI invocation was `NOT_EVALUATED` because its runner exited with code 3 and is not
used as the verdict. HUMAN remains `NOT_EVALUATED` until the user completes a 1.0x full watch.

## Fresh6 strict-mapping rerun

A focused regression showed that terminal whitespace must remain fail-closed. The adapter now
allows only positional reference-marker remapping, while authored terminal bytes stay exact.
Fresh6 removed the terminal newline from the authored Shot bytes, resealed the QA mapping, and
reran the full canonical path with another fresh project, node and attempt.

- root `runs/awesome-seedance-repair-fresh6-20270102`
- project `e4295058-f33e-4b9a-bd0f-be4796e0eed5`
- node `node_a1rpf706xy`
- attempt `awesome-seedance-repair-fresh6-paid-20270102`
- request hash `738d9314047007be26bad05ea9a210c04fc9b24ffb1706240d4fb1c367e6a718`
- Shot content hash `0f69535e163273913d78c31f2f56be5fb56ec4cda91617f14e420f581200d072`
- MP4 `/home/reggie/vscode_folder/AI-VIDEO/runs/awesome-seedance-repair-fresh6-20270102/state/video-generation/fetch/files/cb58b4ff92dfca2ff6946355fa6f5ed2d0a9f7460aa122113849fb7c173821fd.mp4`
- MP4 SHA-256 `cb58b4ff92dfca2ff6946355fa6f5ed2d0a9f7460aa122113849fb7c173821fd`

Fresh6 passed canonical prepare, submit, poll and fetch. Technical semantic evidence, Gemini
audio evidence and the GMI PASS receipt are under the fresh6 evidence directory. HUMAN remains
`NOT_EVALUATED`, and the default route remains `BLOCKED_PENDING_HUMAN` until the user watches
this exact fresh6 MP4 at 1.0x.

## HUMAN acceptance

用户已完整 1.0x 有声观看 fresh6 exact MP4 并返回 `GO`。HUMAN receipt 已写入
`runs/awesome-seedance-repair-fresh6-20270102/evidence/human-acceptance.json`，绑定
SHA-256 `cb58b4ff92dfca2ff6946355fa6f5ed2d0a9f7460aa122113849fb7c173821fd`。

`open-video` 当前默认入口已经指向 pinned awesome-seedance canonical workflow，因此本轮
不再创建第二 route 或第二生命周期状态机。Production Manifest 没有裸视频 HUMAN writer，
所以该 receipt 作为现有 QA evidence 保存，未伪造 Manifest/P6 FinalAcceptance 状态。

## Authorized Gemini operator run

The new `gemini-media-operator` skill ran against the same fresh6 MP4 SHA.
Authorized audio execution succeeded and wrote
`runs/awesome-seedance-repair-fresh6-20270102/evidence/gemini-media-operator-20270102/audio-understanding.json`.
The video operator permission bug was fixed by enabling command permission only inside its
isolated temporary media workspace. The exact fresh6 SHA then returned video `PASS` at
`runs/awesome-seedance-repair-fresh6-20270102/evidence/gemini-media-operator-20270102/video-understanding.json`.
A repair proposal with `NO_REPAIR_REQUIRED` and no paid attempt was written at
`runs/awesome-seedance-repair-fresh6-20270102/evidence/gemini-repair-proposal-20270102.json`.
The proposal was re-entered through canonical prepare and returned `CompiledProviderVideoRequest`
with request hash `b41ebb97bc2c595825d692dd07c87cc86341385bc6260c55ccb6f2849beccc6e`.
