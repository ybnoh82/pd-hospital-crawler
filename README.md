# pd-hospital-crawler

플랜닥스 타깃병원(미용 피부과, 클리닉의원, 성형외과 등) 약 8,000개의 공개 웹 정보를 수집하여 표준화된 JSON을 생성하는 크롤링 에이전트.

## 개요

한 병원의 식별 정보를 받아 10개 채널(네이버 플레이스, 홈페이지, SNS 4종, 광고 플랫폼 4종)에서 공개 정보를 크롤링하고, 정규화된 단일 JSON을 반환한다. 배치 오케스트레이션은 상위 애플리케이션 레이어에서 담당하며, 이 프로젝트는 **단건 크롤링의 정확성**에 집중한다.

수집 항목:
- **제품/장비/시술+가격** (핵심 — 에스테틱 영업 데이터)
- 병원 기본 정보 (이름, 주소, 연락처, 운영시간)
- 의사 정보 (이름, 전문의 여부, 경력, 전문 분야)
- 채널 활성도 (팔로워, 리뷰 수, 최근 게시일, 광고 활성 여부)

## 아키텍처

```
[애플리케이션 레이어 — 배치 오케스트레이션]
        │
        │  병원 식별 정보 dict
        ▼
[main.py]  ←── claude-agent-sdk (단건 호출)
        │
        ▼
[hospital-crawler 스킬]  ←── SKILL.md + 참조 데이터
   │   │   │
   ▼   ▼   ▼
  Playwright  WebFetch  curl/WebSearch
        │
        ▼
[output_schema.json 검증 통과된 단일 JSON]
```

- **코드 없는 에이전트 패턴**: 크롤링 로직은 Claude Code 스킬(`SKILL.md` + 참조 데이터)로 구성
- **runner (`main.py`)**: `claude-agent-sdk`로 스킬을 호출하는 단건 진입점. CLI 또는 함수 호출
- **Self-contained 스킬**: `.claude/skills/hospital-crawler/` 디렉토리만 복사하면 다른 프로젝트에서도 동작

## 프로젝트 구조

```
pd-hospital-crawler/
├── main.py                          # 단건 크롤링 runner (CLI + 함수)
├── pyproject.toml
├── output/                          # 크롤링 결과 JSON
│   └── {slug}_{naver_place_id}.json
├── .claude/
│   └── skills/
│       └── hospital-crawler/        # 크롤링 스킬 (self-contained)
│           ├── SKILL.md             # 스킬 정의 (워크플로, 원칙, 도구 분기)
│           ├── data/                # 참조 데이터
│           │   ├── output-schema/   # output_schema.json, sample_output.json
│           │   ├── products.json    # 제품 표준명
│           │   ├── equipment.json   # 장비 표준명
│           │   └── aliases.json     # 별칭 → 표준명 매핑
│           ├── references/          # 채널별 크롤링 가이드
│           ├── scripts/             # validate_output.py, match_reference.py
│           ├── assets/              # output_skeleton.json
│           └── retro/               # 크롤링 회고 로그 (자가 개선)
└── .mcp.json                       # Playwright MCP 설정
```

## 환경 설정

```bash
# Python 3.13+, uv 필요
uv sync

# .env.local 에 API 키 설정
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env.local
```

## 사용법

### CLI (단건)

```bash
uv run main.py '{"hospital_name":"더힐피부과의원","naver_place_url":"https://m.place.naver.com/hospital/2054184311"}'
```

### Python 함수 호출 (애플리케이션 레이어에서)

```python
from main import crawl_hospital

result = await crawl_hospital({
    "hospital_name": "더힐피부과의원",
    "naver_place_url": "https://m.place.naver.com/hospital/2054184311",
    "sido": "서울", "sggu": "강남구"
})
```

### Claude Code에서 직접

```
이 병원 정보 수집해줘:
{"hospital_name": "더힐피부과의원", "naver_place_url": "https://m.place.naver.com/hospital/2054184311"}
```

## 출력 스키마

`output_schema.json` 기준 8개 최상위 키:

| 키 | 설명 |
|---|---|
| `hospital` | 기본 정보 (식별자, 이름, 주소, 연락처, 운영, 지점, 언어) |
| `doctors` | 소속 의사 배열 |
| `channels` | 10개 채널 운영 현황 + 메타데이터 |
| `products` | 사용 제품 (표준명 매칭) |
| `equipment` | 보유 장비 (표준명 매칭) |
| `treatments` | 시술 정보 + 가격 |
| `crawl_meta` | 크롤링 상태, 소스 URL, 노트 |
| `run_meta` | 모델 호출 메타 (비용, 토큰, 시간) |
