# Mis-VLN decision index

Generated from [`ISA.md`](../../ISA.md). This file is navigation only;
ISA remains the sole project-level source of truth. Do not edit rows manually.

Regenerate with:

```bash
bun docs/generate-decision-index.ts
```

| Decision | Date | Status | Subject preview |
|---|---|---|---|
| C-001 | 2026-07-28 | 生效中 | 项目方向只有经过 ShuangYi 明确确认后，才成为项目共识并进入本 ISA。探索性讨论不自动改变 Goal、Criteria、Features 或 Decisions。 |
| C-002 | 2026-07-28 | 生效中 | 以 LaViRA 为 base navigator，手动注入可重复、可控的 mismatch，并比较 normal LaViRA、injected LaViRA、injected LaViRA + n |
| C-003 | 2026-07-28 | 生效中 | Mismatch recovery 的核心是 ask people for help。借鉴 CoIN/AIUTA 的 interaction manager、Continue/Ask/Stop、que |
| C-004 | 2026-07-28 | 生效中 | 对已充分确认的 semantic gap，无法提供新语义的 backtrack/replan 可记录为 not_applicable；feedback 不覆写 original instruction |
| C-005 | 2026-07-28 | 生效中 | 最终目标是 evidence-driven action architecture；当前 milestone 先完成 landmark mismatch 最小闭环，不提前实现完整 EvidenceLe |
| C-006 | 2026-07-28 | 经 C-007 术语修订后生效 | 所有新运行使用统一 output layout：lavira-code/artifacts/runs/<run-id>/。运行入口不得自行构造散落的 root-level output path；统一 |
| C-007 | 2026-07-29 | 生效中 | Experiment 与 Run 是两个独立层级：artifacts/experiments/<EXP-id>/ 保存 protocol、trial index 与聚合结论，artifacts/run |
| C-008 | 2026-07-29 | 生效中 | 在 reconstruction 分支启动 evidence-driven navigation refactor。第一阶段交付为 frozen behavioral baseline、双方确认的 t |
| C-009 | 2026-07-29 | 生效中 | reconstruction target architecture 与 Evidence Envelope Data Contracts v1 已确认。LA/VA 共用顶层 ActionPropos |
| C-010 | 2026-07-29 | 生效中 | Evidence quorum 与 model uncertainty 分开建模。quorum 是针对特定 hypothesis、带 provenance 且可审计的环境证据； entropy 是可选 |
| C-011 | 2026-07-29 | 生效中 | failed patch validation 后，系统继续维护 或 reopen 同一个 instruction_mismatch hypothesis，追加失败 evidence，并向 人类提出逐 |
| C-012 | 2026-07-29 | 生效中 | reconstruction 保留 focused L1 builder， 并提取 L2 RecoveryInteractionWorkflow；historical BeliefSnapshot 通 |
| C-013 | 2026-07-29 | 生效中；refined ISC-27/28 | R3 Selective Enforcement proposal 已整体确认。LA/VA 保持 shadow 且 recommendation_applied=false；Gate 只在 regis |
| C-014 | 2026-07-29 | 生效中 | R3.1 deterministic parity replay protocol 已确认并 precommit。当前代码统一使用三次 clarification answer budget，不为历史 |
| C-015 | 2026-07-29 | 生效中 | R3.3a 只注册一次 live post-recovery operational smoke，不把 Shadow 与 selective-enforced 的 positive path 重复运行 |
| C-016 | 2026-07-29 | 生效中 | R3.3a 唯一有效 live Run reconstruction-r3-live-smoke-02 已完成并通过 independent verifier： 15 个 prefix decisio |
| C-017 | 2026-07-30 | 生效中 | R3 causal audit 已完成，今天的第一项 任务是共同整理 R4。R4 从 review typed terminal-evidence contract 和最小 authority sco |
| C-018 | 2026-07-30 | 生效中 | R4 v1 采用组合式 categorical terminal evidence。landmark_visible、goal_region_identified、 goal_region_reach |
| C-019 | 2026-07-30 | 生效中 | R4 v1 terminal evidence 采用四段式 producer architecture：VisualGoalRegionProducer 只分别识别 landmark 与 requir |
| C-020 | 2026-07-30 | 生效中 | R4 第一实现切片 TerminalContinuityProducer 已作为默认关闭的 experimental Shadow path 完成。仅当 EVIDENCE_GATE.MODE=shad |
| C-021 | 2026-07-30 | 生效中 | R4 第二实现切片 VisualGoalRegionProducer 已完成为显式调用、无 provider side effect 的 L1 producer。输入契约分别携带 landmark v |
| C-022 | 2026-07-30 | 生效中 | R4 第三实现切片采用 H1 strict geometry baseline。GoalRegionProjector 将至少三个有效、非共线 depth samples 投影并 rasterize  |
| C-023 | 2026-07-30 | 生效中 | R4 第四实现切片 TerminalEvidenceAggregator 已完成为显式 L1 derived-evidence seam。 terminal_completion_supported  |
| C-024 | 2026-07-30 | 生效中 | R4 第五实现切片完成 STOP-only authority contract 与 bounded L2 workflow，但尚未接入主循环。 TerminalSelectiveDecisionGa |
| C-025 | 2026-07-30 | 生效中 | R4 runtime configuration 采用独立 EVIDENCE_GATE.MODE=terminal_enforced，不扩展或重定义现有 selective_enforced。该模式保 |
| C-026 | 2026-07-30 | 生效中 | R4 fixed-image VA payload conformance repair 已接受：同一 registered image、修复后的 prompt contract、temperatur |
| C-027 | 2026-07-30 | 生效中 | R4 已通过 RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR-3 验证一次受控、 evidence-conflicting 的 live STOP  |
| C-028 | 2026-07-30 | 生效中 | R4 supported-STOP 正边界的首次 controlled setup 未进入 paired mechanism test。exact goal-position protocol 在任何 |
| C-029 | 2026-07-30 | 生效中 | supported-STOP candidate search 扩展到非 312 episode，但尚未产生可进入 paired Gate test 的 STOP。 按 frozen ranking  |
| C-030 | 2026-07-30 | 生效中 | R4 positive verification loop 的确定性实现缺口已修复。TerminalVerificationRequest 现在作为只读 context 进入后续 LA/VA，缺失 o |
| C-031 | 2026-07-30 | 生效中 | R4 live positive-verification sequence 最终归类为 H3。原始 run 与 prompt-only repair 暴露 VA 在 deferred STOP 后无 |
| C-032 | 2026-07-30 | 生效中 | R4 repair-6 首次接受一个受控 live supported-STOP 完整链路。Run 保持 28/28 frozen prefix；step 252 strict aggregate=c |
| C-033 | 2026-07-30 | 生效中 | 在扩展 instruction ambiguity 与 path infeasibility 之前，先完成并冻结 EvidenceDrivenActionRefactor， 包括 ISC-14.2 e |
| C-034 | 2026-07-30 | 生效中 | EvidenceDrivenActionRefactor 冻结为 stable architecture v1。ISC-14.2 使用版本化 all_canonical_episode_evidenc |
| C-035 | 2026-07-30 | 生效中 | EXP-009 冻结为 ISC-29 的 incorrect-landmark 初步跨场景评估：按 result-blind scene/instruction metadata 从 val_unse |
| C-036 | 2026-07-31 | 生效中 | EXP-009 已完成 30/30 canonical Runs：normal 4/10、injected 2/10、mechanism 2/10，mechanism 相对 injected 为 2  |
| C-037 | 2026-07-31 | 生效中 | EXP-010 注册为 FirstErrorReliabilityRepair 的 mechanism-only live development pilot，固定依次运行 187、765、670。它 |
| C-038 | 2026-07-31 | 生效中 | 第一类错误的效果目标不要求优于 normal，而要求 mechanism 能处理 injected mismatch 且不进一步损害导航。 最终 unseen paired holdout 的停止线为 |
| C-039 | 2026-07-31 | 生效中 | 当前优先完成并逐层审计机制归因链： opportunity → detector → evidence lifecycle → replacement semantics → goal-region  |
| C-040 | 2026-08-02 | 生效中 | EXP-037 以 90/90 Runs 执行完成， 但 primary treatment 标记为 invalid/not delivered：normal-derived replay TODO  |
| C-041 | 2026-08-02 | 生效中 | EXP-038 只重做 30 mechanism Runs。 replay 期间 original landmark 仅用于判断 frozen TODO 是否已经进入 terminal landmar |
| C-042 | 2026-08-02 | 生效中 | ShuangYi 在修改架构前主动结束 EXP-038。Pilot 1 于 episode 670 step 43 中止，0/30 Runs 完成；不完整 artifact 保留但不进入 outcom |
| C-043 | 2026-08-02 | 生效中 | ShuangYi 确认建立统一实验系统。每个 treatment condition 必须由项目 ISA.md 授权、由 protocol 中唯一的 machine-checkable Treatme |
| C-044 | 2026-08-02 | 生效中 | ShuangYi 批准以 EXP-040 取代 delivery-failed 的 EXP-039。共享 normal prefix 的动作、TODO status 与 result 保持冻结，但 r |
| C-045 | 2026-08-02 | 生效中 | ShuangYi 要求 EXP-040 分两级扩量：独立 integration pilot 先验证新 API 与完整 treatment lifecycle；通过后只执行前 3 个 primary  |
| C-046 | 2026-08-02 | 生效中 | EXP-040 在 step 258 已交付 opportunity、activation、question 和 scripted answer，但 500-step outer episode ho |
| C-047 | 2026-08-02 | 生效中 | ShuangYi 指示修复 EXP-041 后继续。EXP-041 的 ep670 pilot 已完整交付 lifecycle，但 ep187 暴露 frozen planner TODO surfa |
| C-048 | 2026-08-03 | 生效中 | ShuangYi 指示实验原始 artifact 只保留 EXP-009、EXP-024、EXP-037 与 EXP-042，作为 Dashboard 的固定四实验 evidence line；其他数 |
| C-049 | 2026-08-03 | 生效中 | ShuangYi 批准统一全局聚合实验契约并取代 C-048 的 Dashboard 横向 evidence-line 展示。每个三条件全局评估必须在 protocol 的 machine-check |
| C-050 | 2026-08-03 | 生效中 | ShuangYi 确认以 EXP-044 检验 Early-Ask 简化机制，并要求机制实验的正式测试最多 5 个 Runs。EXP-044 在独立代码副本中执行：第一次与当前 injected fi |
| C-051 | 2026-08-03 | 实测 | EXP-044 按 C-050 在独立副本启动，并在 primary 前正确停止。ep670 pilot 于 step 211 首次记录 relevant negative、opportunity 与 |
| C-052A | 2026-08-03 | 生效中；原始重复编号 `C-052` | ShuangYi 确认按证据问题将数字实验统一分为三类：mechanism_comparison 使用明确对应的 normal、injected、mechanism 序列判断 treatment de |
| C-052B | 2026-08-03 | 生效中；原始重复编号 `C-052` | ShuangYi 确认以 EXP-045 作为 EXP-044 的实现修复 successor。保持 C-050 的错误注入、Early-Ask 语义、冻结 normal/injected 来源、5  |
| C-053 | 2026-08-03 | 自动实现修复 | EXP-045 pilot 于 step 211 已生成 canonical aggregate 与 active mismatch hypothesis，recovery proposal 亦携带两 |
| C-054 | 2026-08-03 | 生效中 | ShuangYi 确认以 EXP-047 隔离 EXP-046 的检测覆盖与 Ask 后执行效果。保持同一五个 paired units、冻结 EXP-037 normal/injected、Earl |
| C-055 | 2026-08-03 | 实测 | EXP-047 在排除的 ep670 pilot 停止，0/5 primary 创建。step 211 的首个 opportunity/activation/Ask 仍来自自然 vision_fram |
| C-056 | 2026-08-03 | 生效中 | ShuangYi 选择先检验 recovery 方案本身，确认以 EXP-048 在每条路径的 frozen replay 耗尽后第一次 live language decision 强制一次 Ask |
| C-057 | 2026-08-03 | 生效中 | ShuangYi 根据 EXP-048 的 1/5 结果确认以 EXP-049 检验 trusted-answer recovery：oracle replacement 回答一经消费即成为 conf |
| C-058 | 2026-08-04 | 生效中 | ShuangYi 确认后续机制实验统一采用“两级实验制度”。一级是排除于 effectiveness estimate 的最小 integration pilot，只验证 operational co |
| C-059 | 2026-08-04 | 生效中 | ShuangYi 修正 C-058 的一级定义并保留其二级 population-evaluation 制度不变。单个 known-positive lifecycle Run 只属于排除于两级证据的 |
| C-060 | 2026-08-04 19:36 | 生效中 | ShuangYi 确认必须从系统框架解决 EXP-071 暴露的恢复执行失败。stable architecture v1 重新明确为已验证的 Evidence/Authority Subarchit |
| C-061 | 2026-08-04 21:08 | 生效中 | ShuangYi 要求把 unified recovery architecture 复审中新发现的问题整合进 Mistake.md，并持续修复到系统通过全部架构门、可以开始一级实验为止。复审以可复现 |
| C-062 | 2026-08-04 22:12 | 生效中 | ShuangYi 确认把本地完成反例级验证的 unified recovery architecture 同步到 nj-server-2，使用物理 GPU 3 启动新的 EXP-072 一级实验。EX |
| C-063 | 2026-08-04 22:28 | 生效中 | EXP-072 的 pre-night foreground SSH 在首条 ep454 step 166 结束，远端 runner 写出 status=failed、verdict=partial、 |
| C-064 | 2026-08-05 11:16 | 生效中 | ShuangYi 要求修复“远端实验依赖本机 SSH 存活”的重复承诺违约，并重跑 EXP-085 中因 broken pipe 中断的 ep1148。远端 GPU 任务改由 nj-server-2  |
| C-065 | 2026-08-05 12:57 | 生效中 | ShuangYi 确认启动 EXP-087：从所有注册实验和 injection config through EXP-086 均未出现的 val_unseen episode 中，冻结 30 条序列 |
| C-066 | 2026-08-05 19:05 | 生效中 | ShuangYi 根据 EXP-087 的首批 gate 结果确认以 EXP-088 取代其未执行部分，采用严格 3 → 90 两级设计。EXP-087 及其 complete/partial art |
| C-067 | 2026-08-05 19:17 | 实测 | EXP-088 一级三条 mechanism Runs 均由远端 user-systemd 在物理 GPU 0 完整执行，3/3 通过全部 operational、treatment-contract |
| C-068 | 2026-08-05 20:40 | 生效中 | ShuangYi 明确要求在服务器空闲 GPU 上直接启动 30×3。EXP-088、其 0/3 Level-1 结果和未启动 population 状态保持不可变；EXP-089 作为新 succe |
| C-069 | 2026-08-06 10:45 | 生效中 | ShuangYi 要求修复 EXP-089 中 normal/injected observe-only STOP 因空 evidence 被错误授予最终 TODO grounding authori |
| C-070 | 2026-08-06 12:32 | 生效中 | EXP-090 冒烟的 ep531 normal canonical Run 与唯一 technical retry 均在空 evidence STOP 上复现 terminal proposal r |
| C-071 | 2026-08-07 09:40 | 生效中 | ShuangYi 要求诊断 EXP-091 中止原因并继续实验。EXP-091 远端 systemd 实际运行至 2026-08-06 20:53，留下 42 个 canonical Runs、14  |
| C-072 | 2026-08-08 21:17 | 生效中 | ShuangYi 确认整理项目文档并收纳过期材料。ISA.md 继续作为唯一项目级事实来源；C-052A 与 C-052B 是两个原始重复 C-052 条目的稳定消歧别名，不改变其内容、日期或历史效力 |
| C-073 | 2026-08-08 21:30 | 生效中 | ShuangYi 将文档治理入口定名为 lavira-code/docs/MANAGER.md；任何新建、移动、重命名或归档项目文档的工作，开始前必须先阅读该文件并遵循其分类、权威和放置规则。MANA |
| C-074 | 2026-08-08 21:39 | 生效中 | ShuangYi 确认 unresolved positive/negative landmark-evidence conflict 的恢复语义：系统先执行有独立上限的自主验证；仍未消解则通过现有  |
| C-075 | 2026-08-08 21:44 | 生效中，修订 C-074 | ShuangYi 确认 positive/negative landmark quorum 一旦同时成立并形成 unresolved conflict，立即通过现有 query Gate 进入 Ask |
| C-076 | 2026-08-08 21:50 | 生效中 | ShuangYi 确认 immediate-Ask conflict repair 采用轻量 successor 验证，不安排新的 30×3，也不重跑 normal/injected。successo |
| C-077 | 2026-08-08 22:00 | 生效中 | immediate-Ask conflict repair 已按 C-075/C-076 实现并注册为 EXP-093。detector 新增单次 newly_conflicting 边沿；首次正负  |
