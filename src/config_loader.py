"""配置文件加载器：从 config.yaml 和 .env 加载配置"""
import os
import logging
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class AppConfig:
    """应用配置数据类"""
    window_minutes: float = 30.0
    enable_synonym_expansion: bool = True
    score_mentioned_executed: float = 10.0
    score_mentioned_not_executed: float = 0.0
    score_not_mentioned_executed: float = 5.0
    llm_enabled: bool = False
    llm_api_url: str = "http://localhost:11434/v1/chat/completions"
    llm_model: str = "qwen2.5"
    llm_api_key: str = ""
    output_dir: str = "./output"
    log_level: str = "INFO"


class ConfigLoader:
    """配置文件加载器"""

    DEFAULT_CONFIG = {
        "window_minutes": 30.0,
        "enable_synonym_expansion": True,
        "scoring": {
            "mentioned_and_executed": 10,
            "mentioned_not_executed": 0,
            "not_mentioned_executed": 5
        },
        "llm": {
            "enabled": False,
            "api_url": "http://localhost:11434/v1/chat/completions",
            "model": "qwen2.5",
            "api_key": ""
        },
        "output": {
            "report_dir": "./output",
            "report_format": "html"
        },
        "logging": {
            "level": "INFO",
            "file": "./logs/app.log"
        }
    }

    def __init__(self, config_path: Optional[str] = None, env_path: Optional[str] = None):
        """
        初始化配置加载器

        Args:
            config_path: config.yaml 路径，默认使用项目目录下的 config.yaml
            env_path: .env 文件路径，默认使用项目目录下的 .env
        """
        self.config_path = config_path or self._find_config_file("config.yaml")
        self.env_path = env_path or self._find_config_file(".env")
        self._config = None
        self._env_vars = {}

    def _find_config_file(self, filename: str) -> Optional[Path]:
        """查找配置文件"""
        # 首先检查当前目录
        current = Path.cwd() / filename
        if current.exists():
            return current

        # 检查项目根目录（handover-consistency-scorer/）
        project_root = Path(__file__).parent.parent / filename
        if project_root.exists():
            return project_root

        return None

    def load(self) -> AppConfig:
        """加载配置（从 YAML + .env + 环境变量）"""
        if self._config is not None:
            return self._config

        config_data = self.DEFAULT_CONFIG.copy()

        # 1. 加载 YAML 配置
        if self.config_path and Path(self.config_path).exists():
            config_data = self._load_yaml_config(config_data)

        # 2. 加载 .env 文件
        if self.env_path and Path(self.env_path).exists():
            self._env_vars = self._load_env_file()
            config_data = self._apply_env_vars(config_data)

        # 3. 环境变量覆盖（最高优先级）
        config_data = self._apply_env_overrides(config_data)

        # 转换为 AppConfig
        self._config = self._to_app_config(config_data)
        return self._config

    def _load_yaml_config(self, default_config: dict) -> dict:
        """加载 YAML 配置文件"""
        try:
            import yaml
            with open(self.config_path, "r", encoding="utf-8") as f:
                yaml_config = yaml.safe_load(f)

            if yaml_config:
                # 深度合并
                config = default_config.copy()
                self._deep_update(config, yaml_config)
                return config
        except Exception as e:
            logger.warning(f"加载 YAML 配置失败: {e}，使用默认配置")

        return default_config

    def _load_env_file(self) -> dict:
        """加载 .env 文件"""
        env_vars = {}
        try:
            with open(self.env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        env_vars[key] = value
        except Exception as e:
            logger.warning(f"加载 .env 文件失败: {e}")

        return env_vars

    def _apply_env_vars(self, config: dict) -> dict:
        """应用 .env 文件中的变量"""
        if "LLM_API_URL" in self._env_vars:
            config.setdefault("llm", {})["api_url"] = self._env_vars["LLM_API_URL"]

        if "LLM_API_KEY" in self._env_vars:
            config.setdefault("llm", {})["api_key"] = self._env_vars["LLM_API_KEY"]

        if "LLM_MODEL" in self._env_vars:
            config.setdefault("llm", {})["model"] = self._env_vars["LLM_MODEL"]

        if "LOG_LEVEL" in self._env_vars:
            config.setdefault("logging", {})["level"] = self._env_vars["LOG_LEVEL"]

        if "WINDOW_MINUTES" in self._env_vars:
            config["window_minutes"] = float(self._env_vars["WINDOW_MINUTES"])

        if "ENABLE_SYNONYM_EXPANSION" in self._env_vars:
            config["enable_synonym_expansion"] = (
                self._env_vars["ENABLE_SYNONYM_EXPANSION"].lower() == "true"
            )

        if "OUTPUT_DIR" in self._env_vars:
            config.setdefault("output", {})["report_dir"] = self._env_vars["OUTPUT_DIR"]

        return config

    def _apply_env_overrides(self, config: dict) -> dict:
        """应用环境变量覆盖（最高优先级）"""
        # LL
        if os.getenv("LLM_API_URL"):
            config.setdefault("llm", {})["api_url"] = os.getenv("LLM_API_URL")

        if os.getenv("LLM_API_KEY"):
            config.setdefault("llm", {})["api_key"] = os.getenv("LLM_API_KEY")

        if os.getenv("LLM_MODEL"):
            config.setdefault("llm", {})["model"] = os.getenv("LLM_MODEL")

        if os.getenv("LLM_ENABLED"):
            config.setdefault("llm", {})["enabled"] = (
                os.getenv("LLM_ENABLED").lower() == "true"
            )

        if os.getenv("LOG_LEVEL"):
            config.setdefault("logging", {})["level"] = os.getenv("LOG_LEVEL")

        if os.getenv("WINDOW_MINUTES"):
            config["window_minutes"] = float(os.getenv("WINDOW_MINUTES"))

        if os.getenv("OUTPUT_DIR"):
            config.setdefault("output", {})["report_dir"] = os.getenv("OUTPUT_DIR")

        return config

    def _deep_update(self, base: dict, update: dict):
        """深度更新字典"""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_update(base[key], value)
            else:
                base[key] = value

    def _to_app_config(self, config: dict) -> AppConfig:
        """转换为 AppConfig 数据类"""
        scoring = config.get("scoring", {})
        llm = config.get("llm", {})
        output = config.get("output", {})
        logging_cfg = config.get("logging", {})

        return AppConfig(
            window_minutes=config.get("window_minutes", 30.0),
            enable_synonym_expansion=config.get("enable_synonym_expansion", True),
            score_mentioned_executed=scoring.get("mentioned_and_executed", 10.0),
            score_mentioned_not_executed=scoring.get("mentioned_not_executed", 0.0),
            score_not_mentioned_executed=scoring.get("not_mentioned_executed", 5.0),
            llm_enabled=llm.get("enabled", False),
            llm_api_url=llm.get("api_url", "http://localhost:11434/v1/chat/completions"),
            llm_model=llm.get("model", "qwen2.5"),
            llm_api_key=llm.get("api_key", ""),
            output_dir=output.get("report_dir", "./output"),
            log_level=logging_cfg.get("level", "INFO")
        )


# 全局配置实例
_default_loader: Optional[ConfigLoader] = None


def get_config() -> AppConfig:
    """获取全局配置实例"""
    global _default_loader
    if _default_loader is None:
        _default_loader = ConfigLoader()
    return _default_loader.load()


def reload_config() -> AppConfig:
    """重新加载配置"""
    global _default_loader
    _default_loader = ConfigLoader()
    return _default_loader.load()
