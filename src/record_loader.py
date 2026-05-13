"""执行记录加载器：读取护理执行记录CSV，验证字段，标准化时间格式"""
import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from .models import ExecutionRecord

logger = logging.getLogger(__name__)

# 必需的 CSV 列
REQUIRED_COLUMNS = {"patient_id", "event_type", "timestamp"}

# 可选列
OPTIONAL_COLUMNS = {"nurse_name", "status", "notes"}

# 支持的时间格式
TIME_FORMATS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d",
]


def parse_timestamp(ts_str: str) -> Tuple[Optional[datetime], bool]:
    """
    解析时间字符串，尝试多种格式。

    Returns:
        (解析后的datetime, 是否成功)
    """
    ts_str = ts_str.strip()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(ts_str, fmt), True
        except ValueError:
            continue
    return None, False


def validate_csv_columns(headers: set) -> Tuple[bool, List[str]]:
    """验证CSV列是否符合要求"""
    missing = REQUIRED_COLUMNS - headers
    if missing:
        return False, list(missing)
    return True, []


def load_execution_records(csv_path: str | Path) -> List[ExecutionRecord]:
    """
    读取护理执行记录CSV文件，验证字段，标准化时间格式。

    Args:
        csv_path: CSV文件路径

    Returns:
        ExecutionRecord 列表

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: CSV格式错误或缺少必需列
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV文件不存在: {csv_path}")

    records: List[ExecutionRecord] = []
    errors: List[str] = []

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        headers = set(reader.fieldnames or [])
        valid, missing_cols = validate_csv_columns(headers)
        if not valid:
            raise ValueError(f"CSV缺少必需列: {missing_cols}")

        for row_num, row in enumerate(reader, start=2):  # start=2 因为首行是表头
            try:
                patient_id = row.get("patient_id", "").strip()
                event_type = row.get("event_type", "").strip()
                timestamp_str = row.get("timestamp", "").strip()

                if not patient_id:
                    errors.append(f"行 {row_num}: patient_id 为空")
                    continue
                if not event_type:
                    errors.append(f"行 {row_num}: event_type 为空")
                    continue
                if not timestamp_str:
                    errors.append(f"行 {row_num}: timestamp 为空")
                    continue

                # 解析时间
                timestamp, parsed_ok = parse_timestamp(timestamp_str)
                if not parsed_ok:
                    errors.append(f"行 {row_num}: 无法解析时间 '{timestamp_str}'")
                    continue

                # 可选字段
                nurse_name = row.get("nurse_name", "").strip() or None
                status = row.get("status", "").strip() or "completed"
                notes = row.get("notes", "").strip() or None

                record = ExecutionRecord(
                    patient_id=patient_id,
                    event_type=event_type,
                    timestamp=timestamp,
                    nurse_name=nurse_name,
                    status=status,
                    notes=notes,
                )
                records.append(record)

            except Exception as e:
                errors.append(f"行 {row_num}: 未知错误 - {e}")
                continue

    if errors:
        for err in errors[:10]:  # 只记录前10条
            logger.warning(err)
        if len(errors) > 10:
            logger.warning(f"... 还有 {len(errors) - 10} 条错误未列出")

    logger.info(f"成功加载 {len(records)} 条执行记录")
    return records


def get_records_by_patient(records: List[ExecutionRecord]) -> dict:
    """按患者ID分组执行记录"""
    grouped: dict = {}
    for record in records:
        if record.patient_id not in grouped:
            grouped[record.patient_id] = []
        grouped[record.patient_id].append(record)
    return grouped
