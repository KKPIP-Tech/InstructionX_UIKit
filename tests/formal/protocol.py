# -*- coding: utf-8 -*-
"""双向回放协议。先采集组件状态，再把输入发给 Lean，始终逐步保留两边的输出。"""

from dataclasses import dataclass
import json
import re

ALLOWED = frozenset(("propext", "Classical.choice", "Quot.sound"))
HEADER = "IX-TRACE "
VERSION = "4.24.0"


@dataclass(frozen=True)
class Scenario:
    """原生用例的输入。已知问题由独立的判据核实，不能只凭运行结果匹配就通过。"""

    name: str
    events: list[list[int]]
    defect: str = ""


def validate(rows):
    """只允许 JSON 自然数，避免 Python 的 True、1.0 与 1 比较相等。"""
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少操作或状态")
    for row in rows:
        if not isinstance(row, list) or not row or any(type(n) is not int or n < 0 for n in row):
            raise ValueError(f"轨迹行无效 {row!r}")


def audit_laws(names, output):
    """对无回放输出的独立 Lean 文件核对定理和全部公理。"""
    laws, _ = _audit(names, output, trace=False)
    return laws


def audit(names, output):
    return _audit(names, output, trace=True)


def _audit(names, output, *, trace):
    """强制核对声明清单和每条实际公理输出，拒绝占位证明及未知公理。"""
    names = list(names)
    if not names or len(set(names)) != len(names):
        raise ValueError("空定理集或重复声明")
    axioms, result = {}, None
    for line in output.splitlines():
        if not line.strip():
            continue
        if trace and line.startswith(HEADER):
            if result is not None:
                raise ValueError("多份轨迹输出")
            result = json.loads(line[len(HEADER):])
            if not isinstance(result, list) or len(result) != 3:
                raise ValueError("轨迹输出格式不符")
            continue
        match = re.fullmatch(r"'([^']+)' (?:does not depend on any axioms|depends on axioms: \[([^\]]+)\])", line)
        if not match:
            raise ValueError(f"未核实的 Lean 输出 {line[:160]}")
        theorem, uses = match.groups()
        dependencies = uses.split(", ") if uses else []
        if theorem in axioms or not set(dependencies) <= ALLOWED:
            raise ValueError(f"重复或存在未许可依赖 {theorem} {dependencies}")
        axioms[theorem] = dependencies
    if set(names) != axioms.keys() or (trace and result is None):
        raise ValueError(f"定理或回放清单不符 {set(names) ^ axioms.keys()}")
    return axioms, result


def compare(label, inputs, real, model):
    validate(inputs)
    validate(real)
    if model is None:
        raise AssertionError(f"{label} 模型未接纳该轨迹，先核对真实需求和映射 {inputs}")
    validate(model)
    if not len(inputs) == len(real) == len(model):
        raise AssertionError(f"{label} 长度不同，动作 {len(inputs)}，实测 {len(real)}，模型 {len(model)}")
    for i, (observed, expected) in enumerate(zip(real, model, strict=True)):
        if observed != expected:
            raise AssertionError(f"{label} 第 {i+1} 步首次分歧，前缀 {inputs[:i+1]}，"
                                 f"实测 {observed}，模型 {expected}。核查需求、轨迹映射与实现。")


def source(name, body):
    """仅拼接仓库受控的证明源码和固定入口。用户操作以 JSON 数据传递。"""
    if not re.fullmatch(r"[A-Z][a-zA-Z0-9]*", name):
        raise ValueError("模型名无效")
    if re.search(r"\b(sorry|admit|axiom|native_decide|unsafe)\b", body):
        raise ValueError("证明文件含占位符、额外公理或不受支持的求值方式")
    namespace = "IX" + name
    names = [namespace + "." + n for n in re.findall(r"(?m)^theorem (\w+)\b", body)]
    if not names or len(set(names)) != len(names):
        raise ValueError("缺少明确的定理声明")
    return names, "import Lean.Data.Json\n" + body + f"""
open Lean
def main : IO Unit := do
  let .ok actual := (Json.parse (← (← IO.getStdin).getLine)).bind
      (fromJson? (α := List (List (List Nat)))) | throw (IO.userError "回放输入无效")
  let generated := {namespace}.cases
  let prediction := {namespace}.replay
  IO.println ("{HEADER}" ++ (toJson [toJson (actual.map prediction), toJson generated,
    toJson (generated.map prediction)]).compress)
"""
