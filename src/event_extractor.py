"""护理事件提取引擎：从交班文本中提取结构化护理事件"""
import json
import re
from datetime import datetime, timedelta
from typing import Optional
from pathlib import Path

from .models import HandoverEvent


# 默认时间锚点：使用"今天"的交班日期，如交班记录中未注明则用此日期
DEFAULT_DATE = datetime(2026, 5, 10)


class EventExtractor:
    """护理事件提取引擎"""

    def __init__(self, nursing_events_path: str = None):
        """初始化提取引擎

        Args:
            nursing_events_path: 护理事件词典路径，默认使用 data/nursing_events.json
        """
        if nursing_events_path is None:
            base_dir = Path(__file__).parent.parent
            nursing_events_path = base_dir / "data" / "nursing_events.json"

        self.events_dict = self._load_events_dict(nursing_events_path)
        self.event_keywords = self._build_keyword_map()

    def _load_events_dict(self, path: str) -> dict:
        """加载护理事件词典"""
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _build_keyword_map(self) -> dict:
        """构建关键词->事件类型映射表"""
        keyword_map = {}
        for event in self.events_dict.get("events", []):
            event_type = event["event_type"]
            for keyword in event.get("keywords", []):
                keyword_map[keyword] = event_type
        return keyword_map

    def normalize_time(self, time_str: str, base_date: datetime = None) -> tuple[datetime, str]:
        """将时间描述归一化为具体时间戳

        Args:
            time_str: 原始时间描述（如"20:30"、"半小时前"、"刚才"）
            base_date: 基准日期，默认为当天

        Returns:
            (datetime对象, 原始时间描述)
        """
        if base_date is None:
            base_date = DEFAULT_DATE

        time_str = time_str.strip()

        # 匹配 HH:MM 或 HH:MM:SS 格式
        time_pattern = re.match(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", time_str)
        if time_pattern:
            hour = int(time_pattern.group(1))
            minute = int(time_pattern.group(2))
            second = int(time_pattern.group(3)) if time_pattern.group(3) else 0
            try:
                result = base_date.replace(hour=hour, minute=minute, second=second)
                return result, time_str
            except ValueError:
                pass

        # 处理相对时间描述
        now = datetime.now()

        # "刚才" -> 5分钟前
        if "刚才" in time_str:
            return now - timedelta(minutes=5), time_str

        # "片刻之前" -> 3分钟前
        if "片刻" in time_str or "刚刚" in time_str:
            return now - timedelta(minutes=3), time_str

        # "半小时前" / "30分钟前"
        match_30 = re.search(r"(\d+)\s*分钟前", time_str)
        if match_30:
            minutes = int(match_30.group(1))
            return now - timedelta(minutes=minutes), time_str

        # "1小时前"
        match_hour = re.search(r"(\d+)\s*小时前", time_str)
        if match_hour:
            hours = int(match_hour.group(1))
            return now - timedelta(hours=hours), time_str

        # "半小时" / "30分钟" （无"前"字）
        match_rel = re.search(r"(\d+)\s*分钟", time_str)
        if match_rel:
            minutes = int(match_rel.group(1))
            # 用基准时间推算
            return base_date - timedelta(minutes=minutes), time_str

        # 纯数字时间 "2030" -> 20:30
        match_short = re.match(r"(\d{3,4})", time_str)
        if match_short:
            time_num = match_short.group(1)
            if len(time_num) == 3:
                hour = int(time_num[0])
                minute = int(time_num[1:])
            else:
                hour = int(time_num[:2])
                minute = int(time_num[2:])
            try:
                result = base_date.replace(hour=hour, minute=minute)
                return result, time_str
            except ValueError:
                pass

        # 默认返回基准时间
        return base_date, time_str

    def extract_patient_id(self, text: str) -> tuple[Optional[str], Optional[str]]:
        """从文本中提取患者ID和姓名

        Args:
            text: 文本片段

        Returns:
            (patient_id, patient_name)
        """
        # 匹配模式：患者 P001 张三 或 P001 张三
        patterns = [
            r"患者\s*(P\d+)\s*([^\s，,，、。.]+)",  # 患者 P001 张三
            r"(P\d+)\s*([^\s，,，、。.]+)",           # P001 张三
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                patient_id = match.group(1)
                patient_name = match.group(2)
                return patient_id, patient_name

        return None, None

    def extract_event_type(self, text: str) -> tuple[Optional[str], str]:
        """从文本中识别护理事件类型

        Args:
            text: 文本片段

        Returns:
            (event_type, 原始事件描述)
        """
        # 按关键词长度降序排列，确保"静脉输液"优先于"输液"等
        sorted_keywords = sorted(self.event_keywords.keys(), key=len, reverse=True)

        for keyword in sorted_keywords:
            if keyword in text:
                event_type = self.event_keywords[keyword]
                return event_type, keyword

        return None, ""

    def extract_handover_events(self, text: str, base_date: datetime = None) -> list[HandoverEvent]:
        """从交班文本中提取所有护理事件

        Args:
            text: 交班文本（可以是多患者多事件的完整交班记录）
            base_date: 基准日期，默认使用 DEFAULT_DATE

        Returns:
            HandoverEvent 列表
        """
        if base_date is None:
            base_date = DEFAULT_DATE

        events = []

        # 按行分割处理
        lines = text.strip().split("\n")

        current_patient_id = None
        current_patient_name = None

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 检测新患者行
            pid, pname = self.extract_patient_id(line)
            if pid:
                current_patient_id = pid
                current_patient_name = pname

            # 跳过非事件行（备注、患者基本信息行等）
            if "备注" in line or "交班记录" in line or "诊断" in line:
                continue

            # 匹配事件行：时间 + 事件描述
            # 格式：- HH:MM 事件内容 或 HH:MM 事件内容
            event_match = re.match(
                r"(?:-\s*)?(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+?)(?:\s+[\d.]+\s*℃|\s*$|$)",
                line
            )
            if not event_match:
                # 尝试匹配相对时间事件描述
                event_match = re.match(
                    r"(刚才|片刻|半小时前|\d+分钟前)\s+(.+)",
                    line
                )
                if event_match:
                    time_str = event_match.group(1)
                    event_desc = event_match.group(2)
                    event_time, original = self.normalize_time(time_str, base_date)
                    event_type, keyword = self.extract_event_type(event_desc)

                    if event_type and current_patient_id:
                        events.append(HandoverEvent(
                            patient_id=current_patient_id,
                            patient_name=current_patient_name,
                            event_type=event_type,
                            event_time=event_time,
                            event_time_original=original,
                            description=event_desc,
                            source_text=line
                        ))
                continue

            time_str = event_match.group(1)
            event_desc = event_match.group(2).strip()

            # 归一化时间
            event_time, original = self.normalize_time(time_str, base_date)

            # 识别事件类型
            event_type, keyword = self.extract_event_type(event_desc)

            if event_type and current_patient_id:
                # 提取事件描述（去除关键词外的修饰部分）
                description = event_desc

                events.append(HandoverEvent(
                    patient_id=current_patient_id,
                    patient_name=current_patient_name,
                    event_type=event_type,
                    event_time=event_time,
                    event_time_original=original,
                    description=description,
                    source_text=line
                ))

        return events


def extract_from_text(text: str, nursing_events_path: str = None) -> list[HandoverEvent]:
    """便捷函数：从文本直接提取护理事件

    Args:
        text: 交班文本
        nursing_events_path: 护理事件词典路径

    Returns:
        HandoverEvent 列表
    """
    extractor = EventExtractor(nursing_events_path)
    return extractor.extract_handover_events(text)


if __name__ == "__main__":
    # 测试代码
    sample_text = """
    交班记录 - 内科三病区 - 2026-05-10 夜班

    患者 P001 张三，女，62岁，3床，诊断：肺部感染
    - 20:30 测体温 38.2℃，已告知医生
    - 21:00 输液头孢唑肟2.0g，静滴完毕
    - 21:30 翻身一次，左侧卧位，压疮评分12分
    - 22:00 血糖监测 6.8mmol/L
    - 23:15 吸痰一次，痰液粘稠

    患者 P002 李四，男，58岁，5床，诊断：急性阑尾炎
    - 20:45 术前准备完成，备皮、禁食水、留置针
    - 21:20 输液左氧氟沙星0.4g
    - 22:30 疼痛评估NRS评分4分，已汇报医生，予曲马多50mg肌注
    - 23:00 换药一次，伤口干燥
    """

    extractor = EventExtractor()
    events = extractor.extract_handover_events(sample_text)

    print(f"提取到 {len(events)} 个护理事件：")
    for e in events:
        print(f"  [{e.patient_id}] {e.patient_name}: {e.event_type} @ {e.event_time} ({e.event_time_original})")
