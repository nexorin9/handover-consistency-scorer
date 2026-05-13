"""统一日志配置模块"""
import logging
import sys
from pathlib import Path
from typing import Optional
from rich.logging import RichHandler
from rich.console import Console

# 全局 console 实例
console = Console()

# 日志级别映射
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL
}


def setup_logger(
    name: str = "handover_scorer",
    level: str = "INFO",
    log_file: Optional[str] = None,
    enable_rich: bool = True
) -> logging.Logger:
    """
    配置日志记录器

    Args:
        name: 日志记录器名称
        level: 日志级别（DEBUG/INFO/WARNING/ERROR）
        log_file: 日志文件路径（可选）
        enable_rich: 是否使用 Rich Handler（美化输出）

    Returns:
        logging.Logger: 配置好的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVELS.get(level.upper(), logging.INFO))

    # 避免重复添加 handler
    if logger.handlers:
        logger.handlers.clear()

    # 创建格式化器
    if enable_rich:
        # Rich Handler 格式化（带颜色）
        formatter = logging.Formatter(
            "%(message)s",
            datefmt="[%Y-%m-%d %H:%M:%S]"
        )
        rich_handler = RichHandler(
            console=console,
            show_time=True,
            show_path=False,
            markup=True,
            rich_tracebacks=True,
            tracebacks_show_locals=False
        )
        rich_handler.setFormatter(formatter)
        logger.addHandler(rich_handler)
    else:
        # 标准格式化器
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="[%Y-%m-%d %H:%M:%S]"
        )
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件 handler
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="[%Y-%m-%d %H:%M:%S]"
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "handover_scorer") -> logging.Logger:
    """获取已配置的日志记录器"""
    return logging.getLogger(name)


class ErrorFriendlyCLI:
    """友好错误展示Mixin：为CLI提供友好的错误处理"""

    def __init__(self):
        self.console = console

    def handle_error(self, error: Exception, context: str = "") -> None:
        """
        友好地展示错误信息

        Args:
            error: 异常对象
            context: 错误上下文描述
        """
        error_type = type(error).__name__

        if context:
            self.console.print()
            self.console.print(f"[bold red]错误发生在: {context}[/bold red]")

        if isinstance(error, FileNotFoundError):
            self.console.print(f"[red]文件未找到: {error}[/red]")
            self.console.print("[dim]请检查文件路径是否正确[/dim]")

        elif isinstance(error, ValueError):
            self.console.print(f"[red]数据错误: {error}[/red]")
            self.console.print("[dim]请检查输入数据格式是否正确[/dim]")

        elif isinstance(error, PermissionError):
            self.console.print(f"[red]权限错误: {error}[/red]")
            self.console.print("[dim]请检查文件或目录权限[/dim]")

        elif isinstance(error, ImportError):
            self.console.print(f"[red]导入错误: {error}[/red]")
            self.console.print("[dim]请检查是否已安装所需依赖包[/dim]")

        elif isinstance(error, ConnectionError):
            self.console.print(f"[red]连接错误: {error}[/red]")
            self.console.print("[dim]请检查网络连接或API服务是否可用[/dim]")

        else:
            self.console.print(f"[red]{error_type}: {error}[/red]")
            self.console.print("[dim]发生未知错误，请查看日志了解详情[/dim]")

        # 获取logger并记录
        logger = get_logger()
        logger.error(f"{error_type} in {context}: {error}", exc_info=True)

    def handle_warning(self, message: str, context: str = "") -> None:
        """友好地展示警告信息"""
        if context:
            self.console.print(f"[yellow]⚠ 警告 ({context}): {message}[/yellow]")
        else:
            self.console.print(f"[yellow]⚠ 警告: {message}[/yellow]")

    def handle_info(self, message: str) -> None:
        """友好地展示信息"""
        self.console.print(f"[dim]{message}[/dim]")


# 模块级默认 logger 初始化
_default_logger: Optional[logging.Logger] = None


def get_default_logger() -> logging.Logger:
    """获取或创建默认 logger"""
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger(level="INFO")
    return _default_logger
