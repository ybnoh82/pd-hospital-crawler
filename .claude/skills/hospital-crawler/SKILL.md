---
name: hospital-crawler
description: 한 미용·피부과 병원의 공식 정보를 웹에서 수집해 스킬 내장 `data/output-schema/output_schema.json` 형태의 표준 JSON 으로 정리하는 스킬. 입력으로 `db/beauty-hospitals.db` 의 `hospitals` 한 row(dict) 또는 동등한 dict 를 받는다. 병원 정보 크롤링·수집·표준화, 의사·채널·제품·장비·시술·가격 추출, "이 병원 정보 좀 수집해줘", "병원 데이터 만들어줘", "이 병원 크롤링해서 JSON 으로", "naver place url 보고 병원 정리해줘" 같은 요청에 반드시 트리거. Claude Code 와 claude-agent-sdk 양쪽에서 동일하게 사용 가능 (self-contained).
---

# Hospital Crawler

미용·피부과 한 병원(=한 지점)에 대해 공개된 웹 정보를 수집해 표준 스키마 JSON을 만든다. 이 스킬의 산출물은 후속 시스템(영업 CRM·분석·UI)이 그대로 `UPSERT`할 수 있는 정규화된 데이터다.

## 입력과 출력

**입력 (dict)** — `hospitals` 테이블 한 row. 키는 다음 중 일부 또는 전체:
```python
{
  "id": 123,
  "hospital_name": "...의원",
  "sido": "서울", "sggu": "강남구", "emdong": "...동",
  "address": "...",
  "longitude": 127.xxx, "latitude": 37.xxx,
  "naver_place_url": "https://m.place.naver.com/hospital/..."
}
```
최소 `hospital_name` + (`address` 또는 `naver_place_url`) 가 있으면 작업 가능. 부족하면 `crawl_meta.status = "partial"`로 표시.

**출력** — `data/output-schema/output_schema.json` 의 7개 최상위 키를 모두 가진 단일 JSON 객체. 예시는 `data/output-schema/sample_output.json`. **매번 출력을 schema 로 검증**하고, 통과하지 못하면 호출자에게 어떤 필드가 문제인지 알린다.

## 참조 데이터 위치

이 스킬은 **self-contained** 다 — `data/` 폴더가 모든 참조 데이터를 포함한다.

스킬 디렉토리 기준 상대 경로:
- `data/output-schema/output_schema.json` — 출력 스키마 (검증용)
- `data/output-schema/sample_output.json` — 모범 예시
- `data/products.json` — 제품 표준명 (`product_kr`)
- `data/equipment.json` — 장비 표준명 (`name_kr`)
- `data/aliases.json` — 표준명 별칭 (`canonical_name` + `aliases`)

스킬을 다른 프로젝트로 옮길 땐 `.claude/skills/hospital-crawler/` 디렉토리만 통째로 복사하면 됨.

## 도구 분기 (어느 환경에서 실행되든 동일하게 동작하게)

이 스킬은 다음 도구들이 **있을 수도, 없을 수도 있다**고 가정한다. 사용 가능한 것 중 가장 좋은 조합을 골라라:

| 도구 | 용도 | 우선순위 |
|---|---|---|
| Playwright (mcp_playwright_browser_*) | 동적 렌더링 페이지: 네이버 플레이스, 강남언니, 인스타 | **있으면 우선** |
| WebFetch | 정적 HTML, 홈페이지, 블로그 본문 | 항상 사용 |
| WebSearch | 채널 발굴(URL 모를 때) — "{병원명} {지점명} 인스타그램" | 항상 사용 |
| Bash | 스크립트 실행, sqlite3 조회, jq 등 | 가능하면 사용 |
| Read | data/ 파일 로딩 | 항상 사용 |

도구 가용성을 모르겠으면 가벼운 호출로 한 번 시도해보고 실패 시 폴백한다. **"이 도구가 없어서 못 합니다" 라고 일찍 포기하지 말 것** — 가용한 도구로 best-effort 채우고 부족한 필드는 `null` + `verification_status: "unverified"`.

## 작업 워크플로

### 1단계 — 준비
- 입력 dict 를 받아 `hospital.identifier.hospital_id_external` 후보를 정한다. 기본 규칙: `PD-{naver_place_id}` 가 있으면 그것, 없으면 `PD-{db_id}`.
- 빈 출력 객체를 `assets/output_skeleton.json` 으로부터 시작한다.

### 2단계 — 채널 발굴 (어떤 채널이 존재하는지부터 확인)
채널 종류와 발굴 방법은 `references/channels.md` 참조. 핵심만 요약:
1. `naver_place_url` 이 입력에 있으면 거기서 시작 → 공식 홈페이지·블로그·인스타·카카오 링크가 보통 노출됨
2. 없으면 WebSearch 로 `"{hospital_name} {sggu}" 공식홈페이지` 검색
3. **own 2종** (네이버플레이스·홈페이지) — 보통 둘 다 존재
4. **SNS 4종** (인스타·네이버블로그·카카오채널·유튜브) — 모두 운영 여부 확인. 미운영도 `verification_status:"unverified"` + 빈 metadata 로 명시적 기록. 디지털 영업 활성도 신호.
5. **광고채널 4종** (강남언니·바비톡·여신티켓·성예사) — 모두 등록 여부 확인. 미등록도 `event_count:0, ad_active:0, verification_status:"unverified"` 로 명시적으로 기록.

### 3단계 — 채널별 정보 추출
존재가 확인된 채널 각각에 대해 다음을 추출. 상세 가이드는 `references/channels.md`:
- 네이버 플레이스: 이름·주소·전화·운영시간·평점·리뷰수·소속 의사·기본 시술 키워드
- 홈페이지: 의사 상세·장비·제품·시술 가격표·이벤트·언어 옵션·지점 정보
- SNS 4종 (인스타·블로그·카카오·유튜브): 운영 여부 + 활성도(팔로워·포스트수·최근 게시일·구독자수), 본문에서 제품·장비·시술 언급
- 광고채널 4종: 등록 여부·평점·이벤트 카드·가격·시술명·후기 수

### 4단계 — products / equipment / treatments 추출
- 본문에서 제품·장비·시술명이 나오면 `raw_name` 에 원문 그대로 기록.
- `references/matching.md` 의 규칙에 따라 `matched_name_kr` 을 `data/products.json`·`data/equipment.json` 에서 **정확히 복사**. 모르면 `null`. **추측 금지.**
- `mention_count` 는 전체 수집된 본문 전반에서 그 항목이 언급된 횟수 (영업 신호).
- 같은 항목이 여러 채널에 나오면 `sources` 배열에 모두 기록.
- 시술 가격은 `price.text` 원문 + `price.low/high` 정수 분리. "상담 후 결정" 같은 텍스트는 `low/high = null`.

### 5단계 — 검증
출력을 `scripts/validate_output.py` 로 검증:
```bash
python .claude/skills/hospital-crawler/scripts/validate_output.py <output.json>
```
실패 시 누락 필드 채우거나 타입 수정 후 재검증.

### 6단계 — 메타 채우기
- `crawl_meta.status`: 전 채널 정상 = `"success"`, 일부 실패 = `"partial"`, 핵심 정보(이름/주소/식별자) 없음 = `"failed"`
- `crawl_meta.sources_used`: 실제로 열어본 URL 들의 배열
- `crawl_meta.crawl_date`: 오늘 날짜 ISO (YYYY-MM-DD)
- `crawl_meta.notes`: 영업 인사이트 (예: "잠실점 강남언니 미등록, 형제 지점은 등록", "5개 언어 운영 — K-뷰티 인바운드 가치 높음")
- `run_meta` 는 호출자(runner)가 SDK 응답에서 주입할 수 있도록 비워둬도 됨. 모르면 `null` 들로 채움.

## 핵심 원칙 (꼭 지킬 것)

**1. 추측 금지, 정확 복사 원칙.** `matched_name_kr` 은 reference 의 표준명을 **글자 그대로** 복사. 비슷한 이름을 fuzzy 추정하지 않는다. 비슷한 게 없으면 `null` + `raw_name` 만 남긴다. 이 원칙을 어기면 후처리 시스템에서 잘못 매칭된 데이터로 영업 의사결정이 오염된다.

**2. enum 엄수.** `channel_type` 은 스키마에 정의된 값만 사용. own 2종 (`naver_place`, `homepage`), SNS 4종 (`instagram`, `blog_naver`, `kakao_channel`, `youtube`), 광고채널 4종 (`gangnamunni`, `babitalk`, `yeoshin`, `sungyesa`) + `other`. 자주 틀리는 표기: `naver_blog`→`blog_naver`, `kakao`→`kakao_channel`. 호출자가 enum 으로 분기할 수 있어야 한다.

**3. 미확인을 정직하게 표시.** 정보가 없을 때 빈 문자열 `""` 대신 `null` 사용. `verification_status` 는 직접 본문에서 확인했으면 `"verified"`, 못 봤으면 `"unverified"`, 추론했으면 `"inferred"`. 광고채널 미등록도 "확인했음"의 결과이므로 `unverified` 로 기록하고 `raw_notes` 에 사유 적기.

**4. 영업 신호를 잘 살릴 것.** `mention_count`, `event_count`, `ad_active`, `follower_count`, `last_post_at` 같은 숫자·날짜는 영업팀이 가장 먼저 보는 신호다. 본문에서 확인 가능하면 반드시 채운다.

**5. 검증된 출력만 반환.** 마지막에 반드시 `scripts/validate_output.py` 로 검증하고, 실패 시 호출자에게 어떤 필드가 문제인지 알린다.

## claude-agent-sdk 에서 사용할 때

이 스킬은 SDK 의 system prompt 에 디렉토리 그대로 마운트하거나, 본문을 system 메시지에 inline 으로 포함시켜 사용할 수 있다. 권장 패턴:

```python
from claude_agent_sdk import query, ClaudeAgentOptions

options = ClaudeAgentOptions(
    cwd="/path/to/pd-hospital-crawler",  # .claude/skills/hospital-crawler/ 가 보이는 위치
    setting_sources=["project"],          # .claude/skills/hospital-crawler 자동 로드
    allowed_tools=["WebFetch", "WebSearch", "Read", "Bash",
                   "mcp__playwright__browser_navigate",
                   "mcp__playwright__browser_snapshot"],
)

prompt = f"""다음 병원의 정보를 hospital-crawler 스킬에 따라 수집하고
output_schema 형태의 JSON 으로 반환해줘:

{hospital_row_dict}
"""

async for msg in query(prompt=prompt, options=options):
    ...
```

호출자가 보장할 것:
- 스킬 사용에 필요한 도구 권한 (WebFetch/WebSearch 는 기본, Playwright 는 옵션)
- 스킬 디렉토리 자체. 참조 데이터는 스킬 내부 `data/` 에 동봉되어 있어 별도 설정 불필요.

## 자세한 가이드

- `references/channels.md` — 채널 종류별 발굴·추출 방법
- `references/matching.md` — products/equipment/aliases 매칭 규칙과 예시
- `references/schema-fields.md` — 출력 필드별 채움 가이드 + 자주 놓치는 부분
- `scripts/validate_output.py` — 출력 JSON 을 스키마로 검증
- `scripts/match_reference.py` — 표준명 매칭 헬퍼 (선택)
- `assets/output_skeleton.json` — 빈 출력 템플릿
