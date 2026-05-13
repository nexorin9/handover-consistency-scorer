"""一致性打分引擎：基于对齐结果计算一致性分数"""
from typing import List, Dict, Optional
from .models import AlignmentResult, ScoringResult, BatchScoringResult


class ScoringEngine:
    """一致性打分引擎"""

    def __init__(self, score_mentioned_executed: float = 10.0,
                 score_mentioned_not_executed: float = 0.0,
                 score_not_mentioned_executed: float = 5.0):
        """
        初始化打分引擎

        Args:
            score_mentioned_executed: 提及且执行，每条得分
            score_mentioned_not_executed: 提及但未执行，每条得分
            score_not_mentioned_executed: 未提及但执行，说明性加分
        """
        self.score_mentioned_executed = score_mentioned_executed
        self.score_mentioned_not_executed = score_mentioned_not_executed
        self.score_not_mentioned_executed = score_not_mentioned_executed

    def calculate_score(self, alignment_results: List[AlignmentResult],
                       unmatched_records: List) -> ScoringResult:
        """
        基于对齐结果计算一致性分数

        Args:
            alignment_results: 对齐结果列表
            unmatched_records: 未匹配的执行记录列表

        Returns:
            ScoringResult: 打分结果
        """
        mentioned_and_executed = 0
        mentioned_not_executed = 0

        for result in alignment_results:
            if result.is_matched:
                mentioned_and_executed += 1
            else:
                mentioned_not_executed += 1

        not_mentioned_executed = len(unmatched_records)

        # 计算总分
        total_score = (
            mentioned_and_executed * self.score_mentioned_executed +
            mentioned_not_executed * self.score_mentioned_not_executed +
            not_mentioned_executed * self.score_not_mentioned_executed
        )

        # 归一化到百分制
        max_possible = len(alignment_results) * self.score_mentioned_executed if alignment_results else 1
        normalized_score = min(100.0, (total_score / max_possible) * 100)

        # 计算评级
        score_grade = self._calculate_grade(normalized_score)

        # 生成摘要
        summary = self._generate_summary(
            mentioned_and_executed, mentioned_not_executed, not_mentioned_executed
        )

        return ScoringResult(
            total_score=round(normalized_score, 1),
            mentioned_and_executed=mentioned_and_executed,
            mentioned_not_executed=mentioned_not_executed,
            not_mentioned_executed=not_mentioned_executed,
            alignment_results=alignment_results,
            score_grade=score_grade,
            summary=summary
        )

    def calculate_patient_score(self, patient_id: str,
                               alignment_results: List[AlignmentResult],
                               unmatched_records: List) -> ScoringResult:
        """计算单个患者的分数

        Args:
            patient_id: 患者ID
            alignment_results: 该患者的对齐结果
            unmatched_records: 该患者未匹配的执行记录

        Returns:
            ScoringResult: 该患者的打分结果
        """
        return self.calculate_score(alignment_results, unmatched_records)

    def calculate_batch_scores(self, patient_results: Dict[str, Dict]) -> BatchScoringResult:
        """批量计算多患者聚合分析

        Args:
            patient_results: dict，key 为 patient_id，value 包含:
                - alignment_results: 对齐结果列表
                - unmatched_records: 未匹配的执行记录列表
                - patient_name: 患者姓名（可选）

        Returns:
            BatchScoringResult: 批量打分结果
        """
        patient_scores = []
        total_mentioned_and_executed = 0
        total_mentioned_not_executed = 0
        total_not_mentioned_executed = 0
        total_score_sum = 0.0

        for patient_id, data in patient_results.items():
            score = self.calculate_score(
                data.get("alignment_results", []),
                data.get("unmatched_records", [])
            )
            patient_scores.append(score)
            total_score_sum += score.total_score
            total_mentioned_and_executed += score.mentioned_and_executed
            total_mentioned_not_executed += score.mentioned_not_executed
            total_not_mentioned_executed += score.not_mentioned_executed

        # 计算整体分数
        overall_score = total_score_sum / len(patient_scores) if patient_scores else 0.0

        # 生成科室/病区排名（按分数降序）
        ranking = []
        for i, score_result in enumerate(sorted(
            patient_scores, key=lambda x: x.total_score, reverse=True
        )):
            patient_id = list(patient_results.keys())[
                [s.total_score for s in patient_scores].index(score_result.total_score)
            ] if patient_scores else "unknown"
            ranking.append({
                "rank": i + 1,
                "patient_id": patient_id,
                "score": score_result.total_score,
                "grade": score_result.score_grade,
                "mentioned_and_executed": score_result.mentioned_and_executed,
                "mentioned_not_executed": score_result.mentioned_not_executed,
                "not_mentioned_executed": score_result.not_mentioned_executed
            })

        # 识别一致性偏低的患者（分数 < 60）
        low_performance = [
            ps.handover_event.patient_id if ps.alignment_results else "unknown"
            for ps in patient_scores
            if ps.total_score < 60
        ]

        return BatchScoringResult(
            patient_scores=patient_scores,
            overall_score=round(overall_score, 1),
            department_ranking=ranking,
            low_performance_patients=low_performance
        )

    def _calculate_grade(self, score: float) -> str:
        """根据分数计算评级"""
        if score >= 90:
            return "优秀"
        elif score >= 75:
            return "良好"
        elif score >= 60:
            return "合格"
        else:
            return "不合格"

    def _generate_summary(self, mentioned_and_executed: int,
                         mentioned_not_executed: int,
                         not_mentioned_executed: int) -> str:
        """生成评分摘要说明"""
        parts = []

        if mentioned_and_executed > 0:
            parts.append(f"提及且已执行{mentioned_and_executed}项")

        if mentioned_not_executed > 0:
            parts.append(f"提及但未执行{mentioned_not_executed}项（需关注）")

        if not_mentioned_executed > 0:
            parts.append(f"未提及但执行{not_mentioned_executed}项（记录完整性待确认）")

        if not parts:
            return "无交班记录或执行记录可供对比"

        return "，".join(parts) + "。"

    def get_difference_summary(self, alignment_results: List[AlignmentResult],
                               unmatched_records: List) -> List[Dict]:
        """
        获取差异分类清单

        Args:
            alignment_results: 对齐结果列表
            unmatched_records: 未匹配的执行记录列表

        Returns:
            差异分类列表
        """
        differences = []

        # 提及但未执行
        for result in alignment_results:
            if not result.is_matched:
                differences.append({
                    "type": "missing_execution",
                    "patient_id": result.handover_event.patient_id,
                    "patient_name": result.handover_event.patient_name,
                    "event_type": result.handover_event.event_type,
                    "handover_time": result.handover_event.event_time.isoformat(),
                    "description": f"交班提及'{result.handover_event.event_type}'但执行记录缺失",
                    "event_time_original": result.handover_event.event_time_original
                })

        # 未提及但执行
        for record in unmatched_records:
            differences.append({
                "type": "unmentioned_execution",
                "patient_id": record.patient_id,
                "patient_name": None,
                "event_type": record.event_type,
                "execution_time": record.timestamp.isoformat(),
                "description": f"执行记录显示'{record.event_type}'但交班未提及",
                "nurse_name": record.nurse_name
            })

        return differences
