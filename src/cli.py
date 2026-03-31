"""
医院指标口径冲突检测与溯源系统 - CLI入口
"""

import argparse
import sys
import os
from pathlib import Path


__version__ = "1.0.0"
__description__ = "医院指标口径冲突检测与溯源系统"


def create_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="metric-conflict-detector",
        description="自动从医院多个业务系统（HIS/EMR/质控/绩效/财务）中提取同名或近似指标，"
                    "比对口径差异（计算公式、数据来源、刷新频率），输出口径冲突清单和溯源报告。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  %(prog)s --input data/ --output output/
  %(prog)s --input data/his_indicators.csv --output output/ --format json
  %(prog)s --input data/ --output output/ --threshold 0.1 --verbose
  %(prog)s --config config.yaml --output output/
        """
    )

    # 版本信息
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}"
    )

    # 输入数据路径（使用配置文件时可选）
    parser.add_argument(
        "--input", "-i",
        metavar="PATH",
        help="数据文件路径或包含数据文件的目录路径（使用--config时可选）"
    )

    # 输出目录
    parser.add_argument(
        "--output", "-o",
        default="output",
        metavar="DIR",
        help="输出报告的目录路径（默认: output）"
    )

    # 容忍阈值
    parser.add_argument(
        "--threshold", "-t",
        type=float,
        default=0.05,
        metavar="FLOAT",
        help="数值差异容忍阈值，0.0-1.0之间的浮点数（默认: 0.05，即5%%差异）"
    )

    # 输出格式
    parser.add_argument(
        "--format", "-f",
        choices=["json", "html", "all"],
        default="all",
        metavar="FORMAT",
        help="输出报告格式: json（仅JSON）、html（仅HTML）、all（两者都生成，默认: all）"
    )

    # 详细日志
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细日志信息"
    )

    # 静默模式
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="静默模式，仅显示关键信息"
    )

    # 配置文件
    parser.add_argument(
        "--config", "-c",
        metavar="FILE",
        help="配置文件路径（YAML/JSON格式），用于批量配置多源数据导入"
    )

    # 相似度阈值（用于指标名模糊匹配）
    parser.add_argument(
        "--match-threshold", "-m",
        type=float,
        default=0.8,
        metavar="FLOAT",
        help="指标名模糊匹配的相似度阈值，0.0-1.0之间（默认: 0.8）"
    )

    # 日志级别
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        metavar="LEVEL",
        help="日志级别（默认: INFO）"
    )

    # 覆盖已有输出
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="覆盖已存在的输出文件"
    )

    return parser


def validate_args(args: argparse.Namespace) -> tuple[bool, str]:
    """验证命令行参数"""
    # 如果使用配置文件，则 --input 可选
    if args.config:
        # 检查配置文件是否存在
        config_path = Path(args.config)
        if not config_path.exists():
            return False, f"配置文件不存在: {args.config}"
        if config_path.suffix not in [".yaml", ".yml", ".json"]:
            return False, f"配置文件必须是YAML或JSON格式: {args.config}"
    elif args.input:
        # 检查输入路径是否存在（不使用配置文件时必须指定）
        input_path = Path(args.input)
        if not input_path.exists():
            return False, f"输入路径不存在: {args.input}"
    else:
        return False, "必须指定 --input 或 --config"

    # 检查阈值范围
    if not 0.0 <= args.threshold <= 1.0:
        return False, f"阈值必须在0.0-1.0之间，当前值: {args.threshold}"

    # 检查匹配阈值范围
    if not 0.0 <= args.match_threshold <= 1.0:
        return False, f"匹配阈值必须在0.0-1.0之间，当前值: {args.match_threshold}"

    # 检查输出目录是否可写
    output_path = Path(args.output)
    if output_path.exists() and not output_path.is_dir():
        return False, f"输出路径必须是目录: {args.output}"

    # 如果输出目录已存在且有文件，检查覆盖权限
    if output_path.exists() and not args.overwrite:
        existing_files = list(output_path.glob("*"))
        if existing_files:
            return False, f"输出目录非空，请使用 --overwrite 覆盖或更换输出目录"

    return True, ""


def print_banner():
    """打印欢迎横幅"""
    banner = f"""
╔══════════════════════════════════════════════════════════════╗
║     医院指标口径冲突检测与溯源系统  v{__version__}                     ║
║     Metric Conflict Detector                                 ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)


def main(argv: list[str] | None = None) -> int:
    """CLI主入口"""
    parser = create_parser()
    args = parser.parse_args(argv)

    # 验证参数
    valid, error_msg = validate_args(args)
    if not valid:
        print(f"错误: {error_msg}", file=sys.stderr)
        parser.print_help()
        return 1

    # 打印横幅（非静默模式）
    if not args.quiet:
        print_banner()
        print(f"[INFO] 输入路径: {args.input}")
        print(f"[INFO] 输出目录: {args.output}")
        print(f"[INFO] 差异阈值: {args.threshold:.2%}")
        print(f"[INFO] 匹配阈值: {args.match_threshold:.2%}")
        print(f"[INFO] 输出格式: {args.format}")
        print(f"[INFO] 日志级别: {args.log_level}")
        if args.config:
            print(f"[INFO] 配置文件: {args.config}")
        print()

    # 导入主模块（延迟导入避免循环依赖）
    try:
        from src.main import run_analysis
    except ImportError as e:
        print(f"错误: 无法导入主模块: {e}", file=sys.stderr)
        print("请确保已安装所有依赖: pip install -r requirements.txt", file=sys.stderr)
        return 1

    # 执行分析
    try:
        result = run_analysis(
            input_path=args.input,
            output_dir=args.output,
            threshold=args.threshold,
            match_threshold=args.match_threshold,
            output_format=args.format,
            log_level=args.log_level,
            verbose=args.verbose,
            quiet=args.quiet,
            config_file=args.config,
            overwrite=args.overwrite
        )

        if result["success"]:
            if not args.quiet:
                print()
                print("=" * 60)
                print("分析完成!")
                print(f"  - 总指标数: {result['total_indicators']}")
                print(f"  - 冲突指标数: {result['conflict_count']}")
                print(f"  - 涉及系统数: {result['system_count']}")
                print(f"  - 输出报告: {result['output_files']}")
                print("=" * 60)
            return 0
        else:
            print(f"错误: {result.get('error', '未知错误')}", file=sys.stderr)
            return 1

    except KeyboardInterrupt:
        print("\n操作已取消", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"错误: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())