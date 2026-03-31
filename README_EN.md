# Hospital Indicator Caliber Conflict Detection and Traceability System

Automatically extracts metrics with identical or similar names from multiple hospital business systems (HIS/EMR/Quality Control/Performance/Finance), compares caliber differences (calculation formulas, data sources, refresh frequencies), and outputs caliber conflict lists and traceability reports — solving the pain point where department heads are troubled by contradictory data.

## Features

### Core Features

- **Multi-Source Data Loading**: Supports CSV, Excel, and JSON format indicator data exported from different systems, with automatic encoding detection (GBK/UTF-8)
- **Intelligent Indicator Matching**: Based on fuzzy matching algorithms to identify metrics with identical/similar names, automatically grouping similar names like "bed occupancy rate" and "bed utilization rate"
- **Caliber Conflict Detection**: Automatically detects numerical differences, supports configurable tolerance thresholds (default ±5%), and evaluates risk levels (High/Medium/Low)
- **Traceability Analysis**: Analyzes possible causes of caliber differences (different calculation formulas, different time windows, different denominator definitions), generating readable analysis text
- **Multiple Output Formats**: Supports JSON structured reports and HTML interactive visualization reports
- **CLI Tool**: Convenient command-line operations, supporting single file, directory, and batch configuration file import

### Problems Solved

- Department heads see inconsistent values for metrics with the same name reported by different systems, unsure which to trust
- IT department spends significant time explaining "why bed occupancy rate differs between HIS and quality control system"
- Hospitals need to整理大量指标口径说明材料 when preparing for evaluations

## Project Structure

```
metric-conflict-detector/
├── data/                    # Sample data directory
├── output/                  # Output report directory
├── src/                     # Source code
│   ├── cli.py              # CLI entry point
│   ├── main.py             # Main process orchestration
│   ├── models.py           # Data models (Indicator, SystemSource, ConflictRecord)
│   ├── loaders/            # Data loaders
│   │   ├── csv_loader.py  # CSV loader
│   │   ├── excel_loader.py # Excel loader
│   │   ├── json_loader.py  # JSON loader
│   │   └── loader_dispatcher.py # Loader dispatcher
│   ├── matching/           # Indicator matching engine
│   │   ├── fuzzy_matcher.py # Fuzzy matching
│   │   └── indicator_grouper.py # Indicator grouping
│   ├── detection/          # Conflict detection
│   │   ├── conflict_detector.py # Caliber difference detection
│   │   └── lineage_analyzer.py # Traceability analysis
│   ├── reports/            # Report generation
│   │   ├── json_reporter.py # JSON report
│   │   └── html_reporter.py # HTML report
│   └── utils/              # Utility functions
│       └── logger.py       # Logging configuration
├── templates/               # HTML templates (Jinja2)
├── examples/                # Example outputs
├── requirements.txt
└── README.md
```

## Example Reports

The project includes pre-generated example reports available in the `examples/` directory:

- [Conflict Detection JSON Report](./examples/conflict_report.json) - Structured conflict data
- [Interactive HTML Report](./examples/conflict_report.html) - Visualized display

After downloading the project, you can directly open the HTML report to view the effect without running the analysis.

## Installation and Dependencies

### Environment Requirements

- Python 3.8 or higher
- Runs on Windows/Linux/macOS

### Installation Steps

```bash
# 1. Clone the project
git clone <repository-url>
cd metric-conflict-detector

# 2. Create a virtual environment (recommended)
python -m venv venv
# Windows activation
venv\Scripts\activate
# Linux/macOS activation
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

### Dependency Description

| Dependency | Version | Purpose |
|------------|---------|---------|
| pandas | >=1.5 | Data processing |
| openpyxl | >=3.0 | Excel file reading |
| xlrd | >=2.0 | Legacy Excel support |
| python-dateutil | >=2.8 | Date parsing |
| rapidfuzz | >=3.0 | Fuzzy string matching |
| jinja2 | >=3.0 | HTML template engine |
| plotly | >=5.0 | Visualization charts |

## Data Preparation Guide

### Supported Formats

The system supports three data file formats: CSV, Excel (.xlsx/.xls), and JSON.

### Field Requirements

Each data file should contain the following fields:

| Field Name | Description | Required | Example |
|------------|-------------|---------|---------|
| Indicator Name | Standard name of the indicator | Yes | Bed Occupancy Rate |
| Indicator Value | Numeric value of the indicator | Yes | 85.5 |
| Source System | Data source system | Yes | HIS System |
| Time Dimension | Data time (year/month/day) | Yes | 2024-01 |

### CSV Format Example

```csv
Indicator Name,Indicator Value,Source System,Time Dimension
Bed Occupancy Rate,85.5,HIS System,2024-01
Average Length of Stay,7.2,HIS System,2024-01
Outpatient Visits,12500,HIS System,2024-01
```

### Excel Format Notes

- Supports .xlsx and .xls formats
- Supports multiple sheets, each sheet can contain an independent indicator set
- Header row is recognized as field names
- Supports merged cell inheritance

### JSON Format Example

```json
{
  "source": "HIS System",
  "indicators": [
    {"name": "Bed Occupancy Rate", "value": 85.5, "period": "2024-01"},
    {"name": "Average Length of Stay", "value": 7.2, "period": "2024-01"}
  ]
}
```

### Data Preparation Notes

1. **Encoding Issues**: CSV files should use UTF-8 encoding to avoid Chinese character garbling
2. **Column Name Matching**: The system automatically recognizes common column name variants (e.g., "indicator name", "metric name", "indicator" are all treated as the same field)
3. **Numeric Format**: Values should be numeric types; percentages should use decimal form (e.g., 85.5 means 85.5%)
4. **Time Format**: Supports common formats like YYYY-MM, YYYY-MM-DD

For detailed format instructions, refer to `data/README.md`.

## CLI Usage Examples

### Basic Usage

```bash
# Run the complete process with sample data
python -m src.cli --input data/ --output output/ --format all

# Generate only JSON report
python -m src.cli --input data/ --output output/ --format json

# Generate only HTML report
python -m src.cli --input data/ --output output/ --format html
```

### Advanced Usage

```bash
# Specify tolerance threshold (numerical difference exceeding this ratio is considered a conflict)
# Threshold 0.1 means ±10%
python -m src.cli --input data/ --output output/ --threshold 0.1 --format html

# Use configuration file for batch import of multi-source data
python -m src.cli --config config.example.yaml --output output/

# View detailed logs
python -m src.cli --input data/ --output output/ --verbose

# Process a single file
python -m src.cli --input data/his_indicators.csv --output output/
```

### Command-Line Arguments

| Argument | Short | Description | Default |
|----------|-------|-------------|---------|
| `--input` | `-i` | Input data file or directory path | Required |
| `--output` | `-o` | Output report directory | output/ |
| `--threshold` | `-t` | Tolerance threshold (0-1), difference exceeding this ratio is considered a conflict | 0.05 |
| `--format` | `-f` | Output format: json/html/all | json |
| `--config` | `-c` | YAML configuration file path | None |
| `--verbose` | `-v` | Show detailed logs | False |
| `--help` | `-h` | Show help information | - |
| `--version` | - | Show version information | - |

### Configuration File Format (config.example.yaml)

```yaml
sources:
  - name: HIS System
    type: csv
    path: data/his_indicators.csv
    description: Hospital Information System Indicators

  - name: Quality Control System
    type: excel
    path: data/qc_indicators.xlsx
    description: Quality Control System Indicators

  - name: Performance System
    type: json
    path: data/perf_indicators.json
    description: Performance Evaluation Indicators

output:
  format: all
  path: output/
  threshold: 0.05
```

## Output Report Interpretation

### JSON Report (conflict_report.json)

Structured data, convenient for program processing or further analysis:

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
      "indicator_name": "Bed Occupancy Rate",
      "systems": ["HIS System", "Quality Control System", "Performance System"],
      "values": [85.5, 82.3, 87.1],
      "max_difference_rate": 0.058,
      "risk_level": "medium",
      "caliber_difference": "Different denominator definitions: HIS uses actual available beds, quality control uses rated beds"
    }
  ]
}
```

### HTML Report (conflict_report.html)

Interactive visualization report, containing:

1. **Conflict Summary Table**: Displays risk levels, difference rates, and number of systems involved for all conflicting indicators
2. **Indicator Detail Cards**: Detailed comparison for each conflicting indicator, including bar charts
3. **Difference Heatmap**: Matrix view, color depth indicates degree of difference
4. **System Coverage Overview**: Pie chart showing number of indicators covered by each system

### Risk Level Description

| Level | Color | Meaning | Recommendation |
|-------|-------|---------|----------------|
| High | Red | Difference rate > 10%, requires key attention | Immediately investigate caliber difference causes |
| Medium | Yellow | Difference rate 5%~10% | Recommend confirming caliber with relevant departments |
| Low | Green | Difference rate < 5% | Within acceptable difference range |

## FAQ

### Q1: What to do if prompted "No indicator data found"?

Check:
1. Whether the file path is correct
2. Whether the file format is supported (CSV/Excel/JSON)
3. Whether the file contains required fields (indicator name, indicator value, source system, time dimension)

### Q2: Indicator names are similar but weren't matched?

The system uses fuzzy matching with a default threshold of 0.8. You can adjust via the `--threshold` parameter or set a custom threshold in the configuration file.

### Q3: HTML report won't open?

Ensure you use a modern browser (Chrome, Firefox, Edge, Safari). Plotly charts in the report require network to load CDN resources.

### Q4: How to handle large numbers of data files?

It is recommended to use the configuration file (`--config`) for batch import; the system will automatically traverse and merge all data.

### Q5: What to do if numeric units are not unified?

The current version requires unifying units during the data preparation phase. Unit auto-conversion is planned for future versions.

### Q6: Which data sources are supported?

Currently supports importing from CSV/Excel/JSON files. Direct database connections for HIS/EMR are planned.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
