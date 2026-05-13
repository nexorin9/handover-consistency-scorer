# Nursing Handover Voice and Execution Record Consistency Scorer

## Project Overview

This tool checks consistency between nurse handover content and nursing system execution records, helping head nurses and quality control departments quickly identify missed handover items or execution omissions.

**Input**: Nurse handover voice (or text) + nursing execution record CSV
**Output**: Consistency score (percentage) + difference explanation + HTML visualization report

## Core Features

- **Voice-to-Text**: Supports Whisper speech recognition, with plain text fallback
- **Nursing Event Extraction**: Extracts nursing events from handover text using dictionary and regex (turning, IV, dressing change, etc. 20+ types)
- **Temporal Alignment**: Uses patient ID as primary key with sliding window (±30 minutes) to align handover events with execution records
- **Consistency Scoring**: Mentioned and executed +10 points, mentioned but not executed flagged, not mentioned but executed +5 points
- **HTML Report**: Visual display of total score dashboard, timeline, difference classification chart, scoring ranking

## Directory Structure

```
handover-consistency-scorer/
├── .gitignore
├── README.md
├── requirements.txt
├── config.yaml
├── .env.example
├── data/
│   ├── nursing_events.json    # Nursing event dictionary
│   ├── sample_handover.txt    # Sample handover text
│   ├── sample_execution_records.csv  # Sample execution records
│   └── README.md             # Voice test instructions
├── templates/
│   └── report.html.jinja2    # HTML report template
└── src/
    ├── __init__.py
    ├── models.py             # Pydantic data models
    ├── event_extractor.py    # Nursing event extraction engine
    ├── record_loader.py      # Execution record loader
    ├── alignment_engine.py   # Temporal alignment engine
    ├── scoring_engine.py     # Consistency scoring engine
    ├── voice_input.py        # Voice-to-text (Whisper/fallback)
    ├── report_generator.py   # HTML report generator
    ├── llm_explainer.py      # LLM difference explanation (optional)
    ├── config_loader.py      # Config file loader
    ├── logger.py             # Unified logging module
    └── main.py               # CLI entry point
```

## Installation

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Configure (if Whisper is needed)
cp .env.example .env
# Edit .env and fill in OPENAI_API_KEY etc.
```

## Usage

### Interactive Mode

```bash
python -m src.main --interactive
```

### Batch Mode

```bash
python -m src.main --handover data/sample_handover.txt --records data/sample_execution_records.csv --output ./output
```

### With Voice Input

```bash
python -m src.main --voice data/sample_voice.mp3 --records data/sample_execution_records.csv --output ./output
```

## Configuration

| Config | Description | Default |
|--------|-------------|---------|
| window_minutes | Sliding window size (minutes) | 30 |
| scoring_weights.mentioned_and_executed | Mentioned and executed score | 10 |
| scoring_weights.mentioned_not_executed | Mentioned but not executed flag | 0 |
| scoring_weights.not_mentioned_executed | Not mentioned but executed explanatory bonus | 5 |
| llm_enabled | Enable LLM difference explanation | false |
| llm_model | LLM model name | gpt-3.5-turbo |

## Output Example

```
========================================
  Nursing Handover and Execution Record Consistency Report
========================================
Patient ID: P001
Total Score: 85/100
----------------------------------------
✓ Mentioned and Executed (6 items): 60 points
  - Turning (10:00)
  - Oral Care (10:15)
  - IV (10:30)
  - ...
△ Mentioned but Not Executed (1 item):
  - Nebulization: Mentioned by nurse but no execution record in system
○ Not Mentioned but Executed (1 item):
  - Blood Glucose Monitoring: In execution record but not mentioned in handover
----------------------------------------
See detailed differences: output/report_P001.html
```

## FAQ

### Q1: What voice formats are supported?
Supports MP3, WAV, M4A, OGG formats. Without Whisper environment, the tool automatically switches to mock mode and directly reads pre-transcribed .txt files.

### Q2: How to adjust sliding window size?
Edit `window_minutes` in `config.yaml`, or set environment variable `WINDOW_MINUTES`.

### Q3: What are the scoring rules?
- Mentioned and executed: +10 points/item
- Mentioned but not executed: +0 points (flagged as difference)
- Not mentioned but executed: +5 points/item (explanatory bonus)
- Total score normalized to percentage

### Q4: How to enable LLM difference explanation?
1. Set `llm.enabled: true` in `config.yaml`
2. Or set environment variable `LLM_ENABLED=true`
3. Configure LLM API address (default: `http://localhost:11434/v1/chat/completions`)

### Q5: Where are reports generated?
By default, `handover_consistency_report.html` is generated in the directory specified by `--output`. Can be opened directly in browser (CSS/JS embedded).

### Q6: Does it support batch analysis for multiple patients?
Yes. Use `calculate_batch_scores()` method in `scoring_engine.py` for batch analysis and department/ward ranking.

### Q7: Where are logs recorded?
Logs are output to console by default. To write to file, configure `logging.file` path in `config.yaml`.