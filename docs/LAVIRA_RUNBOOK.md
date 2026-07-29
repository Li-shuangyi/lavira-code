# LaViRA 本地运行手册

本文档适用于当前仓库和本机环境：

- 项目目录：`/home/lishuangyi/Mis-VLN/lavira-code`
- Python 环境：项目内的 `.venv`
- GPU：NVIDIA RTX 3060 Laptop，6 GB 显存
- 评测集：R2R-CE `val_unseen`，共 100 个 episodes
- 建议并发数：`1`

## 1. 启动前检查

进入项目目录：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
```

激活环境：

```bash
source ./activate_env.sh
```

检查 GPU：

```bash
nvidia-smi
```

检查 API 配置文件：

```bash
ls -la .env.r2r
```

`.env.r2r` 至少需要包含：

```bash
LA_API_KEY=...
LA_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LA_MODEL_NAME=qwen3.7-plus

VA_API_KEY=...
VA_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
VA_MODEL_NAME=qwen3-vl-32b-instruct
```

不要把 `.env.r2r`、API Key 或带有 Key 的终端输出提交到 Git。

## 2. 首次运行前必须调整的配置

### 2.1 将并发数改为 1

打开 `eval_scripts/r2r.sh`，把：

```bash
--nprocesses 4
```

改为：

```bash
--nprocesses 1
```

每个 worker 都会在 GPU 上各加载一套 Habitat、GroundingDINO 和 SAM。当前 6 GB GPU 只能稳定运行一个 worker；使用 2 或 4 个 worker 会触发 CUDA OOM。

### 2.2 取消两小时超时

`run_mp.py` 当前包含：

```python
results = result.get(timeout=7200)
```

`7200` 秒等于两小时。单进程完成 100 个 episodes 通常远超两小时，达到该限制后主进程会输出：

```text
Error occurred:
All processes terminated
```

若要完整跑完评测，把它改为：

```python
results = result.get()
```

这样主进程会一直等待 worker 完成，不再因固定时限终止。

## 3. 启动 LaViRA

### 3.1 前台启动

适合首次测试和直接观察输出：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
source ./activate_env.sh
./eval_scripts/run_r2r.sh
```

`run_r2r.sh` 会：

1. 读取项目根目录的 `.env.r2r`。
2. 检查六个模型环境变量是否都已设置。
3. 清理 `httpx` 不支持的 `socks://` 类型 `ALL_PROXY`。
4. 调用 `eval_scripts/r2r.sh`。
5. 创建时间戳实验 ID，例如 `0726-134723`。
6. 将终端输出同时写入
   `artifacts/runs/<实验ID>/logs/console.log`。

前台模式下关闭终端可能终止评测，不适合长时间运行。

### 3.2 推荐：后台启动

用独立进程组启动，即使关闭当前终端也能继续运行：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
mkdir -p logs
setsid nohup bash -lc 'cd /home/lishuangyi/Mis-VLN/lavira-code && source ./activate_env.sh && ./eval_scripts/run_r2r.sh' \
  > logs/lavira-launcher.log 2>&1 < /dev/null &
echo $! > logs/lavira.pid
```

查看保存的进程组 ID：

```bash
cat logs/lavira.pid
```

启动脚本还会创建本次实验自己的日志，例如：

```text
logs/0726-134723.log
```

`logs/lavira-launcher.log` 是启动器日志；带时间戳的文件才是具体实验日志。

## 4. 查看运行状态

查看 LaViRA 主进程：

```bash
ps -ef | grep '[r]un_mp.py'
```

查看主进程和 multiprocessing worker：

```bash
ps -ef | grep -E '[r]un_mp.py|multiprocessing.spawn|resource_tracker'
```

查看 GPU 占用：

```bash
nvidia-smi
```

正常单进程运行时，通常会看到一个 Python worker 占用约 2 GB 显存。等待云端模型 API 返回时 GPU 利用率可能为 0%，这不一定表示卡死。

查看最新实验日志文件：

```bash
ls -lt logs/*.log | head
```

实时跟踪最新日志：

```bash
tail -f "$(ls -t logs/[0-9]*.log | head -1)"
```

只看最近 100 行：

```bash
tail -100 "$(ls -t logs/[0-9]*.log | head -1)"
```

查看完成进度：

```bash
grep -aE '[0-9]+%\|' "$(ls -t logs/[0-9]*.log | head -1)" | tail
```

查看错误：

```bash
grep -aE 'API Call error|failed with error|CUDA.*out of memory|Error occurred|Traceback' \
  "$(ls -t logs/[0-9]*.log | head -1)" | tail -50
```

## 5. 终止 LaViRA

### 5.1 终止前台任务

在运行 LaViRA 的终端按：

```text
Ctrl+C
```

然后检查是否还有遗留 worker：

```bash
ps -ef | grep -E '[r]un_mp.py|multiprocessing.spawn|resource_tracker'
```

### 5.2 终止按本文后台方式启动的任务

向整个独立进程组发送 `SIGTERM`：

```bash
kill -TERM -- "-$(cat logs/lavira.pid)"
```

等待几秒后检查：

```bash
ps -ef | grep -E '[r]un_mp.py|multiprocessing.spawn|resource_tracker'
nvidia-smi
```

确认退出后删除过期 PID 文件：

```bash
rm logs/lavira.pid
```

不要只杀 `run_mp.py` 的父进程而忽略 worker。遗留的 `multiprocessing.spawn` 进程会继续占用 GPU，导致下一次启动 CUDA OOM。

### 5.3 没有 PID 文件时

先找到进程：

```bash
ps -ef | grep -E '[r]un_mp.py|multiprocessing.spawn|resource_tracker'
```

先对 `run_mp.py` 主进程发送 `SIGTERM`：

```bash
kill -TERM <run_mp.py的PID>
```

若子进程没有随主进程退出，再对列表中的 LaViRA `multiprocessing.spawn` 和 `resource_tracker` PID 发送 `SIGTERM`。不要误杀其他 Python 任务。

最终应确认 `nvidia-smi` 中不再显示 LaViRA Python 进程。

## 6. 日志和输出目录

### 6.1 主终端日志

```text
artifacts/runs/<实验ID>/logs/console.log
```

包含：

- 实验 ID、配置、进程数和 GPU 分配。
- 数据集 split、总 episode 数和 worker 分配。
- Habitat-Sim、EGL、场景和 navmesh 初始化信息。
- 当前 `episode:<id>, step:<n>`。
- Language Action 模型的提示词、JSON 回复和推理耗时。
- Vision Action 模型的提示词、JSON 回复、目标框和推理耗时。
- 每次 API 调用的输入、输出和总 Token 数。
- waypoint、回溯决策、碰撞及导航状态。
- 每个 episode 完成后的指标。
- API、CUDA、模型权限、数据或进程异常。

日志不会主动打印 `.env.r2r` 中的 API Key，但会记录模型名称、提示词和模型回复。

### 6.2 Habitat/worker 日志

```text
data/logs/running_log/
```

主要包括 Habitat logger 和每个 worker 的独立日志，适合定位 worker 初始化或异常。

### 6.3 Episode 指标 checkpoint

```text
artifacts/runs/<实验ID>/metrics/stats_ep_ckpt_val_unseen_r0_w1.json
```

`r0` 表示 worker/local rank 0，`w1` 表示总 worker 数为 1。文件在每个 episode 完成并计算指标后重写，因此异常退出前已经完成的 episode 指标通常仍会保留。

每个 episode 保存以下指标：

- `steps_taken`：执行步数。
- `distance_to_goal`：结束位置到目标的距离。
- `success`：结束时距离目标不超过 3 米则为 1。
- `oracle_success`：路径中任一时刻曾进入目标 3 米范围则为 1。
- `path_length`：实际导航路径长度。
- `spl`：Success weighted by Path Length。
- `ndtw`：预测路径与 ground-truth 路径的归一化 DTW。
- `sdtw`：成功率约束下的 nDTW。

全部 worker 正常结束后还会生成：

```text
artifacts/runs/<实验ID>/metrics/stats_ckpt_val_unseen.json
```

这是所有已完成 episodes 的平均指标。

### 6.4 模型用量统计

worker 正常完成全部任务后会生成：

```text
artifacts/runs/<实验ID>/metrics/model_usage_stats_val_unseen_r0_w1.json
artifacts/runs/<实验ID>/metrics/merged_model_usage_stats_val_unseen.json
```

包含 Language Action 和 Vision Action 模型各自的：

- API 调用次数。
- 输入 Token。
- 输出 Token。
- 总 Token。

若进程在全部 episodes 结束前被终止，最终模型用量文件可能不会生成；调用过程中的累计值仍可在主日志中看到。

### 6.5 RGB 和 waypoint 图像

```text
artifacts/runs/<实验ID>/images/<episode_id>/
```

其中可能包含逐步 RGB 图像以及：

```text
artifacts/runs/<实验ID>/images/<episode_id>/waypoints/waypoint_<编号>_step<步数>/
```

这些图像用于视觉模型观察、导航决策、调试和后续可视化。长时间评测会占用较多磁盘空间。

## 7. Episode 数据流

```text
val_unseen.json.gz
  │  读取 episode_id、场景、起点和自然语言指令
  ▼
run_mp.py
  │  按 episode_ids[i::nprocesses] 分配给 worker
  ▼
worker / LaViRA trainer
  │
  ├─ Habitat-Sim 加载 MP3D 场景、navmesh、RGB 和深度传感器
  ├─ GroundingDINO + SAM 进行目标检测/语义分割
  ├─ Semantic Mapping 将 RGB-D、位姿和检测结果写入语义地图
  ├─ Language Action 模型判断方向、进度或是否回溯
  ├─ Vision Action 模型选择视觉目标、bbox 或 STOP
  ├─ 导航策略将目标转换为 MOVE_FORWARD / TURN_LEFT / TURN_RIGHT
  └─ 循环执行，直到 STOP、episode 完成或达到最大 300 步
  ▼
val_unseen_gt.json.gz
  │  提供 ground-truth 路径
  ▼
计算 success / SPL / nDTW / SDTW 等指标
  ▼
stats_ep_ckpt_*.json
  │  每完成一个 episode 即保存一次
  ▼
全部 episodes 正常结束
  ├─ 汇总平均指标 stats_ckpt_val_unseen.json
  └─ 汇总模型 Token 用量 merged_model_usage_stats_val_unseen.json
```

具体输入文件：

```text
data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz
data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen_gt.json.gz
```

场景数据来自：

```text
data/scene_datasets/mp3d/
```

每个 episode 的核心循环是：

1. Habitat 返回 RGB、深度、位姿、当前指令和导航测量值。
2. 本地视觉模型构建或更新语义地图。
3. 在关键步骤保存四方向全景和 waypoint。
4. Language Action 模型根据指令、历史和全景选择大方向。
5. Vision Action 模型根据当前图像选择目标区域和 bbox，或决定 STOP。
6. 本地策略根据地图规划短期动作并驱动模拟器。
7. 重复以上流程，直至 episode 结束。
8. 使用实际轨迹和 ground-truth 轨迹计算指标并立即写入 checkpoint。

## 8. 常见故障

### CUDA out of memory

症状：

```text
torch.cuda.OutOfMemoryError
CUDA error: out of memory
```

处理：

1. 确认 `--nprocesses 1`。
2. 用 `ps` 检查是否存在旧 worker。
3. 用 `nvidia-smi` 检查显存。
4. 停止遗留进程后重新启动。

### `401 invalid_api_key`

API Key 与 Base URL 不匹配，或 Key 无效。百炼模型应使用对应区域/工作空间的百炼 Key。

### `403 access_denied`

Key 有效，但没有指定模型权限。更换已授权模型，或在百炼控制台为当前工作空间开通模型。

### `404 model_not_found`

模型 ID 错误、大小写错误、模型已下线，或当前区域没有该模型。

### `429`

请求频率、Token 或账户额度不足。程序当前会每 30 秒递归重试，因此长期 429 会表现为进程仍在但进度不动。

### `Unknown scheme for proxy URL socks://...`

应通过 `eval_scripts/run_r2r.sh` 启动；该包装脚本会清理 `httpx` 不支持的 `socks://` `ALL_PROXY`。

### 两小时后出现 `All processes terminated`

确认已将 `run_mp.py` 中的：

```python
result.get(timeout=7200)
```

改为：

```python
result.get()
```

## 9. 关于中断后续跑

当前代码会保存已完成 episode 的指标，但新启动时仍从数据集完整 episode 列表开始分配，并不会自动读取旧 checkpoint 跳过已完成项。

因此：

- checkpoint 能保住已经计算出的指标；
- 直接重新启动会创建新的实验 ID；
- 它不会自动从 12/100 接着跑第 13 个；
- 若需要真正断点续跑，需要在 `run_mp.py` 分配 episode 前读取 checkpoint，并从 `episode_ids` 中排除已完成 ID。
