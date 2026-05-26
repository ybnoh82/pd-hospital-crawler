# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

플랜닥스 타깃병원 ~8,000개의 공개 웹 정보를 크롤링하여 표준 JSON DB를 구축하는 에이전트 시스템. 미용 피부과, 클리닉의원, 성형외과 등이 대상. 이 프로젝트는 **단건 크롤링의 정확성**에 집중하며, 배치 오케스트레이션은 상위 앱 레이어 담당.

## 아키텍처

**코드 없는 에이전트 패턴**: 크롤링 로직은 Python 코드가 아니라 Claude Code 스킬(`SKILL.md` + 참조 데이터)로 구성됨.

```
[상위 앱 레이어]  →  main.py (claude-agent-sdk runner)  →  hospital-crawler 스킬
                                                              │
                                                        Playwright / WebFetch / curl
                                                              │
                                                        output_schema.json 검증된 JSON
```

- `main.py` — `claude-agent-sdk`의 `query()` 로 스킬을 호출하는 단건 진입점 (CLI + `crawl_hospital()` 함수)
- `.claude/skills/hospital-crawler/` — self-contained 크롤링 스킬. 이 디렉토리만 복사하면 다른 프로젝트에서도 동작
  - `SKILL.md` — 워크플로, 도구 분기, 원칙 정의
  - `data/` — 출력 스키마, 제품/장비/별칭 참조 데이터
  - `references/` — 채널별 크롤링 가이드, 매칭 규칙, 필드 가이드
  - `scripts/` — `validate_output.py` (스키마 검증), `match_reference.py` (표준명 매칭)
  - `retro/issues.jsonl` — 크롤링 회고 로그 (자가 개선용)
- `output/` — 크롤링 결과 JSON (`{slug}_{naver_place_id}.json`)
- `.mcp.json` — Playwright MCP 서버 설정

## 명령어

```bash
uv sync                  # 의존성 설치

# 단건 크롤링 (CLI)
uv run main.py '{"hospital_name":"...","naver_place_url":"https://m.place.naver.com/hospital/..."}'

# 크롤링 결과 검증
python .claude/skills/hospital-crawler/scripts/validate_output.py output/<file>.json

# lint/format (Python 편집 후 반드시 실행)
uv run ruff check --fix . && uv run ruff format .
```

## 환경 설정

`.env.local`에 `ANTHROPIC_API_KEY` 필요. SDK runner(`main.py`)가 `python-dotenv`로 로드.

## 코드 작성 규칙

- 크롤링 에이전트 모델은 Sonnet 사용 (비용 효율). `main.py`의 `MODEL` 상수 참조
- 출력 JSON은 반드시 `output_schema.json`으로 검증 통과해야 함
- 제품/장비 `matched_name_kr`은 참조 데이터에서 정확히 복사. 추측 금지
- `channel_type` enum 엄수: `naver_place`, `homepage`, `instagram`, `blog_naver`, `kakao_channel`, `youtube`, `gangnamunni`, `babitalk`, `yeoshin`, `sungyesa`, `other`

## 스킬 참조

병원 크롤링 요청 시 `/hospital-crawler` 스킬이 자동 트리거됨. 스킬 상세는 `.claude/skills/hospital-crawler/SKILL.md` 참조.
