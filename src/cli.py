"""Rich CLI 主程序：交互式护理交班一致性打分工具"""
import sys
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.prompt import Prompt, Confirm
from rich.align import Align
from rich.box import ROUNDED

from .voice_input import VoiceInputHandler
from .event_extractor import EventExtractor
from .record_loader import load_execution_records
from .alignment_engine import AlignmentEngine
from .scoring_engine import ScoringEngine
from .models import ScoringResult

console = Console()


class HandoverConsistencyCLI:
    """护理交班一致性打分 CLI"""

    def __init__(self):
        self.console = Console()
        self.voice_handler: Optional[VoiceInputHandler] = None
        self.event_extractor: Optional[EventExtractor] = None
        self.alignment_engine: Optional[AlignmentEngine] = None
        self.scoring_engine: Optional[ScoringEngine] = None

        # 数据
        self.handover_text: Optional[str] = None
        self.execution_records: list = []
        self.scoring_result: Optional[ScoringResult] = None

    def _print_banner(self):
        """打印横幅"""
        banner_text = """
[bold cyan]护理交班一致性打分工具[/bold cyan]

输入护士交班语音（或文本），AI提取结构化护理事件，
与护理系统执行记录时序对齐，给出一致性评分和差异说明。

[dim]对口护士长和质控科[/dim]
"""
        self.console.print(Align.center(Panel(banner_text.strip(), box=ROUNDED)))

    def _print_section(self, title: str):
        """打印分节标题"""
        self.console.print()
        self.console.print(f"[bold cyan]▶ {title}[/bold cyan]")
        self.console.print("─" * 50)

    def _select_input_mode(self) -> str:
        """选择输入模式"""
        self._print_section("选择输入模式")

        self.console.print("[1] 文本模式 - 直接输入交班文本或读取文本文件")
        self.console.print("[2] 语音模式 - 使用 Whisper 将语音转文本（如已转录可用 .txt）")
        self.console.print()

        mode = Prompt.ask(
            "请选择输入模式",
            choices=["1", "2"],
            default="1"
        )

        return "voice" if mode == "2" else "text"

    def _input_handover_text(self) -> str:
        """输入交班文本"""
        self._print_section("输入交班内容")

        self.console.print("[dim]选项：[/dim]")
        self.console.print("  [1] 直接粘贴文本")
        self.console.print("  [2] 从文件读取（.txt）")
        self.console.print()

        choice = Prompt.ask("请选择", choices=["1", "2"], default="2")

        if choice == "1":
            self.console.print("[dim]请粘贴交班文本（完成后按 Ctrl+D 或 Ctrl+Z 结束）：[/dim]")
            lines = []
            try:
                while True:
                    line = input()
                    lines.append(line)
            except EOFError:
                pass
            return "\n".join(lines)
        else:
            file_path = Prompt.ask("请输入交班文本文件路径")
            path = Path(file_path).expanduser()
            if not path.exists():
                raise FileNotFoundError(f"文件不存在: {path}")
            return path.read_text(encoding="utf-8")

    def _input_handover_voice(self) -> str:
        """输入交班语音"""
        self._print_section("输入交班语音")

        self.voice_handler = VoiceInputHandler()

        caps = self.voice_handler.get_capabilities()
        if caps["current_mode"] == "mock":
            self.console.print(f"[yellow]⚠ 当前运行在 mock 模式[/yellow]")
            self.console.print(f"  Whisper 可用: {caps['whisper_available']}")
            self.console.print(f"  FFmpeg 可用: {caps['ffmpeg_available']}")
            self.console.print()
            self.console.print("[dim]Mock 模式说明：[/dim]")
            self.console.print("  请提供已转录的 .txt 文件，工具将直接读取文本内容")
            self.console.print()

        file_path = Prompt.ask("请输入语音文件或已转录文本文件路径")
        path = Path(file_path).expanduser()

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {path}")

        self.console.print()
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console
        ) as progress:
            task = progress.add_task("正在转写...", total=None)
            text = self.voice_handler.transcribe(str(path))
            progress.update(task, completed=True)

        return text

    def _input_execution_records(self) -> list:
        """输入执行记录 CSV"""
        self._print_section("输入执行记录")

        file_path = Prompt.ask("请输入执行记录 CSV 文件路径")
        path = Path(file_path).expanduser()

        if not path.exists():
            raise FileNotFoundError(f"CSV 文件不存在: {path}")

        self.console.print()
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console
        ) as progress:
            task = progress.add_task("正在加载执行记录...", total=None)
            records = load_execution_records(str(path))
            progress.update(task, completed=True)

        self.console.print(f"[green]✓ 成功加载 {len(records)} 条执行记录[/green]")
        return records

    def _run_extraction(self, text: str) -> list:
        """运行事件提取"""
        self._print_section("提取护理事件")

        self.event_extractor = EventExtractor()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=self.console
        ) as progress:
            task = progress.add_task("正在提取护理事件...", total=100)
            events = self.event_extractor.extract_handover_events(text)
            progress.update(task, completed=100)

        self.console.print(f"[green]✓ 成功提取 {len(events)} 个护理事件[/green]")
        return events

    def _run_alignment(self, handover_events: list, execution_records: list) -> tuple:
        """运行时序对齐"""
        self._print_section("时序对齐")

        self.alignment_engine = AlignmentEngine(window_minutes=30.0)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=self.console
        ) as progress:
            task = progress.add_task("正在对齐交班事件与执行记录...", total=100)
            results, unmatched_handover, unmatched_records = \
                self.alignment_engine.align_by_patient(handover_events, execution_records)
            progress.update(task, completed=100)

        matched = sum(1 for r in results if r.is_matched)
        self.console.print(f"[green]✓ 对齐完成[/green]")
        self.console.print(f"  匹配成功: {matched}/{len(results)}")
        self.console.print(f"  未匹配交班事件: {len(unmatched_handover)}")
        self.console.print(f"  未匹配执行记录: {len(unmatched_records)}")

        return results, unmatched_handover, unmatched_records

    def _run_scoring(self, alignment_results: list, unmatched_records: list) -> ScoringResult:
        """运行一致性打分"""
        self._print_section("一致性打分")

        self.scoring_engine = ScoringEngine()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console
        ) as progress:
            task = progress.add_task("正在计算一致性评分...", total=None)
            scoring_result = self.scoring_engine.calculate_score(
                alignment_results, unmatched_records
            )
            progress.update(task, completed=True)

        return scoring_result

    def _display_result(self, scoring_result: ScoringResult):
        """显示打分结果"""
        self._print_section("打分结果")

        # 创建得分表
        score_table = Table(box=ROUNDED, show_header=False)
        score_table.add_column("指标", style="cyan")
        score_table.add_column("数值", style="white")

        score_table.add_row("总分", f"[bold]{scoring_result.total_score}[/bold]")
        score_table.add_row("评级", f"[bold]{scoring_result.score_grade}[/bold]")
        score_table.add_row("提及且已执行", f"{scoring_result.mentioned_and_executed} 项")
        score_table.add_row("提及但未执行", f"{scoring_result.mentioned_not_executed} 项")
        score_table.add_row("未提及但执行", f"{scoring_result.not_mentioned_executed} 项")

        self.console.print(Panel(score_table, title="[bold]评分汇总[/bold]"))

        # 显示摘要
        self.console.print()
        self.console.print(f"[dim]评分摘要：[/dim]{scoring_result.summary}")

        # 差异详情
        if scoring_result.mentioned_not_executed > 0 or scoring_result.not_mentioned_executed > 0:
            self.console.print()
            diff_table = Table(
                box=ROUNDED,
                title="[bold]差异明细[/bold]",
                show_header=True,
                header_style="bold magenta"
            )
            diff_table.add_column("类型", style="cyan")
            diff_table.add_column("患者", style="white")
            diff_table.add_column("事件", style="green")
            diff_table.add_column("说明", style="yellow")

            differences = self.scoring_engine.get_difference_summary(
                scoring_result.alignment_results,
                []
            )

            for diff in differences[:10]:  # 最多显示10条
                diff_type = "提及未执行" if diff["type"] == "missing_execution" else "执行未提及"
                patient = f"{diff['patient_id']}"
                if diff.get("patient_name"):
                    patient += f" {diff['patient_name']}"
                event = diff["event_type"]
                desc = diff["description"][:30] + "..." if len(diff["description"]) > 30 else diff["description"]
                diff_table.add_row(diff_type, patient, event, desc)

            self.console.print(diff_table)

        # 按患者统计
        if scoring_result.alignment_results:
            patient_scores = {}
            for ar in scoring_result.alignment_results:
                pid = ar.handover_event.patient_id
                if pid not in patient_scores:
                    patient_scores[pid] = {"total": 0, "matched": 0, "total_events": 0}
                patient_scores[pid]["total_events"] += 1
                if ar.is_matched:
                    patient_scores[pid]["matched"] += 1

            self.console.print()
            patient_table = Table(
                box=ROUNDED,
                title="[bold]各患者匹配情况[/bold]",
                show_header=True,
                header_style="bold cyan"
            )
            patient_table.add_column("患者ID", style="white")
            patient_table.add_column("匹配率", style="green")
            patient_table.add_column("状态", style="yellow")

            for pid, scores in sorted(patient_scores.items()):
                rate = scores["matched"] / scores["total_events"] * 100 if scores["total_events"] > 0 else 0
                status = "✓ 正常" if rate >= 80 else "⚠ 需关注"
                patient_table.add_row(pid, f"{rate:.0f}%", status)

            self.console.print(patient_table)

    def _display_timeline(self, alignment_results: list):
        """显示时间线可视化"""
        self._print_section("事件时间线")

        if not alignment_results:
            self.console.print("[dim]无对齐结果可供显示[/dim]")
            return

        # 按患者分组
        by_patient = {}
        for ar in alignment_results:
            pid = ar.handover_event.patient_id
            if pid not in by_patient:
                by_patient[pid] = []
            by_patient[pid].append(ar)

        for patient_id in sorted(by_patient.keys()):
            patient_results = by_patient[patient_id]

            # 患者头部
            self.console.print()
            self.console.print(f"[bold cyan]患者 {patient_id}[/bold cyan]")
            self.console.print("─" * 60)

            # 时间线表
            timeline_table = Table(
                box=ROUNDED,
                show_header=True,
                header_style="bold magenta",
                pad_edge=False
            )
            timeline_table.add_column("时间", style="dim", width=8)
            timeline_table.add_column("事件", style="white", width=12)
            timeline_table.add_column("来源", style="cyan", width=8)
            timeline_table.add_column("状态", style="green", width=6)

            # 排序所有事件
            all_events = []
            for ar in patient_results:
                all_events.append({
                    "time": ar.handover_event.event_time,
                    "event": ar.handover_event.event_type,
                    "source": "交班",
                    "matched": ar.is_matched,
                    "is_handover": True
                })
                if ar.matched_record:
                    all_events.append({
                        "time": ar.matched_record.timestamp,
                        "event": ar.matched_record.event_type,
                        "source": "执行",
                        "matched": ar.is_matched,
                        "is_handover": False
                    })

            # 按时间排序
            all_events.sort(key=lambda x: x["time"])

            for ev in all_events:
                status = "[green]✓[/green]" if ev["matched"] else "[red]✗[/red]"
                if not ev["is_handover"]:
                    status = "[dim]·[/dim]"

                time_str = ev["time"].strftime("%H:%M")
                event_name = ev["event"][:10] + "..." if len(ev["event"]) > 10 else ev["event"]
                timeline_table.add_row(time_str, event_name, ev["source"], status)

            self.console.print(timeline_table)

    def run(self):
        """运行交互式 CLI"""
        try:
            self._print_banner()

            # 选择输入模式
            input_mode = self._select_input_mode()

            # 输入交班内容
            if input_mode == "voice":
                self.handover_text = self._input_handover_voice()
            else:
                self.handover_text = self._input_handover_text()

            if not self.handover_text.strip():
                self.console.print("[red]✗ 交班内容不能为空[/red]")
                return

            # 显示交班内容概览
            self.console.print()
            self.console.print(f"[dim]交班内容预览（前 200 字）：[/dim]")
            preview = self.handover_text[:200] + "..." if len(self.handover_text) > 200 else self.handover_text
            self.console.print(f"[dim]{preview}[/dim]")

            # 输入执行记录
            self.execution_records = self._input_execution_records()

            # 确认开始分析
            self.console.print()
            if not Confirm.ask("是否开始分析？", default=True):
                self.console.print("[yellow]已取消[/yellow]")
                return

            # 执行分析流程
            # 1. 提取护理事件
            handover_events = self._run_extraction(self.handover_text)

            # 2. 时序对齐
            alignment_results, unmatched_handover, unmatched_records = \
                self._run_alignment(handover_events, self.execution_records)

            # 3. 一致性打分
            self.scoring_result = self._run_scoring(
                alignment_results, unmatched_records
            )

            # 4. 显示结果
            self._display_result(self.scoring_result)

            self.console.print()
            self.console.print("[bold green]✓ 分析完成[/bold green]")

        except FileNotFoundError as e:
            self.console.print(f"[red]✗ 文件错误: {e}[/red]")
        except ValueError as e:
            self.console.print(f"[red]✗ 数据错误: {e}[/red]")
        except KeyboardInterrupt:
            self.console.print()
            self.console.print("[yellow]已中断[/yellow]")
        except Exception as e:
            self.console.print(f"[red]✗ 发生错误: {e}[/red]")
            raise


def main():
    """CLI 入口"""
    cli = HandoverConsistencyCLI()
    cli.run()


if __name__ == "__main__":
    main()
