"""
医院指标口径冲突检测与溯源系统 - 主流程编排
实现CLI主流程：加载数据 → 指标匹配 → 冲突检测 → 溯源分析 → 输出报告
"""

import logging
import os
import sys
from pathlib import Path
from typing import Dict, Any, Optional, List

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def setup_output_dir(output_dir: str) -> bool:
    """
    创建输出目录

    Args:
        output_dir: 输出目录路径

    Returns:
        是否成功
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        # 创建子目录
        os.makedirs(os.path.join(output_dir, "logs"), exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"创建输出目录失败: {e}")
        return False


def run_analysis(
    input_path: str,
    output_dir: str = "output",
    threshold: float = 0.05,
    match_threshold: float = 0.8,
    output_format: str = "all",
    log_level: str = "INFO",
    verbose: bool = False,
    quiet: bool = False,
    config_file: Optional[str] = None,
    overwrite: bool = False
) -> Dict[str, Any]:
    """
    运行完整的指标冲突检测分析流程

    Args:
        input_path: 输入数据文件或目录路径
        output_dir: 输出报告目录
        threshold: 数值差异容忍阈值（百分比）
        match_threshold: 指标名模糊匹配阈值（0-1）
        output_format: 输出格式 (json/html/all)
        log_level: 日志级别
        verbose: 是否显示详细日志
        quiet: 是否静默模式
        config_file: 配置文件路径（可选）
        overwrite: 是否覆盖已有输出

    Returns:
        分析结果字典，包含：
        - success: 是否成功
        - total_indicators: 总指标数
        - conflict_count: 冲突指标数
        - system_count: 涉及系统数
        - output_files: 输出文件列表
        - error: 错误信息（若有）
    """
    # 配置日志级别
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logging.getLogger().setLevel(numeric_level if verbose else logging.INFO)

    result = {
        "success": False,
        "total_indicators": 0,
        "conflict_count": 0,
        "system_count": 0,
        "output_files": [],
        "error": None
    }

    try:
        # 1. 创建输出目录
        if not setup_output_dir(output_dir):
            result["error"] = "无法创建输出目录"
            return result

        # 2. 加载数据
        if not quiet:
            print("[1/5] 加载数据...")

        from src.loaders.loader_dispatcher import LoaderDispatcher
        from src.utils.config_loader import ConfigLoader
        from src.models import Indicator, DataType, RefreshFrequency

        dispatcher = LoaderDispatcher()
        indicators = []

        # 根据是否有配置文件决定加载方式
        if config_file:
            # 从配置文件加载多源数据
            config_loader = ConfigLoader()
            if not config_loader.load(config_file):
                result["error"] = f"配置文件加载失败: {config_file}"
                return result

            # 验证配置
            valid, errors = config_loader.validate()
            if not valid:
                result["error"] = f"配置文件验证失败: {'; '.join(errors)}"
                return result

            # 获取配置文件所在目录，用于解析相对路径
            config_dir = Path(config_file).parent

            # 从各数据源加载指标
            for source in config_loader.get_sources():
                # 处理相对路径
                source_path = Path(source.path)
                if not source_path.is_absolute():
                    source_path = config_dir / source_path

                if not source_path.exists():
                    logger.warning(f"数据源路径不存在，跳过: {source_path}")
                    continue

                # 加载数据
                loaded = dispatcher.load_file(str(source_path))
                if loaded:
                    # 为每个指标附加配置中的元数据
                    for ind in loaded:
                        ind.source_system = source.name
                        if source.definition:
                            ind.definition = source.definition
                        if source.formula:
                            ind.formula = source.formula
                        if source.description:
                            ind.metadata["source_description"] = source.description
                        if source.unit:
                            ind.unit = source.unit
                        # 解析刷新频率
                        try:
                            ind.refresh_frequency = RefreshFrequency(source.refresh_frequency)
                        except ValueError:
                            pass

                    indicators.extend(loaded)
                    if not quiet:
                        print(f"  - 加载 {source.name}: {len(loaded)} 个指标")

            if not quiet and config_loader.get_sources():
                print(f"  - 共加载 {len(indicators)} 个指标，来自 {len(config_loader.get_sources())} 个数据源")
        else:
            # 直接从文件/目录加载
            input_p = Path(input_path)
            if input_p.is_file():
                indicators = dispatcher.load_file(str(input_p))
            elif input_p.is_dir():
                indicators = dispatcher.load_directory(str(input_p))
            else:
                result["error"] = f"输入路径无效: {input_path}"
                return result

        if not indicators:
            result["error"] = "未加载到任何指标数据"
            return result

        result["total_indicators"] = len(indicators)

        # 统计系统数
        systems = set(ind.source_system for ind in indicators)
        result["system_count"] = len(systems)

        if not quiet:
            print(f"  - 加载完成: {len(indicators)} 个指标，来自 {len(systems)} 个系统")

        # 3. 指标匹配与分组
        if not quiet:
            print("[2/5] 指标匹配与分组...")

        from src.matching.fuzzy_matcher import FuzzyMatcher
        from src.matching.indicator_grouper import IndicatorGrouper

        # 将阈值从0-1转换为0-100
        similarity_threshold = match_threshold * 100

        fuzzy_matcher = FuzzyMatcher(threshold=similarity_threshold)
        grouper = IndicatorGrouper(fuzzy_matcher=fuzzy_matcher, similarity_threshold=similarity_threshold)
        groups = grouper.group_indicators(indicators)

        if not quiet:
            print(f"  - 分组完成: {len(groups)} 个指标组")
            cross_system = len(grouper.get_cross_system_groups())
            print(f"  - 跨系统指标组: {cross_system} 个")

        # 4. 冲突检测
        if not quiet:
            print("[3/5] 检测口径冲突...")

        from src.detection.conflict_detector import ConflictDetector, DetectionConfig

        # 将阈值从0-1转换为百分比数值
        config = DetectionConfig(threshold=threshold * 100)
        detector = ConflictDetector(config=config)
        conflicts = detector.detect(groups)

        result["conflict_count"] = len(conflicts)

        if not quiet:
            stats = detector.get_statistics()
            print(f"  - 检测完成: {len(conflicts)} 个冲突")
            print(f"    - 高风险: {stats['by_risk_level'].get('high', 0)}")
            print(f"    - 中风险: {stats['by_risk_level'].get('medium', 0)}")
            print(f"    - 低风险: {stats['by_risk_level'].get('low', 0)}")

        # 5. 溯源分析
        if not quiet:
            print("[4/5] 溯源分析...")

        from src.detection.lineage_analyzer import LineageAnalyzer

        analyzer = LineageAnalyzer()
        analyzer.analyze_batch(conflicts)

        if not quiet:
            print(f"  - 分析完成: {len(conflicts)} 条溯源记录")

        # 6. 生成报告
        if not quiet:
            print("[5/5] 生成报告...")

        output_files = []

        if output_format in ("json", "all"):
            json_file = _generate_json_report(conflicts, groups, output_dir, overwrite)
            if json_file:
                output_files.append(json_file)
                if not quiet:
                    print(f"  - JSON报告: {json_file}")

        if output_format in ("html", "all"):
            html_file = _generate_html_report(conflicts, groups, output_dir, overwrite)
            if html_file:
                output_files.append(html_file)
                if not quiet:
                    print(f"  - HTML报告: {html_file}")

        result["output_files"] = output_files
        result["success"] = True

        return result

    except Exception as e:
        logger.exception("分析过程出错")
        result["error"] = str(e)
        return result


def _generate_json_report(
    conflicts: List[Any],
    groups: List[Any],
    output_dir: str,
    overwrite: bool
) -> Optional[str]:
    """生成JSON格式报告"""
    try:
        from src.reports.json_reporter import JsonReporter

        output_path = os.path.join(output_dir, "conflict_report.json")

        # 检查文件是否已存在
        if os.path.exists(output_path) and not overwrite:
            logger.warning(f"文件已存在，跳过: {output_path}")
            return None

        reporter = JsonReporter()
        reporter.generate(conflicts, groups, output_path)

        return output_path
    except ImportError:
        # 如果报告模块不存在，使用内置方法生成
        return _generate_json_report_fallback(conflicts, groups, output_dir)


def _generate_json_report_fallback(
    conflicts: List[Any],
    groups: List[Any],
    output_dir: str
) -> Optional[str]:
    """生成JSON格式报告（内置实现）"""
    import json
    from datetime import datetime

    output_path = os.path.join(output_dir, "conflict_report.json")

    report = {
        "report_info": {
            "title": "医院指标口径冲突检测报告",
            "generated_at": datetime.now().isoformat(),
            "total_conflicts": len(conflicts),
            "total_groups": len(groups)
        },
        "conflicts": [c.to_dict() for c in conflicts],
        "groups": [g.to_dict() for g in groups]
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return output_path


def _generate_html_report(
    conflicts: List[Any],
    groups: List[Any],
    output_dir: str,
    overwrite: bool
) -> Optional[str]:
    """生成HTML格式报告"""
    try:
        from src.reports.html_reporter import HtmlReporter

        output_path = os.path.join(output_dir, "conflict_report.html")

        # 检查文件是否已存在
        if os.path.exists(output_path) and not overwrite:
            logger.warning(f"文件已存在，跳过: {output_path}")
            return None

        reporter = HtmlReporter()
        reporter.generate(conflicts, groups, output_path)

        return output_path
    except ImportError:
        # 如果报告模块不存在，使用内置方法生成
        return _generate_html_report_fallback(conflicts, groups, output_dir)


def _generate_html_report_fallback(
    conflicts: List[Any],
    groups: List[Any],
    output_dir: str
) -> Optional[str]:
    """生成HTML格式报告（内置实现）"""
    from datetime import datetime

    output_path = os.path.join(output_dir, "conflict_report.html")

    # 统计数据
    total_indicators = sum(len(g.indicators) for g in groups)
    systems = set()
    for g in groups:
        for ind in g.indicators:
            systems.add(ind.source_system)

    high_risk = [c for c in conflicts if c.risk_level == "high"]
    medium_risk = [c for c in conflicts if c.risk_level == "medium"]
    low_risk = [c for c in conflicts if c.risk_level == "low"]

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>医院指标口径冲突检测报告</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body {{ padding: 20px; background-color: #f5f5f5; }}
        .report-header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 10px; margin-bottom: 20px; }}
        .stat-card {{ background: white; border-radius: 10px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .risk-high {{ color: #dc3545; font-weight: bold; }}
        .risk-medium {{ color: #fd7e14; font-weight: bold; }}
        .risk-low {{ color: #28a745; font-weight: bold; }}
        .table-responsive {{ background: white; border-radius: 10px; padding: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .conflict-card {{ background: white; border-radius: 10px; padding: 15px; margin-bottom: 15px; border-left: 4px solid #667eea; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="report-header">
            <h1>🏥 医院指标口径冲突检测报告</h1>
            <p class="mb-0">生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>

        <div class="row">
            <div class="col-md-3">
                <div class="stat-card text-center">
                    <h3>{total_indicators}</h3>
                    <p class="mb-0 text-muted">总指标数</p>
                </div>
            </div>
            <div class="col-md-3">
                <div class="stat-card text-center">
                    <h3>{len(systems)}</h3>
                    <p class="mb-0 text-muted">涉及系统数</p>
                </div>
            </div>
            <div class="col-md-3">
                <div class="stat-card text-center">
                    <h3>{len(conflicts)}</h3>
                    <p class="mb-0 text-muted">冲突指标数</p>
                </div>
            </div>
            <div class="col-md-3">
                <div class="stat-card text-center">
                    <h3>{len(groups)}</h3>
                    <p class="mb-0 text-muted">指标组数</p>
                </div>
            </div>
        </div>

        <div class="row mt-4">
            <div class="col-md-4">
                <div class="stat-card">
                    <h5 class="risk-high">🔴 高风险冲突: {len(high_risk)}</h5>
                </div>
            </div>
            <div class="col-md-4">
                <div class="stat-card">
                    <h5 class="risk-medium">🟠 中风险冲突: {len(medium_risk)}</h5>
                </div>
            </div>
            <div class="col-md-4">
                <div class="stat-card">
                    <h5 class="risk-low">🟢 低风险冲突: {len(low_risk)}</h5>
                </div>
            </div>
        </div>

        <div class="table-responsive mt-4">
            <h4>冲突摘要</h4>
            <table class="table table-hover">
                <thead>
                    <tr>
                        <th>指标名称</th>
                        <th>涉及系统</th>
                        <th>差异率</th>
                        <th>风险等级</th>
                        <th>可能原因</th>
                    </tr>
                </thead>
                <tbody>
"""

    for c in conflicts:
        risk_class = f"risk-{c.risk_level}"
        html_content += f"""
                    <tr>
                        <td>{c.indicator_name}</td>
                        <td>{', '.join(c.involved_systems)}</td>
                        <td>{c.difference_rate:.2f}%</td>
                        <td class="{risk_class}">{c.risk_level.upper()}</td>
                        <td>{'; '.join(c.possible_reasons[:2])}</td>
                    </tr>
"""

    html_content += """
                </tbody>
            </table>
        </div>

        <div class="mt-4">
            <h4>冲突详情</h4>
"""

    for c in conflicts:
        risk_class = f"risk-{c.risk_level}"
        html_content += f"""
            <div class="conflict-card">
                <h5 class="{risk_class}">{c.indicator_name}</h5>
                <p><strong>涉及系统:</strong> {', '.join(c.involved_systems)}</p>
                <p><strong>差异率:</strong> {c.difference_rate:.2f}%</p>
                <p><strong>风险等级:</strong> <span class="{risk_class}">{c.risk_level.upper()}</span></p>
                <p><strong>可能原因:</strong></p>
                <ul>
"""
        for reason in c.possible_reasons:
            html_content += f"                    <li>{reason}</li>\n"
        html_content += """
                </ul>
"""
        if c.lineage_analysis:
            html_content += f"""
                <p><strong>溯源分析:</strong></p>
                <pre style="background:#f8f9fa;padding:10px;border-radius:5px;">{c.lineage_analysis}</pre>
"""
        if c.recommendations:
            html_content += """
                <p><strong>建议:</strong></p>
                <ul>
"""
            for rec in c.recommendations:
                html_content += f"                    <li>{rec}</li>\n"
            html_content += """
                </ul>
"""
        html_content += """
            </div>
"""

    html_content += """
        <footer class="mt-5 text-center text-muted">
            <p>医院指标口径冲突检测与溯源系统 v1.0.0</p>
        </footer>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return output_path


if __name__ == "__main__":
    # 测试运行
    import argparse

    parser = argparse.ArgumentParser(description="医院指标口径冲突检测与溯源系统")
    parser.add_argument("--input", "-i", required=True, help="输入数据路径")
    parser.add_argument("--output", "-o", default="output", help="输出目录")
    parser.add_argument("--threshold", "-t", type=float, default=0.05, help="容忍阈值")
    parser.add_argument("--match-threshold", "-m", type=float, default=0.8, help="匹配阈值")
    parser.add_argument("--format", "-f", choices=["json", "html", "all"], default="all", help="输出格式")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细日志")
    parser.add_argument("--quiet", "-q", action="store_true", help="静默模式")

    args = parser.parse_args()

    result = run_analysis(
        input_path=args.input,
        output_dir=args.output,
        threshold=args.threshold,
        match_threshold=args.match_threshold,
        output_format=args.format,
        verbose=args.verbose,
        quiet=args.quiet
    )

    if result["success"]:
        print("\n分析完成!")
        print(f"总指标数: {result['total_indicators']}")
        print(f"冲突指标数: {result['conflict_count']}")
        print(f"涉及系统数: {result['system_count']}")
        print(f"输出文件: {result['output_files']}")
    else:
        print(f"\n分析失败: {result['error']}")
        sys.exit(1)