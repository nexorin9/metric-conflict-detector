"""
日志配置模块
提供统一的日志配置、日志文件输出和CLI进度显示集成
"""

import logging
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Any
from functools import wraps

# 全局logger实例
_global_logger: Optional[logging.Logger] = None
_log_file_path: Optional[str] = None


class CLIProgressLogger:
    """CLI进度日志记录器，与tqdm进度条集成"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self._progress_bar = None

    def set_progress_bar(self, progress_bar: Any) -> None:
        """设置进度条实例（tqdm）"""
        self._progress_bar = progress_bar

    def log_progress(self, message: str, level: str = "info") -> None:
        """记录进度消息，显示在进度条下方"""
        if self._progress_bar:
            self._progress_bar.write(f"  {message}")
        getattr(self.logger, level.lower())(message)

    def log_success(self, message: str) -> None:
        """记录成功消息"""
        self.log_progress(f"✅ {message}", "info")

    def log_warning(self, message: str) -> None:
        """记录警告消息"""
        self.log_progress(f"⚠️ {message}", "warning")

    def log_error(self, message: str) -> None:
        """记录错误消息"""
        self.log_progress(f"❌ {message}", "error")

    def log_debug(self, message: str) -> None:
        """记录调试消息"""
        self.log_progress(f"  {message}", "debug")


def setup_logger(
    name: str = "metric-conflict-detector",
    log_level: str = "INFO",
    log_dir: str = "output/logs",
    log_to_file: bool = True,
    log_to_console: bool = True,
    verbose: bool = False
) -> tuple[logging.Logger, Optional[str]]:
    """
    配置日志系统

    Args:
        name: logger名称
        log_level: 日志级别 (DEBUG/INFO/WARNING/ERROR)
        log_dir: 日志文件目录
        log_to_file: 是否输出到文件
        log_to_console: 是否输出到控制台
        verbose: 是否显示详细日志

    Returns:
        (logger实例, 日志文件路径)
    """
    global _global_logger, _log_file_path

    # 解析日志级别
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    if verbose:
        numeric_level = logging.DEBUG

    # 获取或创建logger
    logger = logging.getLogger(name)
    logger.setLevel(numeric_level)

    # 清除已有的handlers
    logger.handlers.clear()

    # 日志格式
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(log_format, date_format)

    # 控制台输出
    if log_to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件输出
    log_file_path = None
    if log_to_file:
        try:
            os.makedirs(log_dir, exist_ok=True)
            # 生成日志文件名（带时间戳）
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            log_file_path = os.path.join(log_dir, f"metric_detector_{timestamp}.log")
            _log_file_path = log_file_path

            file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
            file_handler.setLevel(numeric_level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

            # 同时记录到 app.log（最新日志）
            latest_log = os.path.join(log_dir, "app.log")
            latest_handler = logging.FileHandler(latest_log, encoding="utf-8")
            latest_handler.setLevel(numeric_level)
            latest_handler.setFormatter(formatter)
            logger.addHandler(latest_handler)

        except Exception as e:
            # 如果无法创建日志文件，仍继续运行
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setLevel(logging.WARNING)
            console_handler.setFormatter(formatter)
            logger.addHandler(console_handler)
            logger.warning(f"无法创建日志文件: {e}")

    _global_logger = logger
    return logger, log_file_path


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    获取logger实例

    Args:
        name: logger名称，如果为None则返回全局logger

    Returns:
        logger实例
    """
    global _global_logger

    if name:
        return logging.getLogger(name)

    if _global_logger is None:
        # 如果全局logger未初始化，返回默认配置
        return logging.getLogger("metric-conflict-detector")

    return _global_logger


def get_progress_logger(logger: Optional[logging.Logger] = None) -> CLIProgressLogger:
    """
    获取CLI进度日志记录器

    Args:
        logger: 可选的logger实例

    Returns:
        CLIProgressLogger实例
    """
    if logger is None:
        logger = get_logger()
    return CLIProgressLogger(logger)


def log_function_call(logger: Optional[logging.Logger] = None):
    """
    函数调用日志装饰器

    用法:
        @log_function_call()
        def my_function(arg1, arg2):
            pass
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            log = logger or get_logger(func.__module__)
            log.debug(f"调用函数: {func.__name__}({args}, {kwargs})")
            try:
                result = func(*args, **kwargs)
                log.debug(f"函数完成: {func.__name__}")
                return result
            except Exception as e:
                log.error(f"函数异常: {func.__name__}: {e}")
                raise
        return wrapper
    return decorator


class GlobalExceptionHandler:
    """全局异常处理器"""

    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or get_logger()
        self._original_excepthook = None

    def __enter__(self):
        """上下文管理器入口"""
        self._original_excepthook = sys.excepthook
        sys.excepthook = self._handle_exception
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        sys.excepthook = self._original_excepthook
        return False

    def _handle_exception(self, exc_type, exc_value, exc_traceback):
        """处理未捕获的异常"""
        if issubclass(exc_type, KeyboardInterrupt):
            # 用户中断，不记录堆栈
            self.logger.warning("操作被用户中断")
            self._original_excepthook(exc_type, exc_value, exc_traceback)
            return

        # 记录异常信息
        error_msg = f"未处理的异常: {exc_type.__name__}: {exc_value}"
        self.logger.error(error_msg)
        self.logger.debug(f"异常堆栈:\n{''.join(traceback.format_exception(exc_type, exc_value, exc_traceback))}")

        # 调用原始excepthook
        if self._original_excepthook:
            self._original_excepthook(exc_type, exc_value, exc_traceback)


def setup_global_exception_handler(logger: Optional[logging.Logger] = None) -> GlobalExceptionHandler:
    """
    设置全局异常处理器

    Args:
        logger: 可选的logger实例

    Returns:
        GlobalExceptionHandler实例（可作为上下文管理器使用）
    """
    handler = GlobalExceptionHandler(logger)
    handler.__enter__()
    return handler


def get_log_file_path() -> Optional[str]:
    """获取当前日志文件路径"""
    return _log_file_path


def log_section(title: str, logger: Optional[logging.Logger] = None) -> None:
    """
    记录分段标题（用于CLI输出分隔）

    用法:
        log_section("数据加载")
        # 输出:
        # ================================================================
        # 数据加载
        # ================================================================
    """
    log = logger or get_logger()
    separator = "=" * 60
    log.info(separator)
    log.info(title.center(60))
    log.info(separator)


def log_step(step: int, total: int, description: str, logger: Optional[logging.Logger] = None) -> None:
    """
    记录步骤进度

    Args:
        step: 当前步骤号
        total: 总步骤数
        description: 步骤描述
    """
    log = logger or get_logger()
    log.info(f"[{step}/{total}] {description}")


if __name__ == "__main__":
    # 测试日志配置
    logger, log_file = setup_logger(log_level="DEBUG", verbose=True)

    logger.debug("这是调试信息")
    logger.info("这是普通信息")
    logger.warning("这是警告信息")
    logger.error("这是错误信息")

    if log_file:
        print(f"\n日志文件: {log_file}")

    # 测试进度日志
    progress_logger = get_progress_logger(logger)
    progress_logger.log_success("操作成功")
    progress_logger.log_warning("操作警告")
    progress_logger.log_error("操作错误")

    # 测试分段标题
    log_section("测试分段")

    # 测试步骤日志
    for i in range(1, 4):
        log_step(i, 3, f"执行步骤{i}")
