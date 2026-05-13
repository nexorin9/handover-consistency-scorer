# 护理交班语音与执行记录一致性打分工具

## 项目简介

本工具用于核对护士交班内容与护理系统执行记录之间的一致性，帮助护士长和质控科快速发现交班漏项或执行遗漏。

**输入**：护士交班语音（或文本） + 护理执行记录 CSV
**输出**：一致性评分（百分制）+ 差异说明 + HTML 可视化报告

## 核心功能

- **语音转文本**：支持 Whisper 语音识别，也提供纯文本 fallback
- **护理事件提取**：基于词典和正则从交班文本提取护理事件（翻身、输液、换药等 20+ 类型）
- **时序对齐**：以患者 ID 为主键，滑动窗口（±30 分钟）对齐交班事件与执行记录
- **一致性打分**：提及且执行 +10 分，提及未执行标记，未提及但执行 +5 分
- **HTML 报告**：可视化展示总分仪表盘、时间轴、差异分类图、打分排名

## 目录结构

```
handover-consistency-scorer/
├── .gitignore
├── README.md
├── requirements.txt
├── config.yaml
├── .env.example
├── data/
│   ├── nursing_events.json    # 护理事件词典
│   ├── sample_handover.txt    # 示例交班文本
│   ├── sample_execution_records.csv  # 示例执行记录
│   └── README.md             # 语音测试说明
├── templates/
│   └── report.html.jinja2    # HTML 报告模板
└── src/
    ├── __init__.py
    ├── models.py             # Pydantic 数据模型
    ├── event_extractor.py    # 护理事件提取引擎
    ├── record_loader.py      # 执行记录加载器
    ├── alignment_engine.py   # 时序对齐引擎
    ├── scoring_engine.py     # 一致性打分引擎
    ├── voice_input.py        # 语音转文本（含 Whisper/fallback）
    ├── report_generator.py   # HTML 报告生成器
    ├── llm_explainer.py      # LLM 差异说明（可选）
    ├── config_loader.py      # 配置文件加载器
    ├── logger.py             # 统一日志模块
    └── main.py               # CLI 入口
```

## 安装

```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 配置（如需要 Whisper）
cp .env.example .env
# 编辑 .env 填入 OPENAI_API_KEY 等
```

## 使用方法

### 交互模式

```bash
python -m src.main --interactive
```

### 批处理模式

```bash
python -m src.main --handover data/sample_handover.txt --records data/sample_execution_records.csv --output ./output
```

### 带语音输入

```bash
python -m src.main --voice data/sample_voice.mp3 --records data/sample_execution_records.csv --output ./output
```

## 配置文件说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| window_minutes | 滑动窗口大小（分钟） | 30 |
| scoring_weights.mentioned_and_executed | 提及且执行得分 | 10 |
| scoring_weights.mentioned_not_executed | 提及未执行标记 | 0 |
| scoring_weights.not_mentioned_executed | 未提及但执行说明性加分 | 5 |
| llm_enabled | 是否启用 LLM 差异解释 | false |
| llm_model | LLM 模型名称 | gpt-3.5-turbo |

## 输出示例

```
========================================
  护理交班与执行记录一致性打分报告
========================================
患者ID: P001
总分: 85/100
----------------------------------------
✓ 提及且执行 (6项): 60分
  - 翻身 (10:00)
  - 口腔护理 (10:15)
  - 输液 (10:30)
  - ...
△ 提及但未执行 (1项):
  - 雾化: 护士提到但系统无执行记录
○ 未提及但执行 (1项):
  - 血糖监测: 执行记录有但交班未提及
----------------------------------------
详细差异见: output/report_P001.html
```

## 常见问题（FAQ）

### Q1: 工具支持哪些语音格式？
支持 MP3、WAV、M4A、OGG 格式。如无 Whisper 环境，工具会自动切换到 mock 模式，直接读取已转录的 .txt 文件。

### Q2: 如何调整滑动窗口大小？
编辑 `config.yaml` 中的 `window_minutes` 配置项，或设置环境变量 `WINDOW_MINUTES`。

### Q3: 评分规则是什么？
- 提及且执行：+10 分/项
- 提及但未执行：+0 分（标记为差异）
- 未提及但执行：+5 分/项（说明性加分）
- 总分归一化到百分制

### Q4: 如何启用 LLM 差异解释？
1. 在 `config.yaml` 中设置 `llm.enabled: true`
2. 或设置环境变量 `LLM_ENABLED=true`
3. 配置 LLM API 地址（默认：`http://localhost:11434/v1/chat/completions`）

### Q5: 报告生成在哪里？
默认在 `--output` 指定目录下生成 `handover_consistency_report.html`，可在浏览器中直接打开（CSS/JS 内嵌）。

### Q6: 支持批量分析多个患者吗？
支持。在 `scoring_engine.py` 中使用 `calculate_batch_scores()` 方法即可批量分析并生成科室/病区排名。

### Q7: 日志记录在哪里？
日志默认输出到控制台。如需记录到文件，在 `config.yaml` 中配置 `logging.file` 路径。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |