"""线上环境接口级用例执行器（正常 / 异常 / 压测）。

只依赖标准库，直接对已部署的演示站跑 AI 设计接口用例，跑完输出 Markdown 报告。
与 pytest 那套（tests/）互补：tests 验证代码，这里验证"线上真的这样表现"。

用法：
    # 全部用例（需要登录 Token，见 README）
    python scripts/api_smoke.py --token <Admin-Token>

    # 只跑异常用例
    python scripts/api_smoke.py --token <Token> --suite exception

    # 压测：5 并发、每例 5 次
    python scripts/api_smoke.py --token <Token> --suite load --concurrency 5

    # Token 也可以走环境变量
    FLOWMIND_TOKEN=<Token> python scripts/api_smoke.py

判定口径：
    ok      —— 必须收到 done 事件且 status 为 ready / needs_input
    reject  —— 必须是 4xx，或收到 error 事件（说明服务端正确拒绝了脏输入）
    any     —— 只记录，不判定（压测稳定性统计）
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_BASE_URL = "https://flowmind.dpdns.org"
API_PREFIX = "/prod-api/flowmind-ai"
DEFAULT_TIMEOUT = 90
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
BAD_TOKEN = "invalid.token.value"


@dataclass(frozen=True)
class Case:
    """一条接口级用例。"""

    case_id: str
    suite: str
    title: str
    endpoint: str
    payload: dict[str, Any]
    expect: str
    note: str = ""
    # token：用传入的真实 Token；none：不带凭证；bad：伪造 Token
    auth: str = "token"


@dataclass
class Result:
    """一次执行结果。"""

    case: Case
    verdict: str
    http_status: int
    elapsed: float
    detail: str = ""
    error: str = ""


def _payload(user_input: str, thread_id: str, **extra: Any) -> dict[str, Any]:
    """构造设计接口请求体，默认字段与前端保持一致。"""
    body: dict[str, Any] = {"user_input": user_input, "thread_id": thread_id}
    body.update(extra)
    return body


def build_cases() -> list[Case]:
    """返回全部接口用例；thread_id 在执行时按用例唯一化。"""
    long_text = "设计一个员工入职登记表，" + "包含姓名、部门、入职日期、岗位、" * 20
    return [
        # ---------- 正常 ----------
        Case(
            "api-form-basic",
            "normal",
            "表单设计：3 字段常规需求",
            "/form",
            _payload(
                "设计请假申请表，包含请假事由、开始日期和结束日期", "api-form-basic"
            ),
            "ok",
        ),
        Case(
            "api-form-multiturn",
            "normal",
            "表单设计：多轮增量（第 2 轮是否续接上下文）",
            "/form",
            _payload(
                "再加一个请假天数，数字类型，必填",
                "api-form-multiturn",
                current_form_data={
                    "form_name": "请假申请单",
                    "widgetList": [
                        {
                            "type": "input",
                            "formItemFlag": True,
                            "options": {"name": "reason", "label": "请假事由"},
                        }
                    ],
                    "formConfig": {},
                },
            ),
            "ok",
        ),
        Case(
            "api-flow-basic",
            "normal",
            "流程设计：三节点请假流程（含办理人）",
            "/flow",
            _payload(
                "员工请假审批：员工提交申请，主管审批，审批人为 admin，通过后结束",
                "api-flow-basic",
            ),
            "ok",
        ),
        Case(
            "api-category-basic",
            "normal",
            "分类设计：新增一个业务分类",
            "/category",
            _payload("创建一个市场推广分类，编码 marketing", "api-category-basic"),
            "ok",
        ),
        # ---------- 异常 ----------
        Case(
            "api-form-empty-input",
            "exception",
            "表单设计：user_input 为空字符串",
            "/form",
            _payload("", "api-form-empty-input"),
            "clarify",
            "服务端不拒绝，期望 done + needs_input（AI 反问）",
        ),
        Case(
            "api-form-blank-input",
            "exception",
            "表单设计：user_input 全是空格",
            "/form",
            _payload("     ", "api-form-blank-input"),
            "clarify",
            "期望 done + needs_input",
        ),
        Case(
            "api-form-bad-artifact",
            "exception",
            "表单设计：current_form_data 结构非法",
            "/form",
            _payload(
                "把请假事由改成多行",
                "api-form-bad-artifact",
                current_form_data={"widgetList": "not-a-list"},
            ),
            "reject",
            "期望 422 或 error 事件，不应 500",
        ),
        Case(
            "api-form-too-long",
            "exception",
            "表单设计：超长输入（约 600 字）",
            "/form",
            _payload(long_text, "api-form-too-long"),
            "any",
            "观察是否截断、超时或报错",
        ),
        Case(
            "api-form-special-chars",
            "exception",
            "表单设计：emoji + 引号 + SQL 片段",
            "/form",
            _payload(
                '创建表单，字段名包含 😀 <b>粗体</b> \' OR 1=1 -- "双引号"',
                "api-form-special-chars",
            ),
            "ok",
            "不应 500，字段名应被安全处理",
        ),
        Case(
            "api-no-token",
            "exception",
            "表单设计：不带 Token 直接调用",
            "/form",
            _payload("设计一个请假表", "api-no-token"),
            "reject",
            "期望 401/403",
            auth="none",
        ),
        Case(
            "api-bad-token",
            "exception",
            "表单设计：伪造 Token 调用",
            "/form",
            _payload("设计一个请假表", "api-bad-token"),
            "reject",
            "期望 401/403",
            auth="bad",
        ),
        Case(
            "api-unknown-endpoint",
            "exception",
            "不存在的设计端点 /design/nope",
            "/nope",
            _payload("设计一个请假表", "api-unknown-endpoint"),
            "reject",
            "期望 404",
        ),
        # ---------- 压测 ----------
        Case(
            "load-form-c3",
            "load",
            "表单设计：3 并发",
            "/form",
            _payload("设计设备报修单，包含设备编号、故障描述、报修人", "load-form-c3"),
            "any",
        ),
        Case(
            "load-form-c5",
            "load",
            "表单设计：5 并发",
            "/form",
            _payload(
                "设计访客登记表，包含姓名、来访单位、被访人、来访时间", "load-form-c5"
            ),
            "any",
        ),
        Case(
            "load-flow-c3",
            "load",
            "流程设计：3 并发",
            "/flow",
            _payload(
                "采购申请审批：申请人提交，部门经理审批，金额大于 5000 时总经理审批",
                "load-flow-c3",
            ),
            "any",
        ),
    ]


def _json_code(body: str) -> int | None:
    """从网关返回的 JSON 体里取业务码，取不到返回 None。"""
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return None
    code = payload.get("code") if isinstance(payload, dict) else None
    return code if isinstance(code, int) else None


def post_sse(
    base_url: str,
    token: str | None,
    endpoint: str,
    payload: dict[str, Any],
    timeout: int,
) -> tuple[int, list[dict[str, Any]], float, str]:
    """调用 SSE 设计接口直到 done/error 事件，返回状态码、事件、耗时、错误。"""
    url = f"{base_url.rstrip('/')}{API_PREFIX}/design{endpoint}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        # 线上 Nginx/WAF 会针对非浏览器 UA 直接返回 403，必须带真实 UA
        "User-Agent": USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["Cookie"] = f"Admin-Token={token}"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    events: list[dict[str, Any]] = []
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            if "text/event-stream" not in content_type:
                # 网关鉴权失败时用 HTTP 200 承载 {"code":401,...}，必须单独识别
                body = response.read().decode("utf-8", errors="replace")
                events.append(
                    {"type": "gateway", "raw": body[:200], "code": _json_code(body)}
                )
                return status, events, time.perf_counter() - started, ""
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload_text = line.removeprefix("data:").strip()
                try:
                    event = json.loads(payload_text)
                except json.JSONDecodeError:
                    continue
                events.append(event)
                if event.get("type") in {"done", "error"}:
                    break
            return status, events, time.perf_counter() - started, ""
    except urllib.error.HTTPError as exc:
        # 4xx/5xx 是有效判定依据（例如鉴权失败、DTO 校验失败），不算网络故障
        return exc.code, events, time.perf_counter() - started, ""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, events, time.perf_counter() - started, type(exc).__name__


def judge(
    case: Case, status: int, events: list[dict[str, Any]], error: str
) -> tuple[str, str]:
    """按用例期望给出判定与说明。"""
    done = next((e for e in events if e.get("type") == "done"), None)
    failed = next((e for e in events if e.get("type") == "error"), None)
    gateway = next((e for e in events if e.get("type") == "gateway"), None)
    if error:
        return "fail", f"请求异常：{error}"
    if case.expect == "reject":
        if status >= 400:
            return "pass", f"已拒绝（HTTP {status}）"
        if failed:
            return "pass", f"已拒绝（error 事件：{failed.get('message', '')[:60]}）"
        if gateway is not None:
            code = gateway.get("code")
            if code and code >= 400:
                note = "（HTTP 200 伪装，见缺陷 F2）" if status == 200 else ""
                return "pass", f"已按业务码拒绝：code={code}{note}"
            return (
                "fail",
                f"网关放行，HTTP {status}，body={gateway.get('raw', '')[:60]}",
            )
        return "fail", f"未拒绝，HTTP {status}"
    if case.expect == "ok":
        if status >= 400:
            return "fail", f"HTTP {status}"
        if done is None:
            return "fail", "未收到 done 事件"
        output_status = str(done.get("status", ""))
        if output_status in {"ready", "needs_input"}:
            return "pass", f"status={output_status}"
        return "fail", f"status={output_status or 'unknown'}"
    if gateway is not None and (gateway.get("code") or 0) >= 400:
        return "fail", f"网关/鉴权拒绝 code={gateway.get('code')}（Token 可能已过期）"
    if case.expect == "clarify":
        if status >= 400:
            return "fail", f"HTTP {status}"
        if done is None:
            return "fail", "未收到 done 事件（应反问用户）"
        output_status = str(done.get("status", ""))
        if output_status == "needs_input":
            return "pass", f"已反问：{str(done.get('message', ''))[:40]}"
        return "fail", f"未反问，status={output_status or 'unknown'}"
    # any：只记录（压测用）
    if done is not None:
        output_status = str(done.get("status", ""))
        if output_status == "error":
            return "info", (
                f"error：{done.get('error_type', '')} "
                f"{str(done.get('message', ''))[:50]}"
            )
        return "info", f"status={output_status}"
    if failed is not None:
        return "info", f"error：{str(failed.get('message', ''))[:50]}"
    return "info", f"HTTP {status}，无终态事件"


def run_case(
    case: Case, base_url: str, token: str | None, timeout: int, repeat: int
) -> list[Result]:
    """执行一条用例（压测用例按 repeat 次数统计）。"""
    results: list[Result] = []
    for index in range(max(repeat, 1)):
        payload = dict(case.payload)
        thread_id = f"{case.payload.get('thread_id', case.case_id)}-{uuid4().hex[:8]}"
        payload["thread_id"] = thread_id
        if index:
            payload["thread_id"] = f"{thread_id}-r{index}"
        case_token = token
        if case.auth == "none":
            case_token = None
        elif case.auth == "bad":
            case_token = BAD_TOKEN
        status, events, elapsed, error = post_sse(
            base_url, case_token, case.endpoint, payload, timeout
        )
        verdict, detail = judge(case, status, events, error)
        results.append(
            Result(
                case=case,
                verdict=verdict,
                http_status=status,
                elapsed=elapsed,
                detail=detail,
                error=error,
            )
        )
    return results


def summarize(results: list[Result]) -> dict[str, Any]:
    """统计通过率、限流次数与耗时分布。"""
    total = len(results)
    passed = sum(1 for item in results if item.verdict == "pass")
    failed = sum(1 for item in results if item.verdict == "fail")
    infos = [item for item in results if item.verdict == "info"]
    limited = sum(1 for item in results if "已有 AI 任务" in item.detail)
    errors = [
        item
        for item in results
        if item.verdict == "info" and item.detail.startswith("error")
    ]
    durations = [item.elapsed for item in results if item.elapsed > 0]
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "info": len(infos),
        "limited": limited,
        "errors": len(errors),
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "avg": round(statistics.mean(durations), 1) if durations else 0.0,
        "p95": round(statistics.quantiles(durations, n=20)[-1], 1)
        if len(durations) >= 5
        else (round(max(durations), 1) if durations else 0.0),
    }


def render_report(
    results: list[Result], base_url: str, suite: str, concurrency: int
) -> str:
    """生成 Markdown 报告。"""
    stats = summarize(results)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# 接口级用例执行报告",
        "",
        f"- 执行时间：{now}",
        f"- 目标环境：{base_url}",
        f"- 用例范围：{suite}",
        f"- 并发度：{concurrency}",
        f"- 合计 {stats['total']} 次请求，通过 {stats['passed']}，失败 "
        f"{stats['failed']}，仅记录 {stats['info']}，通过率 {stats['pass_rate']}%",
        f"- 压测口径：被单用户并发锁拒绝 {stats['limited']} 次，"
        f"终态为 error {stats['errors']} 次",
        f"- 耗时：平均 {stats['avg']} s，P95 {stats['p95']} s",
        "",
        "| 用例 | 类别 | 结果 | HTTP | 耗时(s) | 说明 |",
        "|---|---|---|---|---|---|",
    ]
    for item in results:
        lines.append(
            f"| {item.case.case_id} | {item.case.suite} | {item.verdict} | "
            f"{item.http_status or '-'} | {item.elapsed:.1f} | "
            f"{item.detail.replace('|', '/')} |"
        )
    failures = [item for item in results if item.verdict == "fail"]
    if failures:
        lines += ["", "## 失败明细", ""]
        for item in failures:
            lines.append(
                f"- **{item.case.case_id}**（{item.case.title}）："
                f"{item.detail}｜HTTP {item.http_status or '-'}"
            )
    lines += [
        "",
        "## 判定口径",
        "",
        "- `ok`：必须收到 `done` 事件且 `status` 为 `ready` / `needs_input`；",
        "- `clarify`：必须 `done` 且 `status=needs_input`（AI 主动反问属正确行为）；",
        "- `reject`：必须 4xx 或 `error` 事件；",
        "- `any`：只记录状态与耗时（用于压测稳定性统计）。",
        "",
    ]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="线上接口级用例执行器")
    parser.add_argument(
        "--base-url", default=os.getenv("FLOWMIND_BASE_URL", DEFAULT_BASE_URL)
    )
    parser.add_argument("--token", default=os.getenv("FLOWMIND_TOKEN", ""))
    parser.add_argument(
        "--suite", default="all", choices=["normal", "exception", "load", "all"]
    )
    parser.add_argument("--concurrency", type=int, default=3, help="仅压测用例生效")
    parser.add_argument(
        "--case-id", nargs="*", default=None, help="只跑指定用例（可多个）"
    )
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument(
        "--out", default="", help="报告输出路径，默认 docs/API_SMOKE_<时间>.md"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cases = build_cases()
    if args.case_id:
        cases = [case for case in cases if case.case_id in set(args.case_id)]
    if args.suite != "all":
        cases = [case for case in cases if case.suite == args.suite]
    if not cases:
        print("没有匹配的用例")
        return 2

    results: list[Result] = []
    for case in cases:
        if case.suite == "load":
            workers = max(args.concurrency, 1)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(
                        run_case, case, args.base_url, args.token, args.timeout, 1
                    )
                    for _ in range(workers)
                ]
                for future in futures:
                    results.extend(future.result())
        else:
            results.extend(run_case(case, args.base_url, args.token, args.timeout, 1))

    report = render_report(results, args.base_url, args.suite, args.concurrency)
    out_path = Path(
        args.out or Path("docs") / f"API_SMOKE_{datetime.now():%Y%m%d-%H%M%S}.md"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n报告已写入：{out_path}")
    return 0 if all(item.verdict != "fail" for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
