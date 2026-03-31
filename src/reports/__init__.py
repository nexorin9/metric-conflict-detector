"""
报告生成模块

支持JSON和HTML格式的冲突检测报告生成。
"""

from src.reports.json_reporter import JsonReporter
from src.reports.html_reporter import HtmlReporter

__all__ = ["JsonReporter", "HtmlReporter"]