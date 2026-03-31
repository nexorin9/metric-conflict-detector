"""
数据加载器模块
"""

from src.loaders.csv_loader import CSVLoader
from src.loaders.excel_loader import ExcelLoader
from src.loaders.json_loader import JSONLoader
from src.loaders.loader_dispatcher import LoaderDispatcher

__all__ = ["CSVLoader", "ExcelLoader", "JSONLoader", "LoaderDispatcher"]
