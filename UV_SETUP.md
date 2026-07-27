# 使用 uv 配置 LaViRA 环境

本文档说明如何使用 `uv` 代替 Conda，为 LaViRA 创建 Python 3.9 虚拟环境并安装 Habitat-Sim、Habitat-Lab、GroundingDINO 和项目依赖。

> 建议使用分阶段的 `uv pip install`，不要直接使用 `uv sync`。Habitat 0.1.7 使用旧式 `setup.py` 和源码编译流程，不适合一开始统一解析和锁定全部依赖。

## 1. 创建 Python 3.9 虚拟环境

进入项目目录：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
```

安装并固定 Python 3.9：

```bash
uv python install 3.9
uv python pin 3.9
uv venv .venv --python 3.9
```

激活虚拟环境：

```bash
source .venv/bin/activate
```

检查解释器：

```bash
python --version
which python
```

预期使用：

```text
Python 3.9.x
/home/lishuangyi/Mis-VLN/lavira-code/.venv/bin/python
```

## 2. 安装基础编译工具

安装 Python 构建工具：

```bash
uv pip install \
  setuptools==58.5.3 \
  wheel==0.45.1 \
  meson \
  meson-python \
  ninja \
  cmake
```

在 Ubuntu 上安装系统编译依赖：

```bash
sudo apt-get update
sudo apt-get install -y \
  build-essential \
  git \
  cmake \
  libgl1-mesa-dev \
  libegl1-mesa-dev \
  libgles2-mesa-dev \
  libx11-dev \
  libxrandr-dev \
  libxinerama-dev \
  libxcursor-dev \
  libxi-dev
```

## 3. 安装 PyTorch

### NVIDIA GPU（CUDA 12.1）

```bash
uv pip install \
  torch==2.1.0+cu121 \
  torchvision==0.16.0+cu121 \
  torchaudio==2.1.0+cu121 \
  --index-url https://download.pytorch.org/whl/cu121
```

验证 CUDA：

```bash
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.version.cuda)"
```

预期结果类似：

```text
2.1.0+cu121
True
12.1
```

### 无 NVIDIA GPU（CPU 版本）

如果机器没有 NVIDIA GPU，改用：

```bash
uv pip install \
  torch==2.1.0 \
  torchvision==0.16.0 \
  torchaudio==2.1.0 \
  --index-url https://download.pytorch.org/whl/cpu
```

## 4. 编译 Habitat-Sim 0.1.7

把第三方源码放在项目的 `third_party` 目录：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
mkdir -p third_party
cd third_party
```

下载 Habitat-Sim：

```bash
git clone --branch v0.1.7 \
  https://github.com/facebookresearch/habitat-sim.git

cd habitat-sim
uv pip install -r requirements.txt
```

以 headless 模式编译：

```bash
CMAKE_ARGS="-DCMAKE_POLICY_VERSION_MINIMUM=3.5" \
python setup.py install --headless
```

如果构建过程提示找不到虚拟环境中的构建包，可以尝试：

```bash
CMAKE_ARGS="-DCMAKE_POLICY_VERSION_MINIMUM=3.5" \
uv pip install . --no-build-isolation
```

但 Habitat-Sim 0.1.7 的 `--headless` 是自定义 `setup.py` 参数，因此首选仍是：

```bash
python setup.py install --headless
```

验证安装：

```bash
python -c "import habitat_sim; print(habitat_sim.__file__)"
```

## 5. 安装 Habitat-Lab 0.1.7

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code/third_party

git clone --branch v0.1.7 \
  https://github.com/facebookresearch/habitat-lab.git

cd habitat-lab
```

删除旧版 TensorFlow 依赖：

```bash
sed -i '/tensorflow==1\.13\.1/d' \
  habitat_baselines/rl/requirements.txt
```

安装 Habitat-Lab 依赖：

```bash
uv pip install -r requirements.txt
```

Habitat-Lab 0.1.7 使用自定义的 `--all` 参数，因此保留旧式安装命令：

```bash
python setup.py develop --all
```

验证安装：

```bash
python -c "import habitat; print(habitat.__file__)"
python -c "import habitat_baselines; print(habitat_baselines.__file__)"
```

## 6. 安装 GroundingDINO

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code/third_party

git clone https://github.com/IDEA-Research/GroundingDINO.git
cd GroundingDINO

git checkout 57535c5a79791cb76e36fdb64975271354f10251

uv pip install -e . --no-build-isolation
uv pip install \
  "segment-anything @ git+https://github.com/facebookresearch/segment-anything.git"
uv pip install nltk
```

### 优化 phrases2classes

编辑以下文件：

```text
third_party/GroundingDINO/groundingdino/util/inference.py
```

加入导入：

```python
from nltk.metrics import edit_distance
```

将 `phrases2classes` 替换为：

```python
@staticmethod
def phrases2classes(phrases: List[str], classes: List[str]) -> np.ndarray:
    class_ids = []
    for phrase in phrases:
        if phrase in classes:
            class_ids.append(classes.index(phrase))
        else:
            distances = np.array(
                [edit_distance(phrase, class_name) for class_name in classes]
            )
            class_ids.append(np.argmin(distances))
    return np.array(class_ids)
```

## 7. 安装 LaViRA 剩余依赖

返回 LaViRA 根目录：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
```

安装 `requirements.txt`：

```bash
uv pip install \
  -r requirements.txt \
  --no-build-isolation
```

`uv` 默认使用 PEP 517，因此不需要原命令中的 `--use-pep517`。

不要执行：

```bash
uv pip sync requirements.txt
```

`sync` 会卸载不在 `requirements.txt` 中的包，可能删除已经安装的 Habitat、GroundingDINO 或 PyTorch 相关依赖。

## 8. 最终检查

```bash
python - <<'PY'
import sys
import torch
import habitat
import habitat_sim
import groundingdino
import nltk

print("Python:", sys.version)
print("Torch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
print("CUDA build:", torch.version.cuda)
print("Habitat:", habitat.__file__)
print("Habitat-Sim:", habitat_sim.__file__)
print("GroundingDINO:", groundingdino.__file__)
print("NLTK:", nltk.__version__)
PY

uv pip check
```

## 9. 日常使用

进入环境：

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
source .venv/bin/activate
```

退出环境：

```bash
deactivate
```

也可以不激活环境，直接使用：

```bash
uv run python your_script.py
```

## 参考文档

- [uv 安装和管理 Python](https://docs.astral.sh/uv/guides/install-python/)
- [uv 虚拟环境](https://docs.astral.sh/uv/pip/environments/)
- [uv 与 PyTorch](https://docs.astral.sh/uv/guides/integration/pytorch/)
- [uv 与 pip 的兼容差异](https://docs.astral.sh/uv/pip/compatibility/)
