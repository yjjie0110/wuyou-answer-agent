"""结构化日志单元测试（S1-01）。"""

import json
import logging as stdlib_logging
from collections.abc import Iterator

import pytest
import structlog

from wuyou_answer_agent.observability.logging import (
    bind_request_context,
    clear_request_context,
    configure_logging,
)


@pytest.fixture(autouse=True)
def _reset_logging() -> Iterator[None]:
    """每个用例结束后清理上下文并恢复 INFO 级别，避免用例间互相影响。"""
    yield
    clear_request_context()
    configure_logging("INFO")


def _parse_lines(output: str) -> list[dict[str, object]]:
    """把 stdout 中的 JSON 日志逐行解析为字典列表。"""
    return [json.loads(line) for line in output.splitlines() if line.strip()]


def test_configure_logging_outputs_json_with_request_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """配置后输出 JSON，并统一携带 channel / session_id / elapsed_ms / source。"""
    configure_logging("INFO")
    logger = structlog.get_logger("test.logging.fields")

    logger.info(
        "answer_generated", channel="web", session_id="s1", elapsed_ms=12, source="rag"
    )

    records = _parse_lines(capsys.readouterr().out)
    assert len(records) == 1
    record = records[0]
    assert record["event"] == "answer_generated"
    assert record["level"] == "info"
    assert record["channel"] == "web"
    assert record["session_id"] == "s1"
    assert record["elapsed_ms"] == 12
    assert record["source"] == "rag"
    assert "timestamp" in record


def test_configure_logging_fills_missing_default_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """未显式传入上下文字段时仍输出这些字段（值为 null），保证结构稳定。"""
    configure_logging("INFO")
    logger = structlog.get_logger("test.logging.defaults")

    logger.info("plain_event")

    records = _parse_lines(capsys.readouterr().out)
    assert len(records) == 1
    for field in ("channel", "session_id", "elapsed_ms", "source"):
        assert field in records[0]
        assert records[0][field] is None


def test_configure_logging_filters_by_level(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """低于配置级别的日志不应输出，达到级别的日志正常输出。"""
    configure_logging("WARNING")
    logger = structlog.get_logger("test.logging.level")

    logger.debug("debug_hidden")
    logger.info("info_hidden")
    logger.warning("warning_shown")

    output = capsys.readouterr().out
    assert "debug_hidden" not in output
    assert "info_hidden" not in output
    records = _parse_lines(output)
    assert [record["event"] for record in records] == ["warning_shown"]


def test_configure_logging_is_idempotent(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """重复以同一级别配置不会重复挂载 handler 或重复输出日志。"""
    configure_logging("INFO")
    handler_count = len(stdlib_logging.getLogger().handlers)
    configure_logging("INFO")
    assert len(stdlib_logging.getLogger().handlers) == handler_count

    logger = structlog.get_logger("test.logging.idempotent")
    logger.info("single_line")
    records = _parse_lines(capsys.readouterr().out)
    assert len(records) == 1


def test_configure_logging_rejects_unknown_level() -> None:
    """不支持的日志级别立即报错，避免静默失效。"""
    with pytest.raises(ValueError):
        configure_logging("NOT_A_LEVEL")


def test_bind_and_clear_request_context(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """绑定上下文后日志自动携带字段，清理后不再携带。"""
    configure_logging("INFO")
    logger = structlog.get_logger("test.logging.context")

    bind_request_context(channel="web", session_id="session-42")
    logger.info("bound_event", elapsed_ms=8, source="fallback")
    clear_request_context()
    logger.info("after_clear")

    records = _parse_lines(capsys.readouterr().out)
    assert records[0]["channel"] == "web"
    assert records[0]["session_id"] == "session-42"
    assert records[1]["channel"] is None
    assert records[1]["session_id"] is None


def test_logs_do_not_contain_secrets_or_contact_plaintext(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """密钥字段与文本中的手机号、邮箱、sk-* 密钥均被脱敏，不以明文出现。"""
    configure_logging("INFO")
    logger = structlog.get_logger("test.logging.redact")

    logger.info(
        "user_message",
        question="请联系 13800138000 或 user@example.com，key 为 sk-abcdef123456",
        ollama_api_key="sk-super-secret-value",
        admin_token="admin-secret-token",
        nested={"password": "p@ssw0rd", "note": "电话 13912345678"},
    )

    output = capsys.readouterr().out
    assert "13800138000" not in output
    assert "user@example.com" not in output
    assert "sk-abcdef123456" not in output
    assert "sk-super-secret-value" not in output
    assert "admin-secret-token" not in output
    assert "p@ssw0rd" not in output
    assert "13912345678" not in output

    records = _parse_lines(output)
    record = records[0]
    assert record["ollama_api_key"] == "***"
    assert record["admin_token"] == "***"
    assert record["nested"]["password"] == "***"
    assert "[手机号已脱敏]" in str(record["question"])
    assert "[邮箱已脱敏]" in str(record["question"])
    assert "[密钥已脱敏]" in str(record["question"])
