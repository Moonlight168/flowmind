"""统一测试入口：分层跑 pytest / 接口冒烟 / agent 评测，汇总成一份 md 报告。

用法：
    python scripts/run_test_suite.py                 # pytest（不含 e2e）+ 接口 + 评测
    python scripts/run_test_suite.py --layer pytest  # 只跑 pytest
    python scripts/run_test_suite.py --layer api     # 只跑接口用例（含异常与压测）
    python scripts/run_test_suite.py --layer evals   # 只跑 agent 评测
    python scripts/run_test_suite.py --with-e2e      # 把页面级 Playwright 也带上

报告落在仓库 docs/test-reports/TEST_REPORT_<时间戳>.md。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_ROOT.parents[1]
REPORT_DIR = REPO_ROOT / "docs" / "test-reports"

PYTEST_LAYERS = ("tests/unit", "tests/system", "tests/integration")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="FlowMind 分层测试与报告")
    parser.add_argument(
        "--layer",
        default="all",
        choices=["all", "pytest", "api", "evals"],
        help="只跑某一层, 默认全部",
    )
    parser.add_argument(
        "--evals-dataset",
        default="all",
        choices=["category", "basic", "form", "flow", "all"],
        help="评测数据集, 默认 all",
    )
    parser.add_argument(
        "--with-e2e", action="store_true", help="pytest 层带上页面级 e2e"
    )
    parser.add_argument("--out", help="报告路径, 默认 docs/test-reports/ 下带时间戳")
    return parser.parse_args(argv)


def run_command(command: list[str], timeout: int) -> tuple[int, str]:
    """执行子进程并返回退出码与合并输出；超时视为失败。"""
    try:
        finished = subprocess.run(
            command,
            cwd=str(SERVICE_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, f"命令超时（{timeout}s）：{' '.join(command)}"
    except FileNotFoundError as error:
        return 127, f"命令不存在：{error}"
    return finished.returncode, (finished.stdout or "") + (finished.stderr or "")


def truncate(text: str, limit: int = 12_000) -> str:
    """报告里保留有价值的尾部（pytest 失败摘要在末尾）。"""
    if len(text) <= limit:
        return text
    return "…（前段省略）\n" + text[-limit:]


def section_pytest(args: argparse.Namespace) -> tuple[str, str]:
    """pytest 层：单元 / 系统 / 集成，可选 e2e。"""
    paths = list(PYTEST_LAYERS)
    if args.with_e2e:
        paths.append("tests/e2e")
    command = [sys.executable, "-m", "pytest", *paths, "-q", "--no-header"]
    code, output = run_command(command, timeout=3_600)
    verdict = "通过" if code == 0 else f"失败（exit={code}）"
    return f"## pytest（{' '.join(paths)}）→ {verdict}", output


def section_api(args: argparse.Namespace) -> tuple[str, str]:
    """接口层：正常 / 异常 / 压测三套用例。"""
    command = [sys.executable, "scripts/api_smoke.py", "--suite", "all"]
    code, output = run_command(command, timeout=1_800)
    verdict = "通过" if code == 0 else f"存在失败或拒绝（exit={code}）"
    return f"## 接口层 api_smoke（normal + exception + load）→ {verdict}", output


def section_evals(args: argparse.Namespace) -> tuple[str, str]:
    """评测层：Langfuse 数据集实验。"""
    command = [
        sys.executable,
        "scripts/run_evaluation.py",
        args.evals_dataset,
    ]
    code, output = run_command(command, timeout=7_200)
    verdict = "通过" if code == 0 else f"失败（exit={code}）"
    return f"## agent 评测（{args.evals_dataset}）→ {verdict}", output


def build_sections(args: argparse.Namespace) -> list[tuple[str, str]]:
    """按 --layer 收集各层结果。"""
    collected: list[tuple[str, str]] = []
    if args.layer in ("all", "pytest"):
        collected.append(section_pytest(args))
    if args.layer in ("all", "api"):
        collected.append(section_api(args))
    if args.layer in ("all", "evals"):
        collected.append(section_evals(args))
    return collected


def render_report(sections: list[tuple[str, str]], elapsed: float) -> str:
    """拼 md 报告正文。"""
    lines = [
        "# FlowMind 测试报告",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 服务目录：`{SERVICE_ROOT}`",
        f"- 总耗时：{elapsed / 60:.1f} 分钟",
        f"- 分层结果：{len(sections)} 段",
        "",
        "分层与判定口径见 `tests/README.md`；本条命令的各层原始输出见下。",
        "",
    ]
    for title, output in sections:
        lines.extend([title, "", "```text", truncate(output).rstrip(), "```", ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """入口：跑完写报告，报告路径打到 stdout。"""
    args = parse_args(argv)
    started = datetime.now()
    sections = build_sections(args)
    elapsed = (datetime.now() - started).total_seconds()

    if args.out:
        report_path = Path(args.out)
    else:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = started.strftime("%Y%m%d-%H%M%S")
        report_path = REPORT_DIR / f"TEST_REPORT_{stamp}.md"

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_report(sections, elapsed), encoding="utf-8")
    print(f"报告已生成：{report_path}")
    for title, _ in sections:
        print(title)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
