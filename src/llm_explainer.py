"""LLM 解释生成模块：使用 LLM API 生成差异说明"""
import os
import json
import logging
from typing import Optional, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class DifferenceExplanation:
    """差异解释结果"""
    patient_id: str
    event_type: str
    explanation: str
    possible_reason: str
    confidence: float


class MockLLMClient:
    """Mock LLM 客户端，用于测试或无 API 环境"""

    def __init__(self, model: str = "mock"):
        self.model = model

    def generate(self, prompt: str) -> str:
        """生成 mock 回复"""
        if "未执行" in prompt or "mentioned_not_executed" in prompt:
            return ("根据交班记录与执行记录对比，该护理事件被提及但系统中未见执行记录，"
                    "可能原因：（1）该操作被口头执行但未及时录入系统；（2）执行记录遗漏；"
                    "（3）交班内容记忆偏差。建议核对后补充记录。")
        elif "未提及" in prompt or "not_mentioned_executed" in prompt:
            return ("该护理操作已在系统中执行，但交班记录未提及，可能原因："
                    "（1）执行护士未在交班时说明；（2）该操作属常规自动执行无需特意交班；"
                    "（3）交班记录遗漏。建议补充说明。")
        else:
            return ("系统检测到护理记录存在差异，建议人工核对原始记录。")

    def generate_explanation(self, patient_id: str, event_type: str,
                           difference_type: str, context: str) -> DifferenceExplanation:
        """生成差异解释"""
        explanation = self.generate(f"{difference_type}: {event_type} for {patient_id}")
        return DifferenceExplanation(
            patient_id=patient_id,
            event_type=event_type,
            explanation=explanation,
            possible_reason="推测原因：记录缺失或交班遗漏",
            confidence=0.7
        )


class LLMExplainer:
    """LLM 解释生成器"""

    def __init__(self, enabled: bool = False,
                 api_url: str = "http://localhost:11434/v1/chat/completions",
                 model: str = "qwen2.5",
                 api_key: str = ""):
        self.enabled = enabled
        self.api_url = api_url
        self.model = model
        self.api_key = api_key
        self._client = None

    def _get_client(self):
        """获取或创建 LLM 客户端"""
        if self._client is not None:
            return self._client

        # 首先尝试 OpenAI 兼容 API
        try:
            import openai
            self._client = OpenAIClient(
                api_url=self.api_url,
                api_key=self.api_key,
                model=self.model
            )
            return self._client
        except ImportError:
            pass

        # 使用 mock 客户端
        logger.warning("未安装 openai 库或无法连接 LLM API，使用 mock 模式")
        self._client = MockLLMClient(model=self.model)
        return self._client

    def generate_explanation(self, patient_id: str, event_type: str,
                           difference_type: str, context: str = "") -> DifferenceExplanation:
        """生成单个差异的解释

        Args:
            patient_id: 患者ID
            event_type: 事件类型
            difference_type: 差异类型（mentioned_not_executed / not_mentioned_executed）
            context: 上下文信息

        Returns:
            DifferenceExplanation: 差异解释结果
        """
        if not self.enabled:
            logger.info("LLM 解释生成已禁用，返回默认解释")
            return self._get_client().generate_explanation(
                patient_id, event_type, difference_type, context
            )

        try:
            client = self._get_client()
            return client.generate_explanation(patient_id, event_type, difference_type, context)
        except Exception as e:
            logger.error(f"LLM API 调用失败: {e}，使用 mock 模式")
            mock_client = MockLLMClient(model=self.model)
            return mock_client.generate_explanation(patient_id, event_type, difference_type, context)

    def generate_batch_explanations(self, differences: List[dict]) -> List[DifferenceExplanation]:
        """批量生成差异解释

        Args:
            differences: 差异列表，每项包含 patient_id, event_type, difference_type

        Returns:
            List[DifferenceExplanation]: 差异解释列表
        """
        results = []
        for diff in differences:
            exp = self.generate_explanation(
                patient_id=diff.get("patient_id", ""),
                event_type=diff.get("event_type", ""),
                difference_type=diff.get("difference_type", ""),
                context=diff.get("context", "")
            )
            results.append(exp)
        return results

    def build_prompt(self, patient_id: str, event_type: str,
                    difference_type: str, context: str) -> str:
        """构建 LLM prompt

        Args:
            patient_id: 患者ID
            event_type: 事件类型
            difference_type: 差异类型
            context: 上下文

        Returns:
            str: 构建的 prompt
        """
        if difference_type == "mentioned_not_executed":
            return (
                f"患者 {patient_id} 的护理交班记录中提及了「{event_type}」操作，"
                f"但护理系统执行记录中未见该记录。请分析可能原因，用简洁语言说明（50字以内）。"
                f"上下文信息：{context}"
            )
        elif difference_type == "not_mentioned_executed":
            return (
                f"患者 {patient_id} 的护理系统中有「{event_type}」执行记录，"
                f"但交班记录中未提及。请分析可能原因，用简洁语言说明（50字以内）。"
                f"上下文信息：{context}"
            )
        else:
            return (
                f"患者 {patient_id} 的护理记录存在差异：事件类型「{event_type}」，"
                f"差异类型「{difference_type}」。请简要说明可能原因（50字以内）。"
            )


class OpenAIClient:
    """OpenAI 兼容 API 客户端"""

    def __init__(self, api_url: str, api_key: str, model: str):
        self.api_url = api_url
        self.api_key = api_key
        self.model = model

    def generate(self, prompt: str) -> str:
        """调用 OpenAI 兼容 API"""
        import urllib.request
        import urllib.error

        headers = {
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你是一个护理记录分析助手，用简洁专业的语言说明差异原因。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 200
        }

        req = urllib.request.Request(
            self.api_url,
            data=json.dumps(data).encode("utf-8"),
            headers=headers,
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
                return result.get("choices", [{}])[0].get("message", {}).get("content", "")
        except urllib.error.URLError as e:
            raise ConnectionError(f"无法连接到 LLM API: {e}")
        except Exception as e:
            raise RuntimeError(f"LLM API 调用失败: {e}")

    def generate_explanation(self, patient_id: str, event_type: str,
                           difference_type: str, context: str) -> DifferenceExplanation:
        """生成差异解释"""
        prompt = f"分析患者 {patient_id} 的护理事件「{event_type}」差异（类型：{difference_type}），用50字以内说明原因。"
        explanation = self.generate(prompt)
        return DifferenceExplanation(
            patient_id=patient_id,
            event_type=event_type,
            explanation=explanation,
            possible_reason="基于 LLM 分析",
            confidence=0.8
        )
