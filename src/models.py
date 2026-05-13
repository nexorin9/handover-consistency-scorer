"""核心数据模型定义"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class HandoverEvent(BaseModel):
    """交班事件：从护士交班文本或语音中提取的结构化护理事件"""
    patient_id: str = Field(..., description="患者ID")
    patient_name: Optional[str] = Field(None, description="患者姓名")
    event_type: str = Field(..., description="事件类型（如：翻身、输液、换药）")
    event_time: datetime = Field(..., description="事件发生时间")
    event_time_original: str = Field(..., description="原始时间描述（如'刚才'、'半小时前'）")
    description: Optional[str] = Field(None, description="事件详细描述")
    source_text: str = Field(..., description="来源文本片段")

    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "P001",
                "patient_name": "张三",
                "event_type": "翻身",
                "event_time": "2026-05-10T20:30:00",
                "event_time_original": "半小时前",
                "description": "左侧卧位",
                "source_text": "张三半小时前翻了身"
            }
        }


class ExecutionRecord(BaseModel):
    """执行记录：从护理系统导出的执行记录"""
    patient_id: str = Field(..., description="患者ID")
    event_type: str = Field(..., description="事件类型")
    timestamp: datetime = Field(..., description="执行时间")
    nurse_name: Optional[str] = Field(None, description="执行护士姓名")
    status: str = Field(default="completed", description="执行状态")
    notes: Optional[str] = Field(None, description="备注")

    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "P001",
                "event_type": "翻身",
                "timestamp": "2026-05-10T20:35:00",
                "nurse_name": "李护士",
                "status": "completed",
                "notes": ""
            }
        }


class AlignmentResult(BaseModel):
    """对齐结果：交班事件与执行记录的匹配结果"""
    handover_event: HandoverEvent = Field(..., description="交班事件")
    matched_record: Optional[ExecutionRecord] = Field(None, description="匹配的执行记录（无则为None）")
    time_diff_minutes: Optional[float] = Field(None, description="时间差（分钟）")
    is_matched: bool = Field(..., description="是否匹配")
    match_status: str = Field(..., description="匹配状态：matched/unmatched_handover/unmatched_record")

    class Config:
        json_schema_extra = {
            "example": {
                "handover_event": {...},
                "matched_record": {...},
                "time_diff_minutes": 5.0,
                "is_matched": True,
                "match_status": "matched"
            }
        }


class ScoringResult(BaseModel):
    """打分结果：一致性评分和差异清单"""
    total_score: float = Field(..., description="总分（0-100）")
    mentioned_and_executed: int = Field(..., description="提及且已执行数量")
    mentioned_not_executed: int = Field(..., description="提及但未执行数量")
    not_mentioned_executed: int = Field(..., description="未提及但执行数量")
    alignment_results: List[AlignmentResult] = Field(..., description="所有对齐结果")
    score_grade: str = Field(..., description="评分等级：优秀/良好/合格/不合格")
    summary: str = Field(..., description="评分摘要说明")

    class Config:
        json_schema_extra = {
            "example": {
                "total_score": 85.0,
                "mentioned_and_executed": 18,
                "mentioned_not_executed": 2,
                "not_mentioned_executed": 1,
                "alignment_results": [],
                "score_grade": "良好",
                "summary": "交班记录与执行记录一致性较高，存在2处遗漏"
            }
        }


class BatchScoringResult(BaseModel):
    """批量打分结果：多患者聚合分析"""
    patient_scores: List[ScoringResult] = Field(..., description="每个患者的打分结果")
    overall_score: float = Field(..., description="整体一致性分数")
    department_ranking: List[dict] = Field(..., description="科室/病区排名")
    low_performance_patients: List[str] = Field(..., description="一致性偏低患者ID列表")