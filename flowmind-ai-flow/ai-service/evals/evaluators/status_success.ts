/**
 * FlowMind 设计评测的唯一 Langfuse Code Evaluator。
 *
 * 每一轮按 expect 校验状态、产物字段、回复禁用词和产物是否保持不变；
 * 任一断言失败时在 comment 中给出首个失败轮次与原因。
 */

type Score = {
  name: string;
  value: number;
  dataType: "NUMERIC";
  comment: string;
};

type EvaluationContext = {
  observation?: { output?: unknown };
};

type TurnResult = {
  index: number;
  output: Record<string, unknown>;
  hasOutput: boolean;
  statusOk: boolean;
  reasons: string[];
};

const SUCCESS_STATUSES = new Set(["ready", "needs_input"]);
const DEFAULT_FORBIDDEN = [
  "form_key",
  "search_forms",
  "候选角色",
  "validate",
  "widgetList",
  "bpmn_xml",
];

function decodeValue(value: unknown): unknown {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value);
  } catch {
    return value;
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function outputsOf(output: Record<string, unknown>): Record<string, unknown>[] {
  const turns = output.turn_outputs;
  if (Array.isArray(turns) && turns.length > 0) {
    return turns.map(asRecord);
  }
  return [output];
}

function hasOutput(output: Record<string, unknown>): boolean {
  const status = String(output.status ?? "").trim();
  if (!status) return false;
  const message = typeof output.message === "string" ? output.message.trim() : "";
  const formData = asRecord(output.form_data);
  return message.length > 0 || Object.keys(formData).length > 0;
}

function artifactText(output: Record<string, unknown>): string {
  const parts: string[] = [];
  const visit = (value: unknown): void => {
    if (typeof value === "string") {
      parts.push(value);
      return;
    }
    if (Array.isArray(value)) {
      value.forEach(visit);
      return;
    }
    if (value !== null && typeof value === "object") {
      Object.values(value as Record<string, unknown>).forEach(visit);
    }
  };
  visit(output.form_data);
  visit(output.pending_entities);
  return parts.join("\n");
}

function evaluateTurn(
  output: Record<string, unknown>,
  index: number,
): TurnResult {
  const expect = asRecord(output.expect);
  const status = String(output.status ?? "");
  const message = typeof output.message === "string" ? output.message : "";
  const reasons: string[] = [];
  const expectedStatus =
    typeof expect.status === "string" ? expect.status : "";

  const statusOk = expectedStatus
    ? status === expectedStatus
    : SUCCESS_STATUSES.has(status);
  if (!statusOk) {
    reasons.push(
      expectedStatus
        ? `期望 status=${expectedStatus}，实际 ${status || "空"}`
        : `状态 ${status || "空"} 不是 ready / needs_input`,
    );
  }

  const forbidden = [
    ...DEFAULT_FORBIDDEN,
    ...asStringArray(expect.reply_forbidden),
  ];
  const hitForbidden = [...new Set(forbidden)].filter((word) =>
    message.includes(word),
  );
  if (hitForbidden.length > 0) {
    reasons.push(`回复出现内部术语：${hitForbidden.join("、")}`);
  }

  const mustContainReply = asStringArray(expect.reply_contains);
  const missingReply = mustContainReply.filter((word) => !message.includes(word));
  if (missingReply.length > 0) {
    reasons.push(`回复缺少提示词：${missingReply.join("、")}`);
  }

  const artifact = artifactText(output);
  const mustHave = asStringArray(expect.must_have);
  const missingArtifact = mustHave.filter((item) => !artifact.includes(item));
  if (missingArtifact.length > 0) {
    reasons.push(`产物缺少：${missingArtifact.join("、")}`);
  }

  const mustNotHave = asStringArray(expect.must_not_have);
  const leftover = mustNotHave.filter((item) => artifact.includes(item));
  if (leftover.length > 0) {
    reasons.push(`产物仍包含：${leftover.join("、")}`);
  }

  if (expect.unchanged === true && output.artifact_changed !== false) {
    reasons.push("期望产物保持不变，但检测到变更");
  }

  return { index, output, hasOutput: hasOutput(output), statusOk, reasons };
}

function failureComment(results: TurnResult[]): string {
  const failed = results.filter((item) => !item.hasOutput || item.reasons.length > 0);
  if (failed.length === 0) return "";
  return failed
    .slice(0, 3)
    .map((item) => `第 ${item.index + 1} 轮：${item.reasons.join("；") || "无有效输出"}`)
    .join(" | ");
}

function score(name: string, passed: boolean, comment: string): Score {
  return { name, value: passed ? 1 : 0, dataType: "NUMERIC", comment };
}

function evaluate(ctx: EvaluationContext): { scores: Score[] } {
  const output = asRecord(decodeValue(ctx.observation?.output));
  const turns = outputsOf(output);
  const results = turns.map(evaluateTurn);

  const outputPresent =
    results.length > 0 && results.every((item) => item.hasOutput);
  const statusSuccess =
    results.length > 0 && results.every((item) => item.statusOk);
  const expectationsPass =
    results.length > 0 && results.every((item) => item.reasons.length === 0);
  const casePass = outputPresent && expectationsPass;
  const reasons = failureComment(results);

  return {
    scores: [
      score("has_output", outputPresent, "每轮均返回有效输出"),
      score(
        "status_success",
        statusSuccess,
        statusSuccess ? "每轮状态符合期望" : reasons || "存在状态不符合期望的轮次",
      ),
      score(
        "expectations_pass",
        expectationsPass,
        expectationsPass ? "每轮产物与回复断言均通过" : reasons,
      ),
      score(
        "case_pass",
        casePass,
        casePass ? "输出有效且每轮期望均通过" : reasons || "存在无效输出",
      ),
    ],
  };
}