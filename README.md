# 医院指标口径冲突检测与溯源系统

自动从医院多个业务系统（HIS/EMR/质控/绩效/财务）中提取同名或近似指标，比对口径差异（计算公式、数据来源、刷新频率），输出口径冲突清单和溯源报告，解决科主任被矛盾数据困扰的痛点。

## 功能介绍

### 核心功能

- **多源数据加载**：支持 CSV、Excel、JSON 格式从不同系统导出的指标数据，自动识别文件编码（GBK/UTF-8）
- **智能指标匹配**：基于模糊匹配算法识别同名/近似指标，自动将"床位使用率"和"床位利用率"等近似名称归为一组
- **口径冲突检测**：自动检测数值差异，支持配置容忍阈值（默认±5%），评估风险等级（高/中/低）
- **溯源分析**：分析口径差异的可能原因（计算公式不同、时间窗口不同、分母定义不同），生成可读的分析文本
- **多种输出格式**：支持 JSON 结构化报告和 HTML 交互式可视化报告
- **CLI 工具**：命令行便捷操作，支持单文件、目录、批量配置文件导入

### 解决的问题

- 科主任看到不同系统报上来的同名指标数值不一致，不知道该信哪个
- 信息科需要花大量时间解释"为什么HIS和质控系统的床位使用率不一样"
- 医院迎评时需要整理大量指标口径说明材料

## 项目结构

```
metric-conflict-detector/
├── data/                    # 示例数据目录
├── output/                  # 输出报告目录
├── src/                     # 源代码
│   ├── cli.py              # CLI 入口
│   ├── main.py             # 主流程编排
│   ├── models.py           # 数据模型（Indicator、SystemSource、ConflictRecord）
│   ├── loaders/            # 数据加载器
│   │   ├── csv_loader.py  # CSV 加载器
│   │   ├── excel_loader.py # Excel 加载器
│   │   ├── json_loader.py  # JSON 加载器
│   │   └── loader_dispatcher.py # 加载器调度器
│   ├── matching/           # 指标匹配引擎
│   │   ├── fuzzy_matcher.py # 模糊匹配
│   │   └── indicator_grouper.py # 指标分组
│   ├── detection/          # 冲突检测
│   │   ├── conflict_detector.py # 口径差异检测
│   │   └── lineage_analyzer.py # 溯源分析
│   ├── reports/            # 报告生成
│   │   ├── json_reporter.py # JSON 报告
│   │   └── html_reporter.py # HTML 报告
│   └── utils/              # 工具函数
│       └── logger.py       # 日志配置
├── templates/               # HTML 模板（Jinja2）
├── examples/                # 示例输出
├── requirements.txt
└── README.md
```

## 示例报告

项目已预生成示例报告，可在 `examples/` 目录查看：

- [冲突检测JSON报告](./examples/conflict_report.json) - 结构化冲突数据
- [交互式HTML报告](./examples/conflict_report.html) - 可视化展示

下载项目后可直接打开 HTML 报告查看效果，无需运行分析。

## 安装与依赖

### 环境要求

- Python 3.8 或更高版本
- Windows/Linux/macOS 均可运行

### 安装步骤

```bash
# 1. 克隆项目
git clone <repository-url>
cd metric-conflict-detector

# 2. 创建虚拟环境（推荐）
python -m venv venv
# Windows 激活
venv\Scripts\activate
# Linux/macOS 激活
source venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt
```

### 依赖说明

| 依赖库 | 版本 | 用途 |
|--------|------|------|
| pandas | >=1.5 | 数据处理 |
| openpyxl | >=3.0 | Excel 文件读取 |
| xlrd | >=2.0 | 老版本 Excel 支持 |
| python-dateutil | >=2.8 | 日期解析 |
| rapidfuzz | >=3.0 | 模糊字符串匹配 |
| jinja2 | >=3.0 | HTML 模板引擎 |
| plotly | >=5.0 | 可视化图表 |

## 数据准备指南

### 支持的格式

系统支持三种数据文件格式：CSV、Excel（.xlsx/.xls）、JSON。

### 字段要求

每份数据文件应包含以下字段：

| 字段名 | 说明 | 是否必需 | 示例 |
|--------|------|----------|------|
| 指标名称 | 指标的标准名称 | 是 | 床位使用率 |
| 指标数值 | 指标的数值 | 是 | 85.5 |
| 来源系统 | 数据来源系统 | 是 | HIS系统 |
| 时间维度 | 数据时间（年/月/日） | 是 | 2024-01 |

### CSV 格式示例

```csv
指标名称,指标数值,来源系统,时间维度
床位使用率,85.5,HIS系统,2024-01
平均住院日,7.2,HIS系统,2024-01
门诊人次,12500,HIS系统,2024-01
```

### Excel 格式说明

- 支持 .xlsx 和 .xls 格式
- 支持多 Sheet 页，每页可包含独立指标集
- 表头行作为字段名识别
- 支持合并单元格的继承

### JSON 格式示例

```json
{
  "source": "HIS系统",
  "indicators": [
    {"name": "床位使用率", "value": 85.5, "period": "2024-01"},
    {"name": "平均住院日", "value": 7.2, "period": "2024-01"}
  ]
}
```

### 数据准备注意事项

1. **编码问题**：CSV 文件尽量使用 UTF-8 编码，避免中文乱码
2. **列名匹配**：系统会自动识别常见列名变体（如"指标名"、"指标名称"、"指标"都视为同一字段）
3. **数值格式**：数值应为数字类型，百分比请使用小数形式（如 85.5 表示 85.5%）
4. **时间格式**：支持 YYYY-MM、YYYY-MM-DD 等常见格式

详细格式说明请参考 `data/README.md`。

## CLI 使用示例

### 基础用法

```bash
# 使用示例数据运行完整流程
python -m src.cli --input data/ --output output/ --format all

# 仅生成 JSON 报告
python -m src.cli --input data/ --output output/ --format json

# 仅生成 HTML 报告
python -m src.cli --input data/ --output output/ --format html
```

### 高级用法

```bash
# 指定容忍阈值（数值差异超过此比例视为冲突）
# 阈值 0.1 表示 ±10%
python -m src.cli --input data/ --output output/ --threshold 0.1 --format html

# 使用配置文件批量导入多源数据
python -m src.cli --config config.example.yaml --output output/

# 查看详细日志
python -m src.cli --input data/ --output output/ --verbose

# 处理单个文件
python -m src.cli --input data/his_indicators.csv --output output/
```

### 命令行参数说明

| 参数 | 简写 | 说明 | 默认值 |
|------|------|------|--------|
| `--input` | `-i` | 输入数据文件或目录路径 | 必需 |
| `--output` | `-o` | 输出报告目录 | output/ |
| `--threshold` | `-t` | 容忍阈值（0-1），超过此比例视为冲突 | 0.05 |
| `--format` | `-f` | 输出格式：json/html/all | json |
| `--config` | `-c` | YAML 配置文件路径 | None |
| `--verbose` | `-v` | 显示详细日志 | False |
| `--help` | `-h` | 显示帮助信息 | - |
| `--version` | - | 显示版本信息 | - |

### 配置文件格式（config.example.yaml）

```yaml
sources:
  - name: HIS系统
    type: csv
    path: data/his_indicators.csv
    description: 医院信息系统指标

  - name: 质控系统
    type: excel
    path: data/qc_indicators.xlsx
    description: 质量控制系统指标

  - name: 绩效系统
    type: json
    path: data/perf_indicators.json
    description: 绩效考核指标

output:
  format: all
  path: output/
  threshold: 0.05
```

## 输出报告解读

### JSON 报告（conflict_report.json）

结构化数据，便于程序处理或进一步分析：

```json
{
  "summary": {
    "total_indicators": 15,
    "conflict_count": 3,
    "systems_count": 3,
    "high_risk_count": 1,
    "medium_risk_count": 1,
    "low_risk_count": 1
  },
  "conflicts": [
    {
      "indicator_name": "床位使用率",
      "systems": ["HIS系统", "质控系统", "绩效系统"],
      "values": [85.5, 82.3, 87.1],
      "max_difference_rate": 0.058,
      "risk_level": "medium",
      "caliber_difference": "分母定义不同：HIS使用实际开放床位，质控使用额定床位"
    }
  ]
}
```

### HTML 报告（conflict_report.html）

交互式可视化报告，包含：

1. **冲突摘要表格**：显示所有冲突指标的风险等级、差异率、涉及系统数
2. **指标详情卡片**：每个冲突指标的详细对比，包含柱状图
3. **差异热力图**：矩阵视图，颜色深浅表示差异程度
4. **系统覆盖度概览**：饼图显示各系统覆盖的指标数量

### 风险等级说明

| 等级 | 颜色 | 含义 | 建议 |
|------|------|------|------|
| 高（high） | 红色 | 差异率 > 10%，需重点关注 | 立即核查口径差异原因 |
| 中（medium） | 黄色 | 差异率 5%~10% | 建议与相关部门确认口径 |
| 低（low） | 绿色 | 差异率 < 5% | 可接受差异范围内 |

## 常见问题

### Q1: 提示"未找到指标数据"怎么办？

检查：
1. 文件路径是否正确
2. 文件格式是否为支持的格式（CSV/Excel/JSON）
3. 文件是否包含必需字段（指标名称、指标数值、来源系统、时间维度）

### Q2: 指标名称相似但没有被匹配？

系统使用模糊匹配，阈值默认 0.8。可以通过 `--threshold` 参数调整，或在配置文件中设置自定义阈值。

### Q3: HTML 报告无法打开？

确保使用现代浏览器（Chrome、Firefox、Edge、Safari）。报告中的 Plotly 图表需要网络加载 CDN 资源。

### Q4: 如何处理大量数据文件？

建议使用配置文件（`--config`）批量导入，系统会自动遍历并合并所有数据。

### Q5: 数值单位不统一怎么办？

目前版本需要在数据准备阶段统一单位。计划未来版本支持单位自动转换。

### Q6: 支持哪些数据源？

当前支持从 CSV/Excel/JSON 文件导入。HIS/EMR 等数据库直连功能在规划中。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8qaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
