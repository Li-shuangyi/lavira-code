# Mis-VLN 新设计模块总览

## 总体目标

构建一套证据驱动、状态统一、权限可审计的导航恢复闭环：

```text
环境观察 → Evidence / Belief → When-to-Ask → 人类回答与目标替换
        → Recovery Navigation → STOP-v2 → Action Transaction → 结果回写
```

## 1. Evidence & Belief

将视觉、语言、几何、人类反馈和动作结果转化为带来源、位置、时间和目标版本的
结构化证据，并维护当前 hypothesis 与 belief snapshot。

**作用：** 让 Ask、导航和 STOP 决策都有可追溯依据。

## 2. When-to-Ask

不在第一次看不到 Landmark 时立即提问，而是在满足 evidence quorum 后触发：

- 至少 3 条负证据；
- 至少 2 种 evidence source；
- 至少 2 个观察位置；
- 目标 TODO 仍 pending，且 route 已推进到相关阶段。

**作用：** 减少过早提问和重复提问。

## 3. Dialogue & Objective Replacement

人类回答生成 structured patch，并原子更新 active instruction、目标 TODO、
objective ID、state version、route version 和 executable objective。旧 route、旧目标
证据与旧 STOP authority 同时失效。

**作用：** 消除“回答已更新、导航仍执行旧目标”的 split-brain 状态。

## 4. Recovery Navigation

根据替换目标执行搜索、backtrack、replan 和 terminal approach，并维护当前 target、
visited waypoints、blocked ledger、移动轨迹、循环检测和 terminal phase。

**作用：** 将人类答案转化为可执行导航，而不只是加入 prompt。

## 5. Historical Landmark Memory（待完善）

记录历史 Landmark、视觉属性、waypoint、pose、bbox/depth 和 provenance。目标纠正后，
检索过去见过的新 Landmark，并返回候选位置重新观察：

```text
历史 observation → replacement 后检索 → revisit → fresh evidence
```

旧记忆只能决定“去哪里重新看”，不能直接授权 grounding 或 STOP。

## 6. STOP-v2 Bounded Verification

模型只能提出 STOP，终端 Gate 才能授权。规则为：

```text
无强矛盾
AND 至少两条支持证据
AND 至少一条为 fresh visual 或 proximity evidence
```

最多进行三次有新证据的验证，并区分 supported、benchmark best-effort、contradicted
和 safe failure。

**作用：** 避免无证据误停和无限终端验证循环。

## 7. Canonical Task State

作为唯一状态所有者，统一管理 objective、TODO、grounding、route、recovery、
navigation target、command/outcome 和 STOP snapshot。

每次 transition 都强制维护 objective、route prerequisites、TODO progress、
grounding 与 terminal authority 的跨字段一致性。TODO completion 必须形成连续的
ordered prefix，调用方不能关闭该 invariant；若同一事务推断前序步骤已经完成，必须
按顺序为每一步提交明确 result，并在 semantic evidence ground 之前保持 provisional。

**作用：** 防止多个模块维护互相冲突的任务状态。

## 8. Action Transaction

每个环境动作必须经过：

```text
Proposal → Gate → Version Check → Command → Dispatch → Matched Outcome
```

STOP 额外绑定 objective、route、state、pose、proposal 和 snapshot digest。状态变化会
使旧授权失效，且不执行 stale action。

**作用：** 保证动作 exactly-once、版本一致且结果可审计。

## 9. Bounded Atomic Visual Verification

导航决策只确定语义 route 和普通导航目标；独立视觉原子判定只回答当前视野中的目标是
`observed`、`not_observed`、`not_testable` 或 `ambiguous`，不能输出导航 action/target、
TODO、Ask 或 STOP。

Coverage Controller 按 canonical objective、landmark、position bucket、heading sector 和
spatial revision 去重观察：

```text
到达 final-landmark frontier
  → 复用当前 waypoint panorama
  → 证据仍不足时，最多一个 LA search region 内的 local next-best view
  → sufficient：回到原导航流程
  → exhausted：Canonical 标记视觉源不可用并结束本次目标尝试
```

该流程不修改 semantic route，不递归增加位置，也不把 unknown 转成负证据。EXP-144 在
冻结三序列上得到 3/3 determinate atomic vision、2/1/2 个位置、1/0/1 次 local NBV、
零 coupled authority、稳定 route 和 Success=2/3；该结果仅限这三条序列。

## 10. Runtime & Harness

LaViRA 主循环负责连接模块与环境，不自行拥有恢复或 STOP 状态。实验由 Harness 经
systemd 监督，锁定协议、源码指纹、资源上限、停止条件和 artifact。

**作用：** 分离机制正确性、导航效果和运行可靠性。

## 当前边界

- When-to-Ask、答案消费和目标替换链已能正确运行。
- STOP-v2 的授权与安全机制已验证。
- Historical Landmark Memory 尚未形成确定性实现。
- EXP-122 之后暴露的 TODO prerequisite split 已在 Canonical Task State 的 install 与
  commit transition 上统一收口，调用方不能选择较弱 invariant。
- EXP-144 已验证三条冻结序列上的 bounded atomic visual Level-1 机制；总体导航收益、
  trigger quality 与 unseen population effectiveness 仍未建立。
- 当前证据尚不能证明总体导航效果或 unseen generalization。
