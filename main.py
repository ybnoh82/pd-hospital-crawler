"""플랜닥스 타깃병원 단건 크롤링 runner.

한 병원의 식별 정보를 받아 hospital-crawler 스킬로 크롤링하고,
표준 스키마 JSON을 output/ 에 저장한다.

사용법 (CLI):
    uv run main.py '{"hospital_name":"더힐피부과의원","naver_place_url":"https://m.place.naver.com/hospital/2054184311"}'

SDK 호출 (애플리케이션 레이어):
    from main import crawl_hospital
    result = await crawl_hospital({"hospital_name": "...", "naver_place_url": "..."})
"""

import asyncio
import json
import logging
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
    query,
)
from claude_agent_sdk.types import (
    AssistantMessage,
    UserMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
)

load_dotenv(".env.local")

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "output"
MCP_CONFIG = PROJECT_DIR / ".mcp.json"

MODEL = "sonnet"
MAX_BUDGET_USD = 3.0

LOG_DIR = PROJECT_DIR / "logs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("runner")


def _serialize_content_block(block) -> dict:
    if isinstance(block, ToolUseBlock):
        return {"type": "tool_use", "name": block.name, "input": block.input}
    if isinstance(block, ToolResultBlock):
        content = block.content
        if isinstance(content, str) and len(content) > 500:
            content = content[:500] + f"…(+{len(block.content) - 500})"
        return {
            "type": "tool_result",
            "tool_use_id": block.tool_use_id,
            "content": content,
            "is_error": block.is_error,
        }
    if isinstance(block, TextBlock):
        return {"type": "text", "text": block.text}
    if isinstance(block, ThinkingBlock):
        return {"type": "thinking", "thinking": block.thinking[:300]}
    return {"type": type(block).__name__}


def _serialize_msg(msg) -> dict | None:
    if isinstance(msg, AssistantMessage):
        return {
            "role": "assistant",
            "model": msg.model,
            "content": [_serialize_content_block(b) for b in msg.content],
        }
    if isinstance(msg, UserMessage):
        content = msg.content
        if isinstance(content, str):
            blocks = [{"type": "text", "text": content}]
        else:
            blocks = [_serialize_content_block(b) for b in content]
        return {"role": "user", "content": blocks}
    if isinstance(msg, ResultMessage):
        return {
            "role": "result",
            "is_error": msg.is_error,
            "num_turns": msg.num_turns,
            "total_cost_usd": msg.total_cost_usd,
            "usage": msg.usage,
            "stop_reason": msg.stop_reason,
        }
    return None


class RunLogger:
    def __init__(self, path: Path):
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self._path, "w", encoding="utf-8")
        self._turn = 0

    def log(self, msg) -> None:
        entry = _serialize_msg(msg)
        if entry is None:
            return
        if entry["role"] == "assistant":
            self._turn += 1
        entry["turn"] = self._turn
        entry["ts"] = time.strftime("%H:%M:%S")
        self._f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()


def output_filename(hospital: dict) -> str:
    name = hospital["hospital_name"]
    slug = re.sub(r"[^\w가-힣]", "_", name).strip("_")
    place_url = hospital.get("naver_place_url") or ""
    m = re.search(r"/hospital/(\d+)", place_url)
    place_id = m.group(1) if m else ""
    if place_id:
        return f"{slug}_{place_id}.json"
    return f"{slug}.json"


def build_prompt(hospital: dict) -> str:
    fname = output_filename(hospital)
    return (
        "다음 병원의 정보를 hospital-crawler 스킬에 따라 수집하고 "
        f"output_schema 형태의 JSON을 Write 도구로 output/{fname} 에 저장해줘.\n\n"
        f"{json.dumps(hospital, ensure_ascii=False, indent=2)}"
    )


def build_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=str(PROJECT_DIR),
        model=MODEL,
        max_budget_usd=MAX_BUDGET_USD,
        permission_mode="bypassPermissions",
        setting_sources=["project"],
        mcp_servers=str(MCP_CONFIG),
        allowed_tools=[
            "Read",
            "Write",
            "Bash",
            "WebFetch",
            "WebSearch",
            "mcp__playwright__browser_navigate",
            "mcp__playwright__browser_snapshot",
            "mcp__playwright__browser_click",
            "mcp__playwright__browser_evaluate",
            "mcp__playwright__browser_wait_for",
            "mcp__playwright__browser_close",
        ],
    )


def extract_json_from_result(text: str) -> dict | None:
    if not text:
        return None
    fences = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
    for block in fences:
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            continue
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def fill_run_meta(output: dict, result: ResultMessage) -> dict:
    usage = result.usage or {}
    output["run_meta"] = {
        "model": MODEL,
        "turns": result.num_turns,
        "total_cost_usd": result.total_cost_usd,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cache_read_tokens": usage.get("cache_read_tokens")
        or usage.get("cache_creation_input_tokens"),
        "cache_write_tokens": usage.get("cache_write_tokens"),
        "elapsed_seconds": round(result.duration_ms / 1000),
        "stream_error": None,
    }
    return output


async def crawl_hospital(hospital: dict) -> dict | None:
    """한 병원을 크롤링하고 표준 스키마 dict를 반환한다.

    Args:
        hospital: 병원 식별 정보 dict. hospital_name 필수,
                  naver_place_url 또는 address 중 하나 권장.

    Returns:
        output_schema 형태의 dict. 실패 시 None.
    """
    prompt = build_prompt(hospital)
    options = build_options()
    result_msg: ResultMessage | None = None

    log_path = LOG_DIR / output_filename(hospital).replace(".json", ".log.jsonl")
    run_log = RunLogger(log_path)

    try:
        async for msg in query(prompt=prompt, options=options):
            run_log.log(msg)
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, ToolUseBlock):
                        log.info("[turn %d] %s", run_log._turn, block.name)
            if isinstance(msg, ResultMessage):
                result_msg = msg
    except Exception as e:
        log.error("SDK 에러: %s", e)
        return None
    finally:
        run_log.close()

    if not result_msg:
        log.error("ResultMessage를 받지 못함")
        return None

    if result_msg.is_error:
        log.error("에러: %s", result_msg.result)
        return None

    out_path = OUTPUT_DIR / output_filename(hospital)
    if out_path.exists():
        log.info("에이전트가 저장한 파일 사용: %s", out_path.name)
        output = json.loads(out_path.read_text(encoding="utf-8"))
    else:
        output = extract_json_from_result(result_msg.result or "")
        if not output:
            log.error("JSON 추출 실패")
            return None

    log.info("로그 저장: %s", log_path.name)
    fill_run_meta(output, result_msg)
    return output


async def main_async(hospital_json: str):
    try:
        hospital = json.loads(hospital_json)
    except json.JSONDecodeError:
        log.error("유효하지 않은 JSON: %s", hospital_json)
        sys.exit(1)

    if "hospital_name" not in hospital:
        log.error("hospital_name 필수")
        sys.exit(1)

    name = hospital["hospital_name"]
    log.info("크롤링 시작: %s", name)
    t0 = time.time()

    output = await crawl_hospital(hospital)

    if not output:
        log.error("크롤링 실패: %s", name)
        sys.exit(1)

    OUTPUT_DIR.mkdir(exist_ok=True)
    fname = output_filename(hospital)
    out_path = OUTPUT_DIR / fname
    out_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    elapsed = time.time() - t0
    cost = output.get("run_meta", {}).get("total_cost_usd") or 0
    log.info("저장 완료: %s (%.0fs, $%.3f)", fname, elapsed, cost)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip())
        sys.exit(1)
    asyncio.run(main_async(sys.argv[1]))


if __name__ == "__main__":
    main()
