"""语音转文本工具：支持 Whisper 和 fallback mock 模式"""
import os
import shlex
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

# 全局检测标记（在模块导入时确定）
WHISPER_AVAILABLE = False
FFMPEG_AVAILABLE = False

# 尝试导入 whisper
try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    pass

# 检测 ffmpeg
def _check_ffmpeg() -> bool:
    """检测 ffmpeg 是否可用"""
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.returncode == 0
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        return False

FFMPEG_AVAILABLE = _check_ffmpeg()


class VoiceInputHandler:
    """语音输入处理器

    支持两种模式：
    1. Whisper 模式：使用 OpenAI Whisper 进行语音转文本
    2. Mock/Fallback 模式：直接读取已转录的文本文件
    """

    def __init__(self, model_name: str = "base", device: str = "auto"):
        """初始化语音处理器

        Args:
            model_name: Whisper 模型名称（tiny/base/small/medium/large）
            device: 运行设备（auto/cpu/cuda）
        """
        self.model_name = model_name
        self.device = device
        self._model = None

        # 确定实际运行模式
        if WHISPER_AVAILABLE and FFMPEG_AVAILABLE:
            self.mode = "whisper"
        else:
            self.mode = "mock"
            self._mock_warning()

    def _mock_warning(self):
        """输出 mock 模式警告信息"""
        missing = []
        if not WHISPER_AVAILABLE:
            missing.append("whisper")
        if not FFMPEG_AVAILABLE:
            missing.append("ffmpeg")
        print(f"[警告] 语音转文本运行在 mock 模式：缺少 {', '.join(missing)}")
        print("  - 将直接读取已转录的文本文件（使用 --voice 参数传入 .txt 文件）")

    def _load_model(self):
        """加载 Whisper 模型（延迟加载）"""
        if self._model is None:
            if not WHISPER_AVAILABLE:
                raise RuntimeError("Whisper 不可用，请安装：pip install whisper")
            self._model = whisper.load_model(self.model_name, device=self.device)
        return self._model

    def _convert_audio(self, input_path: str, output_path: str) -> bool:
        """使用 ffmpeg 将音频转换为 Whisper 需要的格式

        Args:
            input_path: 输入音频路径
            output_path: 输出 wav 路径

        Returns:
            是否转换成功
        """
        if not FFMPEG_AVAILABLE:
            return False

        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-y", "-i", input_path,
                    "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                    output_path
                ],
                capture_output=True,
                text=True,
                timeout=120
            )
            return result.returncode == 0
        except subprocess.SubprocessError:
            return False

    def transcribe(self, audio_path: str) -> str:
        """将音频文件转写为文本

        Args:
            audio_path: 音频文件路径（支持 mp3/wav/m4a/ogg 等）
                       如果是 .txt 文件，直接读取内容（mock 模式）

        Returns:
            转写文本内容
        """
        audio_path = Path(audio_path)

        # Mock 模式：直接读取文本文件
        if self.mode == "mock":
            if audio_path.suffix.lower() == ".txt":
                with open(audio_path, "r", encoding="utf-8") as f:
                    return f.read().strip()
            else:
                raise FileNotFoundError(
                    f"Mock 模式仅支持 .txt 文件，请提供已转录的文本文件。"
                )

        # Whisper 模式
        audio_path_str = str(audio_path)

        # 如果不是 wav 格式，需要转换
        if audio_path.suffix.lower() != ".wav":
            # 创建临时 wav 文件
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            try:
                if not self._convert_audio(audio_path_str, tmp_path):
                    raise RuntimeError(f"音频格式转换失败：{audio_path}")
                audio_path_str = tmp_path
            except Exception:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise
        else:
            tmp_path = None

        try:
            model = self._load_model()
            result = model.transcribe(audio_path_str, language="zh")
            return result["text"].strip()
        finally:
            # 清理临时文件
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def get_capabilities(self) -> dict:
        """获取当前功能支持情况

        Returns:
            包含各功能可用性的字典
        """
        return {
            "whisper_available": WHISPER_AVAILABLE,
            "ffmpeg_available": FFMPEG_AVAILABLE,
            "current_mode": self.mode,
            "supported_formats": ["mp3", "wav", "m4a", "ogg"] if self.mode == "whisper" else ["txt"],
        }


def transcribe_audio(audio_path: str, model_name: str = "base") -> str:
    """便捷函数：将音频文件转写为文本

    Args:
        audio_path: 音频文件路径
        model_name: Whisper 模型名称

    Returns:
        转写文本
    """
    handler = VoiceInputHandler(model_name=model_name)
    return handler.transcribe(audio_path)


if __name__ == "__main__":
    # 测试代码
    handler = VoiceInputHandler()
    caps = handler.get_capabilities()
    print(f"当前模式: {caps['current_mode']}")
    print(f"Whisper 可用: {caps['whisper_available']}")
    print(f"FFmpeg 可用: {caps['ffmpeg_available']}")
    print(f"支持格式: {caps['supported_formats']}")