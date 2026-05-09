# DSS — Data Synthesis & Selection Framework

自动生成、校验、评估和筛选 Text-to-SQL 合成数据的完整流水线框架。

## 解决的问题

- Text-to-SQL 标注数据不足
- 复杂 SQL 覆盖不足
- LLM 微调对数据质量敏感

## 核心设计思想

采用 **渐进式 SQL 合成 + 迭代质量优化** 机制：

```
简单SQL → 中等复杂SQL → 高复杂SQL
```

```
SQL合成 → 自动校验 → 失败分析 → 调整Prompt → 再次合成
         ↑_____________________________________________↓
                   Self-Improving Data Engine（闭环迭代）
```

## 项目结构

```
syn_sql/
├── run.py                                 # CLI 入口
├── config.yaml                            # 全局配置
├── requirements.txt                       # 依赖
├── src/
│   ├── types.py                           # 核心数据类型
│   ├── config.py                          # 配置加载器（支持 ${ENV} 环境变量）
│   ├── synthesis/                         # [1] 数据合成模块
│   │   ├── schema_reader.py               #   读取 Spider 数据库 Schema
│   │   ├── prompt_builder.py              #   构建 LLM Prompt（三级难度）
│   │   └── synthesizer.py                 #   合成器（异步 + 增量保存 + 中断保护）
│   ├── validation/                        # [2] 自动校验模块
│   │   ├── syntax_check.py                #   语法校验（sqlparse + 表存在性）
│   │   ├── execute_check.py               #   执行校验（SQLite 实际运行 + 超时）
│   │   └── validator.py                   #   校验编排（双阶段流水线）
│   ├── evaluation/                        # [3] 质量评估模块
│   │   ├── ppl_scorer.py                  #   Perplexity 评分（Qwen2.5-Coder）
│   │   ├── model_scorer.py                #   弱监督评分（RoBERTa + MLP）
│   │   └── evaluator.py                   #   评估编排（分数融合）
│   ├── selection/                         # [4] 数据选择模块
│   │   ├── strategies.py                  #   选择策略（TopK/阈值/分层采样）
│   │   └── selector.py                    #   选择编排
│   └── pipeline/
│       └── runner.py                      # PipelineRunner（全流程编排）
└── utils/
    ├── llm.py                             # OpenAI 兼容 API 客户端（同步/异步）
    └── db.py                              # SQLite 工具函数
```

## 安装

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API 密钥（二选一）
# 方式 A: 环境变量
export OPENAI_API_KEY="your-api-key"

# 方式 B: 直接编辑 config.yaml 中的 api_key
```

## 配置说明 (`config.yaml`)

```yaml
api:
  base_url: "https://api.deepseek.com"        # API 地址（兼容 OpenAI 格式）
  api_key: "${OPENAI_API_KEY}"                # API Key，${ENV} 从环境变量读取
  model: "deepseek-v4-flash"                  # 模型名称
  temperature: 0.7
  max_tokens: 2048

data:
  database_dir: "database/spider_data/spider_data/database"  # Spider 数据库目录
  tables_file: "database/spider_data/spider_data/tables.json" # 表结构标注文件
  output_dir: "output"                          # 输出目录

synthesis:
  rounds: 3                                     # 合成轮次
  samples_per_round: 100                         # 每轮样本数
  difficulty_distribution:                       # 难度分布
    easy: 0.4
    medium: 0.4
    hard: 0.2

validation:
  timeout_seconds: 30                            # SQL 执行超时

evaluation:
  ppl_model: "models/Qwen2.5-Coder-0.5B-Instruct"  # PPL 评分模型
  score_model: "models/roberta-base"                # 质量评分模型
  alpha: 0.5                                        # PPL 融合权重
  beta: 0.5                                         # 模型评分融合权重
  device: "cpu"                                     # cpu / cuda

selection:
  top_k: 1000                                   # 最终选取数量
  threshold: 0.3                                # 评分阈值
  difficulty_ratio:                             # 分层采样比例
    easy: 0.3
    medium: 0.5
    hard: 0.2

seed: 42
log_level: "INFO"
```

## 使用方式

### 运行全流程流水线

```bash
python run.py --pipeline

# 使用自定义配置文件
python run.py --config my_config.yaml --pipeline
```

### 单独运行某个模块

```bash
python run.py --module synthesis      # 仅执行数据合成
python run.py --module validation     # 仅执行校验（需要 synthetic.json 已存在）
python run.py --module evaluation     # 仅执行评估（需要 validated.json 已存在）
python run.py --module selection      # 仅执行选择（需要 scored.json 已存在）
```

### 模块可消融运行

由于各模块通过 JSON 文件串联，你可以用不同的配置多次运行不同模块来消融实验：

```bash
# 仅用 PPL 评分
python run.py --config ppl_only.yaml --module evaluation

# 仅用模型评分
python run.py --config score_only.yaml --module evaluation
```

## 模块详解

### 1. 数据合成模块 (`synthesis/`)

**输入**: 数据库 Schema → **输出**: `output/synthetic.json`

流程：
```
schema_reader: 读取 Spider tables.json + SQLite schema → SchemaInfo
      ↓
prompt_builder: SchemaInfo + 难度等级 + 历史失败记录 → LLM Prompt
      ↓
synthesizer: 调用 LLM API（异步） → 解析 → SyntheticItem[]
      ↓
每攒够 100 条自动写盘                         ← Ctrl+C 安全退出
```


**异步与安全退出**：
- LLM 调用使用 `AsyncOpenAI` 异步客户端
- 每 100 条自动 flush 到磁盘
- `Ctrl+C`（SIGINT）或 `kill`（SIGTERM）时会保存 buffer 中已有数据后退出
- 任何异常退出都会触发数据保存，不丢失已生成数据

### 2. 自动校验模块 (`validation/`)

**输入**: `output/synthetic.json` → **输出**: `output/validated.json`

双阶段校验（前一阶段失败则跳过后续）：

```
┌─ 阶段1: 语法校验 ─────────────────────┐
│  1. 非空检查                           │
│  2. sqlparse AST 解析                  │
│  3. SELECT 语句合法性                  │
│  4. 表名存在性验证（对比 SQLite 实际表）│
└─ 通过 ────────────────────────────────┘
        ↓
┌─ 阶段2: 执行校验 ─────────────────────┐
│  1. SQLite 实际执行 SQL                │
│  2. 捕获运行错误                       │
│  3. 超时保护（默认 30s）               │
└────────────────────────────────────────┘
```

### 3. 质量评估模块 (`evaluation/`)

**输入**: `output/validated.json` → **输出**: `output/scored.json`

两路并行评分：

```
PPL 评分（Qwen2.5-Coder）          模型评分（RoBERTa + MLP）
       ↓                                    ↓
  计算 question                        提取 SQL 特征：
  困惑度 Perplexity                     - SQL 长度
       ↓                                - JOIN 数量
   PPL 越低 → 越自然                    - 嵌套深度
                                        - 表覆盖率
       ↓                                - 子查询/聚合等
  ppl_norm = 1/max(ppl,1)                    ↓
       ↓                                MLP 输出 0~1 分
       ↓                                    ↓
       └────── Score = α×ppl_norm + β×model_score ──────┘
                          ↓
                    final_score: 0~1 (越高越好)
```

### 4. 数据选择模块 (`selection/`)

**输入**: `output/scored.json` → **输出**: `output/selected.json`

组合策略：
1. **阈值过滤**: `final_score >= threshold`
2. **分层采样**: 按 easy/medium/hard 比例抽取
3. **降级**: 过滤后数量不足时回退为 Top-K

## 数据格式

所有模块通过统一的数据格式串联，各阶段在原格式上附加字段：

```python
# synthetic.json / validated.json / scored.json / selected.json
[
  {
    "id": "a1b2c3d4",
    "db_name": "academic",
    "question": "How many authors have published more than 5 papers?",
    "sql": "SELECT author.name, COUNT(*) ...",
    "difficulty": "medium",
    "round": 1,
    # --- 以下由校验模块附加 ---    # ↓ 仅 validated.json+
    "valid": true,
    "error_msg": "",
    "error_type": "",
    # --- 以下由评估模块附加 ---    # ↓ 仅 scored.json+
    "ppl_score": 12.5,
    "model_score": 0.78,
    "final_score": 0.65,
    # --- 以下由选择模块附加 ---    # ↓ 仅 selected.json
    "selection_strategy": "combine"
  }
]
```

## 迭代合成机制

```
Round 1: 合成 → 校验 → 评估 → 选择
                          ↓
Round 2: 分析 Round 1 失败案例 → 调整 Prompt → 合成 → 校验 → 评估 → 选择
                          ↓
Round 3: 分析 Round 2 失败案例 → 调整 Prompt → 合成 → 校验 → 评估 → 选择
```

每轮失败案例（语法错误、执行错误）反馈到 Prompt 中，指导 LLM 避开已知错误模式。

## 场景示例

### 典型工作流

```bash
# 1. 先确认配置正确
python run.py --help

# 2. 试运行单轮合成（将 config.yaml 中 rounds 改为 1）
python run.py --module synthesis

# 3. 检查合成数据质量
cat output/synthetic.json | python -c "import json,sys; d=json.load(sys.stdin); print(f'Generated {len(d)} items')"

# 4. 运行完整流水线
python run.py --pipeline

# 5. 查看最终结果
cat output/selected.json | python -c "
import json, sys
from collections import Counter
data = json.load(sys.stdin)
diffs = Counter(item['difficulty'] for item in data)
print(f'Selected: {len(data)} items')
print(f'By difficulty: {dict(diffs)}')
"
```

### 手动干预某阶段后继续

```bash
# 合成数据不满意 → 手动编辑 output/synthetic.json
# 然后直接从校验开始：
python run.py --module validation
python run.py --module evaluation
python run.py --module selection
```

## 输出文件

| 文件 | 说明 |
|------|------|
| `output/synthetic.json` | 所有轮次合成的原始 SQL 数据 |
| `output/validated.json` | 通过/未通过双阶段校验的标注数据 |
| `output/scored.json` | 带 PPL + 模型质量评分的完整数据 |
| `output/selected.json` | 最终筛选后的高质量训练集 |

## 注意事项

1. **API Key 安全**: 推荐通过环境变量 `OPENAI_API_KEY` 传递密钥，不要硬编码在 config.yaml 中提交到 git
2. **模型加载**: PPL 评分器和模型评分器首次运行时会加载模型到内存（Qwen ~1GB，RoBERTa ~500MB）
3. **设备选择**: 在 `config.yaml` 中设置 `evaluation.device` 为 `"cuda"` 可启用 GPU 加速
4. **中断保护**: 合成阶段 `Ctrl+C` 中断会安全保存当前 buffer 数据，不会丢失已生成内容
5. **增量写入**: 合成每 100 条自动存盘，长时间运行不会因意外中断全部丢失
