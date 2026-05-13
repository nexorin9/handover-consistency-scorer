"""时序对齐引擎：将交班事件与执行记录按滑动窗口对齐"""
from datetime import timedelta
from typing import List, Optional, Tuple
from .models import HandoverEvent, ExecutionRecord, AlignmentResult


class AlignmentEngine:
    """时序对齐引擎"""

    def __init__(self, window_minutes: float = 30.0):
        """
        初始化对齐引擎

        Args:
            window_minutes: 滑动窗口大小（分钟），默认30分钟
        """
        self.window_minutes = window_minutes
        self.window_delta = timedelta(minutes=window_minutes)

    def align_by_patient(
        self,
        handover_events: List[HandoverEvent],
        execution_records: List[ExecutionRecord]
    ) -> Tuple[List[AlignmentResult], List[HandoverEvent], List[ExecutionRecord]]:
        """
        按患者ID分组后进行时序对齐

        Args:
            handover_events: 交班事件列表
            execution_records: 执行记录列表

        Returns:
            (对齐结果列表, 未匹配的交班事件列表, 未匹配的执行记录列表)
        """
        # 按患者ID分组
        handover_by_patient = self._group_by_patient(handover_events)
        record_by_patient = self._group_by_patient(execution_records)

        all_results: List[AlignmentResult] = []
        unmatched_handover: List[HandoverEvent] = []
        unmatched_record: List[ExecutionRecord] = []

        # 遍历所有患者
        all_patient_ids = set(handover_by_patient.keys()) | set(record_by_patient.keys())

        for patient_id in sorted(all_patient_ids):
            patient_handover = handover_by_patient.get(patient_id, [])
            patient_records = record_by_patient.get(patient_id, [])

            results, un_h, un_r = self._align_single_patient(
                patient_id, patient_handover, patient_records
            )
            all_results.extend(results)
            unmatched_handover.extend(un_h)
            unmatched_record.extend(un_r)

        return all_results, unmatched_handover, unmatched_record

    def _group_by_patient(
        self, items: List
    ) -> dict:
        """按患者ID分组"""
        grouped = {}
        for item in items:
            patient_id = item.patient_id
            if patient_id not in grouped:
                grouped[patient_id] = []
            grouped[patient_id].append(item)
        return grouped

    def _align_single_patient(
        self,
        patient_id: str,
        handover_events: List[HandoverEvent],
        execution_records: List[ExecutionRecord]
    ) -> Tuple[List[AlignmentResult], List[HandoverEvent], List[ExecutionRecord]]:
        """
        对单个患者的交班事件和执行记录进行时序对齐

        Args:
            patient_id: 患者ID
            handover_events: 该患者的交班事件列表
            execution_records: 该患者的执行记录列表

        Returns:
            (对齐结果列表, 未匹配的交班事件, 未匹配的执行记录)
        """
        results: List[AlignmentResult] = []
        used_record_indices = set()

        # 对每个交班事件找最佳匹配
        for handover in handover_events:
            best_match = None
            best_time_diff = float('inf')
            best_record_idx = -1

            for idx, record in enumerate(execution_records):
                if idx in used_record_indices:
                    continue

                # 检查事件类型是否匹配
                if not self._events_match(handover.event_type, record.event_type):
                    continue

                # 计算时间差
                time_diff = abs((handover.event_time - record.timestamp).total_seconds() / 60)

                # 在窗口内且更接近
                if time_diff <= self.window_minutes and time_diff < best_time_diff:
                    best_match = record
                    best_time_diff = time_diff
                    best_record_idx = idx

            if best_match is not None:
                used_record_indices.add(best_record_idx)
                result = AlignmentResult(
                    handover_event=handover,
                    matched_record=best_match,
                    time_diff_minutes=best_time_diff,
                    is_matched=True,
                    match_status="matched"
                )
            else:
                # 交班中提到但未匹配到执行记录
                result = AlignmentResult(
                    handover_event=handover,
                    matched_record=None,
                    time_diff_minutes=None,
                    is_matched=False,
                    match_status="unmatched_handover"
                )
            results.append(result)

        # 找出未匹配的执行记录
        unmatched_records = [
            record for idx, record in enumerate(execution_records)
            if idx not in used_record_indices
        ]

        return results, [], unmatched_records

    def _events_match(self, event_type1: str, event_type2: str) -> bool:
        """
        检查两个事件类型是否匹配（支持同义词）
        """
        # 直接相等
        if event_type1 == event_type2:
            return True

        # 标准化后比较
        normalized1 = event_type1.strip().lower()
        normalized2 = event_type2.strip().lower()

        if normalized1 == normalized2:
            return True

        # 常见同义词映射
        synonyms = {
            "翻身": ["变换体位", "体位护理", "更换体位"],
            "口腔护理": ["口腔护理", "刷牙", "漱口"],
            "输液": ["静脉输液", "打点滴", "点滴", "输注"],
            "换药": ["更换敷料", "伤口护理", "敷料更换"],
            "测体温": ["体温测量", "量体温", "测温"],
            "雾化": ["雾化吸入", "雾化治疗"],
            "吸痰": ["吸痰护理", "气道吸引"],
            "血糖监测": ["血糖检测", "测血糖", "血糖检查"],
            "心电监护": ["监护", "心电监测", "ECG"],
            "记出入量": ["出入量记录", "记录出入量", "出入量"],
        }

        for standard, variants in synonyms.items():
            if normalized1 == standard and normalized2 in variants:
                return True
            if normalized2 == standard and normalized1 in variants:
                return True
            if normalized1 in variants and normalized2 in variants:
                return True

        return False

    def get_match_statistics(self, results: List[AlignmentResult]) -> dict:
        """获取匹配统计信息"""
        matched = sum(1 for r in results if r.is_matched)
        unmatched_handover = sum(1 for r in results if r.match_status == "unmatched_handover")

        total = len(results)
        match_rate = (matched / total * 100) if total > 0 else 0

        return {
            "total_handover_events": total,
            "matched": matched,
            "unmatched_handover": unmatched_handover,
            "match_rate": match_rate
        }