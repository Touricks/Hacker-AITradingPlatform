from __future__ import annotations

import json
from typing import Any

from .llm_client import LLMError, OpenAICompatibleClient


def generate_training_conclusion(payload: dict[str, Any], heuristic_report: dict[str, Any]) -> dict[str, Any]:
    messages = [
        {
            "role": "system",
            "content": (
                "你是交易行为训练反馈引擎。只输出 JSON 对象，不要 Markdown。"
                "只能评估交易计划完整度、行为风险和训练任务，不能提供买卖建议、买卖点或收益承诺。"
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": "根据用户交易意图和交易计划，给出训练反馈结论。不要判断个股是否值得买卖。",
                    "user_payload": payload,
                    "heuristic_report": heuristic_report,
                    "required_schema": {
                        "training_decision": "string",
                        "risk_tags": ["string"],
                        "missing_fields": ["string"],
                        "training_tasks": ["string"],
                        "summary": "string",
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]
    return OpenAICompatibleClient().chat_json(messages, schema_name="training_conclusion")


def generate_review_conclusion(trade_document: dict[str, Any], heuristic_report: dict[str, Any]) -> dict[str, Any]:
    messages = [
        {
            "role": "system",
            "content": (
                "你是交易复盘审阅引擎。只输出 JSON 对象，不要 Markdown。"
                "只能做交易过程复盘、错误归因和训练规则生成，不能提供个股推荐、买卖点或收益承诺。"
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": "根据交易表格转换后的 JSON 文档，审阅用户交易过程并输出复盘结论。",
                    "trade_document": trade_document,
                    "heuristic_report": heuristic_report,
                    "required_schema": {
                        "root_cause": "string",
                        "mistake_types": ["string"],
                        "repeated_patterns": ["string"],
                        "new_rules": ["string"],
                        "summary": "string",
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]
    return OpenAICompatibleClient().chat_json(messages, schema_name="review_conclusion")


def merge_llm_fields(report: dict[str, Any], llm_report: dict[str, Any], allowed_keys: set[str]) -> dict[str, Any]:
    merged = dict(report)
    for key in allowed_keys:
        if key in llm_report:
            merged[key] = llm_report[key]
    merged["llm_used"] = True
    return merged


def llm_error_payload(exc: Exception) -> dict[str, Any]:
    return {"llm_used": False, "llm_error": str(exc) if isinstance(exc, LLMError) else f"{type(exc).__name__}: {exc}"}

