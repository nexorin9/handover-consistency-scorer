"""护理交班一致性打分工具 - 命令行入口"""
import argparse
import sys
import os
from pathlib import Path
from typing import Optional

# 添加 src 目录到路径，以便导入同级模块
sys.path.insert(0, str(Path(__file__).parent))

from src.voice_input import VoiceInputHandler
from src.event_extractor import EventExtractor
from src.record_loader import load_execution_records
from src.alignment_engine import AlignmentEngine
from src.scoring_engine import ScoringEngine
from src.report_generator import ReportGenerator


def run_batch_mode(
    handover_input: str,
    records_csv: str,
    output_dir: str,
    window_minutes: float = 30.0,
    use_llm: bool = False
) -> int:
    """批处理模式：处理交班文件和执行记录CSV，生成报告

    Args:
        handover_input: 交班文本文件路径或音频文件路径
        records_csv: 执行记录CSV文件路径
        output_dir: 输出目录路径
        window_minutes: 滑动窗口大小（分钟）
        use_llm: 是否使用LLM生成解释

    Returns:
        0表示成功，非0表示失败
    """
    try:
        # 1. 处理交班输入（语音或文本）
        print(f"[*] 读取交班记录: {handover_input}")
        voice_handler = VoiceInputHandler()
        handover_text = voice_handler.transcribe(handover_input)
        print(f"[*] 交班记录处理完成，字符数: {len(handover_text)}")

        # 2. 提取护理事件
        print("[*] 提取护理事件...")
        extractor = EventExtractor()
        handover_events = extractor.extract_handover_events(handover_text)
        print(f"[*] 提取到 {len(handover_events)} 个交班事件")

        if not handover_events:
            print("[!] 警告：未提取到任何交班事件，请检查输入文件格式")
            # 继续执行，只是没有事件而已

        # 3. 加载执行记录
        print(f"[*] 读取执行记录: {records_csv}")
        execution_records = load_execution_records(records_csv)
        print(f"[*] 加载了 {len(execution_records)} 条执行记录")

        # 4. 时序对齐
        print("[*] 执行时序对齐...")
        alignment_engine = AlignmentEngine(window_minutes=window_minutes)
        alignment_results, unmatched_handover, unmatched_records = \
            alignment_engine.align_by_patient(handover_events, execution_records)
        print(f"[*] 对齐完成：匹配 {sum(1 for r in alignment_results if r.is_matched)} 个，"
              f"交班未匹配 {len(unmatched_handover)} 个，"
              f"记录未匹配 {len(unmatched_records)} 个")

        # 5. 计算一致性分数
        print("[*] 计算一致性评分...")
        scoring_engine = ScoringEngine()
        scoring_result = scoring_engine.calculate_score(alignment_results, unmatched_records)
        print(f"[*] 评分结果: {scoring_result.total_score} 分 ({scoring_result.score_grade})")
        print(f"    {scoring_result.summary}")

        # 6. 生成HTML报告
        print("[*] 生成HTML报告...")
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        report_gen = ReportGenerator()
        report_file = output_path / "handover_consistency_report.html"
        report_gen.generate(scoring_result, str(report_file))
        print(f"[*] 报告已生成: {report_file}")

        # 7. 打印CLI摘要
        print("\n" + "=" * 60)
        print("护理交班一致性打分结果")
        print("=" * 60)
        print(f"总分: {scoring_result.total_score} 分 ({scoring_result.score_grade})")
        print(f"提及且已执行: {scoring_result.mentioned_and_executed} 项")
        print(f"提及但未执行: {scoring_result.mentioned_not_executed} 项")
        print(f"未提及但执行: {scoring_result.not_mentioned_executed} 项")
        print("=" * 60)

        return 0

    except FileNotFoundError as e:
        print(f"[错误] 文件未找到: {e}")
        return 1
    except ValueError as e:
        print(f"[错误] 数据格式错误: {e}")
        return 1
    except Exception as e:
        print(f"[错误] 处理失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


def run_interactive_mode(window_minutes: float = 30.0) -> int:
    """交互模式：引导用户逐步输入

    Args:
        window_minutes: 滑动窗口大小（分钟）

    Returns:
        0表示成功，非0表示失败
    """
    try:
        print("\n" + "=" * 60)
        print("护理交班一致性打分工具 - 交互模式")
        print("=" * 60)

        # 1. 选择输入模式
        print("\n请选择交班记录输入方式：")
        print("  1. 从文本文件读取")
        print("  2. 从音频文件读取（需要 Whisper）")
        choice = input("\n请输入选项 (1/2): ").strip()

        if choice == "1":
            handover_path = input("请输入交班文本文件路径: ").strip()
            if not os.path.exists(handover_path):
                print(f"[错误] 文件不存在: {handover_path}")
                return 1
            voice_handler = VoiceInputHandler()
            handover_text = voice_handler.transcribe(handover_path)
        elif choice == "2":
            audio_path = input("请输入音频文件路径: ").strip()
            if not os.path.exists(audio_path):
                print(f"[错误] 文件不存在: {audio_path}")
                return 1
            voice_handler = VoiceInputHandler()
            handover_text = voice_handler.transcribe(audio_path)
        else:
            print("[错误] 无效选项")
            return 1

        print(f"\n[*] 交班记录处理完成，字符数: {len(handover_text)}")

        # 2. 提取事件
        print("[*] 提取护理事件...")
        extractor = EventExtractor()
        handover_events = extractor.extract_handover_events(handover_text)
        print(f"[*] 提取到 {len(handover_events)} 个交班事件")

        if not handover_events:
            print("[!] 警告：未提取到任何交班事件")
            # 允许继续

        # 3. 加载执行记录
        records_path = input("\n请输入执行记录CSV文件路径: ").strip()
        if not os.path.exists(records_path):
            print(f"[错误] 文件不存在: {records_path}")
            return 1

        print(f"[*] 读取执行记录: {records_path}")
        execution_records = load_execution_records(records_path)
        print(f"[*] 加载了 {len(execution_records)} 条执行记录")

        # 4. 对齐和评分
        print("[*] 执行时序对齐...")
        alignment_engine = AlignmentEngine(window_minutes=window_minutes)
        alignment_results, unmatched_handover, unmatched_records = \
            alignment_engine.align_by_patient(handover_events, execution_records)

        print("[*] 计算一致性评分...")
        scoring_engine = ScoringEngine()
        scoring_result = scoring_engine.calculate_score(alignment_results, unmatched_records)

        # 5. 显示结果
        print("\n" + "=" * 60)
        print("护理交班一致性打分结果")
        print("=" * 60)
        print(f"总分: {scoring_result.total_score} 分 ({scoring_result.score_grade})")
        print(f"提及且已执行: {scoring_result.mentioned_and_executed} 项")
        print(f"提及但未执行: {scoring_result.mentioned_not_executed} 项")
        print(f"未提及但执行: {scoring_result.not_mentioned_executed} 项")
        print("=" * 60)

        # 6. 是否生成报告
        gen_report = input("\n是否生成HTML报告? (y/n): ").strip().lower()
        if gen_report == "y":
            output_dir = input("请输入报告输出目录: ").strip()
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)

            report_gen = ReportGenerator()
            report_file = output_path / "handover_consistency_report.html"
            report_gen.generate(scoring_result, str(report_file))
            print(f"[*] 报告已生成: {report_file}")

        return 0

    except FileNotFoundError as e:
        print(f"[错误] 文件未找到: {e}")
        return 1
    except ValueError as e:
        print(f"[错误] 数据格式错误: {e}")
        return 1
    except KeyboardInterrupt:
        print("\n\n[中断] 用户取消操作")
        return 0
    except Exception as e:
        print(f"[错误] 处理失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


def main():
    """主入口函数"""
    parser = argparse.ArgumentParser(
        description="护理交班语音与执行记录一致性打分工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 交互模式
  python -m src.main --interactive

  # 批处理模式（文本）
  python -m src.main --handover data/sample_handover.txt --records data/sample_execution_records.csv --output ./output

  # 批处理模式（音频，需要 Whisper）
  python -m src.main --handover recording.mp3 --records data/sample_execution_records.csv --output ./output

  # 自定义窗口大小
  python -m src.main --handover data/sample_handover.txt --records data/sample_execution_records.csv --output ./output --window 60
        """
    )

    # 互斥组：交互模式 vs 批处理模式
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--interactive",
        action="store_true",
        help="交互模式：引导用户逐步输入"
    )
    mode_group.add_argument(
        "--handover",
        type=str,
        help="批处理模式：交班文本或音频文件路径"
    )

    # 批处理模式参数
    parser.add_argument(
        "--records",
        type=str,
        help="批处理模式：执行记录CSV文件路径"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="./output",
        help="批处理模式：报告输出目录（默认: ./output）"
    )
    parser.add_argument(
        "--window",
        type=float,
        default=30.0,
        help="滑动窗口大小，单位分钟（默认: 30）"
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="启用LLM解释功能（默认关闭）"
    )

    args = parser.parse_args()

    # 验证参数
    if args.interactive:
        # 交互模式
        return run_interactive_mode(window_minutes=args.window)
    elif args.handover:
        # 批处理模式
        if not args.records:
            parser.error("批处理模式需要指定 --records 参数")
            return 1
        return run_batch_mode(
            handover_input=args.handover,
            records_csv=args.records,
            output_dir=args.output,
            window_minutes=args.window,
            use_llm=args.use_llm
        )
    else:
        # 默认进入交互模式
        return run_interactive_mode(window_minutes=args.window)


if __name__ == "__main__":
    sys.exit(main())