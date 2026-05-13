"""HTML 报告生成器：将对齐结果和打分结果渲染为 self-contained HTML 报告"""
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .models import ScoringResult, AlignmentResult, ExecutionRecord


class ReportGenerator:
    """HTML 报告生成器"""

    def __init__(self, template_dir: str = None):
        """
        初始化报告生成器

        Args:
            template_dir: 模板目录路径，默认使用项目 templates/ 目录
        """
        if template_dir is None:
            # 默认使用项目根目录下的 templates/
            project_root = Path(__file__).parent.parent
            template_dir = project_root / "templates"
        self.template_dir = Path(template_dir)
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def generate(self, scoring_result: ScoringResult,
                 output_path: str,
                 department_rankings: List[Dict] = None) -> str:
        """
        生成 HTML 报告

        Args:
            scoring_result: 打分结果
            output_path: 输出 HTML 文件路径
            department_rankings: 科室/护士长排名数据

        Returns:
            生成的 HTML 文件路径
        """
        # 准备模板数据
        template_data = self._prepare_template_data(scoring_result, department_rankings or [])

        # 渲染模板
        template = self.env.get_template('report.html.jinja2')
        html_content = template.render(**template_data)

        # 确保输出目录存在
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 写入文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return str(output_path)

    def _prepare_template_data(self, scoring_result: ScoringResult,
                                department_rankings: List[Dict]) -> Dict[str, Any]:
        """准备传递给模板的数据"""
        # 计算仪表盘颜色和弧度
        score = scoring_result.total_score
        if score >= 90:
            gauge_color = "#4caf50"
        elif score >= 75:
            gauge_color = "#2196f3"
        elif score >= 60:
            gauge_color = "#ff9800"
        else:
            gauge_color = "#f44336"

        circumference = 2 * 3.14159 * 80  # 圆周长
        gauge_offset = circumference * (1 - score / 100)

        # 准备患者时间轴数据
        patient_timelines = self._prepare_timelines(scoring_result.alignment_results)

        # 计算饼图角度
        total_events = (
            scoring_result.mentioned_and_executed +
            scoring_result.mentioned_not_executed +
            scoring_result.not_mentioned_executed
        )
        if total_events > 0:
            missing_angle = (scoring_result.not_mentioned_executed / total_events) * 360
        else:
            missing_angle = 0

        # 准备差异明细数据
        differences = self._prepare_differences(scoring_result)

        # 准备排名数据
        rankings = self._prepare_rankings(department_rankings)

        return {
            'generation_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'scoring_result': scoring_result,
            'gauge_color': gauge_color,
            'gauge_circumference': round(circumference, 2),
            'gauge_offset': round(gauge_offset, 2),
            'patient_timelines': patient_timelines,
            'missing_angle': round(missing_angle, 2),
            'differences': differences,
            'rankings': rankings,
        }

    def _prepare_timelines(self, alignment_results: List[AlignmentResult]) -> Dict[str, List[Dict]]:
        """准备患者时间轴数据"""
        # 按患者ID分组
        patient_events: Dict[str, List[Dict]] = {}

        min_time = None
        max_time = None

        # 收集所有时间用于归一化
        for result in alignment_results:
            event_time = result.handover_event.event_time
            if min_time is None or event_time < min_time:
                min_time = event_time
            if max_time is None or event_time > max_time:
                max_time = event_time
            if result.matched_record:
                rec_time = result.matched_record.timestamp
                if min_time is None or rec_time < min_time:
                    min_time = rec_time
                if max_time is None or rec_time > max_time:
                    max_time = rec_time

        # 处理时间范围
        if min_time is None or max_time is None:
            return patient_events

        time_range = (max_time - min_time).total_seconds()
        if time_range == 0:
            time_range = 1  # 避免除零

        for result in alignment_results:
            patient_id = result.handover_event.patient_id
            if patient_id not in patient_events:
                patient_events[patient_id] = []

            # 交班事件
            handover_pos = (result.handover_event.event_time - min_time).total_seconds() / time_range * 100
            patient_events[patient_id].append({
                'event_class': 'handover' if not result.is_matched else 'matched',
                'left': max(0, min(95, handover_pos)),
                'label': f"交班:{result.handover_event.event_type}",
                'time_display': result.handover_event.event_time.strftime('%H:%M')
            })

            # 执行记录
            if result.matched_record:
                exec_pos = (result.matched_record.timestamp - min_time).total_seconds() / time_range * 100
                patient_events[patient_id].append({
                    'event_class': 'execution matched',
                    'left': max(0, min(95, exec_pos)),
                    'label': f"执行:{result.matched_record.event_type}",
                    'time_display': result.matched_record.timestamp.strftime('%H:%M')
                })

        return patient_events

    def _prepare_differences(self, scoring_result: ScoringResult) -> List[Dict]:
        """准备差异明细数据"""
        differences = []

        # 提及但未执行
        for result in scoring_result.alignment_results:
            if not result.is_matched:
                differences.append({
                    'type': 'missing_execution',
                    'type_class': 'missing',
                    'type_label': '提及未执行',
                    'patient_id': result.handover_event.patient_id,
                    'patient_name': result.handover_event.patient_name or '-',
                    'event_type': result.handover_event.event_type,
                    'time_display': result.handover_event.event_time.strftime('%Y-%m-%d %H:%M'),
                    'description': f"交班提及'{result.handover_event.event_type}'但执行记录缺失"
                })

        return differences

    def _prepare_rankings(self, department_rankings: List[Dict]) -> List[Dict]:
        """准备排名数据"""
        rankings = []
        for i, rank in enumerate(department_rankings, 1):
            score = rank.get('score', 0)
            if score >= 90:
                grade_class = 'excellent'
                grade = '优秀'
            elif score >= 75:
                grade_class = 'good'
                grade = '良好'
            elif score >= 60:
                grade_class = 'qualified'
                grade = '合格'
            else:
                grade_class = 'failed'
                grade = '不合格'

            rankings.append({
                'rank': i,
                'name': rank.get('name', '未知'),
                'score': score,
                'grade': grade,
                'grade_class': grade_class
            })

        # 如果没有排名数据，提供默认排名
        if not rankings:
            rankings.append({
                'rank': 1,
                'name': '暂无数据',
                'score': '-',
                'grade': '-',
                'grade_class': ''
            })

        return rankings