---
name: hospital-crawler
description: 한 미용·피부과 병원의 공식 정보를 웹에서 수집해 스킬 내장 `data/output-schema/output_schema.json` 형태의 표준 JSON 으로 정리하는 스킬. 입력은 병원 식별 정보를 담은 dict (병원명·주소·네이버 플레이스 URL 등). 병원 정보 크롤링·수집·표준화, 의사·채널·제품·장비·시술·가격 추출, "이 병원 정보 좀 수집해줘", "병원 데이터 만들어줘", "이 병원 크롤링해서 JSON 으로", "naver place url 보고 병원 정리해줘" 같은 요청에 반드시 트리거. Claude Code 와 claude-agent-sdk 양쪽에서 동일하게 사용 가능 (self-contained).
---

# Hospital Crawler

미용·피부과 한 병원(=한 지점)에 대해 공개된 웹 정보를 수집해 표준 스키마 JSON을 만든다. 이 스킬의 산출물은 후속 시스템(영업 CRM·분석·UI)이 그대로 `UPSERT`할 수 있는 정규화된 데이터다.

## 운영 제약

| 지표 | 목표 | 초과 시 |
|---|---|---|
| **시간** | 7분 이내 | 남은 채널 best-effort 로 마무리 |
| **비용** | $1.00 이내 (Sonnet 기준) | 추가 Playwright 호출 자제 |
| **턴** | 20~25턴 | 도구 병렬 호출로 턴 절약 |

**비용의 핵심 = (context 크기) × (턴 수)**. 턴마다 전체 context 를 다시 읽으므로 턴을 줄이는 것이 가장 효과적이다. 아래 효율 규칙을 반드시 따를 것:

## 입력과 출력

**입력 (dict)** — 병원 식별 정보. 호출자가 어느 저장소(DB/CSV/API) 에서 가져왔든 무관. 키 정의:

| 키 | 타입 | 필수? | 설명 |
|---|---|---|---|
| `hospital_name` | string | ✅ | 병원 공식명 (`hospital.name.input` 으로 보존) |
| `naver_place_url` | string | △ | `https://m.place.naver.com/hospital/{id}` 형태. 있으면 식별 정확도 최상 |
| `address` | string | △ | 도로명 주소. `naver_place_url` 없을 때 검색 보조 |
| `sido`, `sggu`, `emdong` | string | optional | 시도·시군구·읍면동. 광고채널 검색·동명 병원 구분 |
| `longitude`, `latitude` | number | optional | 좌표. 네이버 플레이스 ID 검증·동명 병원 구분 |
| `id` | int/string | optional | 호출자의 내부 ID. 없으면 무시 |

`hospital_name` 은 필수, `naver_place_url` 또는 `address` 중 하나는 있어야 작업 가능. 부족하면 `crawl_meta.status = "partial"`.

```python
# 예시
{
  "hospital_name": "더힐피부과의원 잠실",
  "naver_place_url": "https://m.place.naver.com/hospital/2054184311",
  "address": "서울 송파구 올림픽로 329",
  "sido": "서울", "sggu": "송파구"
}
```

**출력** — `data/output-schema/output_schema.json` 의 7개 최상위 키를 모두 가진 단일 JSON 객체. 예시는 `data/output-schema/sample_output.json`. **매번 출력을 schema 로 검증**하고, 통과하지 못하면 호출자에게 어떤 필드가 문제인지 알린다.

## 참조 데이터 위치

이 스킬은 **self-contained** 다 — `data/` 폴더가 모든 참조 데이터를 포함한다.

스킬 디렉토리 기준 상대 경로:
- `assets/output_skeleton.json` — **빈 출력 템플릿 (1단계에서 반드시 Read)**
- `data/output-schema/sample_output.json` — **모범 예시 (1단계에서 반드시 Read)**
- `data/products.json` — 제품 표준명. 매칭에는 `product_kr` 필드만 사용
- `data/equipment.json` — 장비 표준명. 매칭에는 `name_kr` 필드만 사용
- `data/aliases.json` — 표준명 별칭 (`canonical_name` + `aliases`)
- `data/output-schema/output_schema.json` — 출력 스키마. **Read 불필요** — `validate_output.py` 가 자동 참조
- `references/channels.md` — 채널별 상세 가이드. **Read 불필요** — 위 도구 분기표와 워크플로에 요약됨. 막힐 때만 참조

스킬을 다른 프로젝트로 옮길 땐 `.claude/skills/hospital-crawler/` 디렉토리만 통째로 복사하면 됨.

## 효율 규칙 (비용·시간 목표 달성을 위해 반드시 준수)

### 도구 병렬 호출
- **한 턴에 독립적인 도구 호출을 최대한 묶어라.** 참조 파일 Read 3개를 3턴에 걸쳐 하지 말고 1턴에 병렬 호출.
- SNS 4종(인스타·블로그·카카오·유튜브) curl 을 한 턴에 병렬 실행.
- 광고채널 4종 WebSearch 도 한 턴에 병렬 실행.

### Playwright 사용 최소화
- **Playwright 는 네이버 플레이스 + 강남언니 + 바비톡만 사용.** 나머지는 WebFetch/curl 필수.
- **`browser_click` 사용 금지** — 셀렉터 에러로 턴 낭비. 대신 `browser_evaluate` 로 DOM 데이터를 일괄 추출.
- **`browser_snapshot` 은 페이지 구조 파악이 꼭 필요할 때만.** 데이터 추출에는 `browser_evaluate` 직행.
- 네이버 플레이스에서 `browser_navigate` → `browser_evaluate` (JS 로 이름·주소·전화·리뷰수·영업시간·외부링크 일괄 추출) → 끝. 탭 전환·클릭·snapshot 불필요.
- 홈페이지는 **WebFetch 우선**. SPA 가 아닌 이상 Playwright 쓰지 않는다.

### 불필요한 text 출력 자제
- 중간 진행 상황 보고("이제 홈페이지를 크롤링합니다" 등) 를 최소화. 도구 호출에 집중.
- 최종 결과만 text 로 출력.

## 도구 분기

| 채널 | 1순위 | 2순위 (폴백) | 사유 |
|---|---|---|---|
| 네이버 플레이스 | Playwright evaluate | — | JS 렌더링 필수. navigate → evaluate 로 일괄 추출 |
| 홈페이지 | WebFetch | Playwright | 대부분 정적. SPA·이미지 중심이면 Playwright |
| 인스타그램 | curl | — | `<head>` og:description 에 팔로워·게시물 수 있음 |
| 네이버 블로그 | curl (RSS) | Playwright | RSS 로 최근 게시일·제목 추출. WebFetch 차단됨 |
| 카카오 채널 | curl / WebFetch | — | 간단한 정적 페이지 |
| 유튜브 | curl | Playwright | og:description 으로 기본 정보 추출 시도 |
| 강남언니 | Playwright | — | SPA. WebSearch 로 URL 발견 → evaluate 로 추출 |
| 바비톡 | Playwright | — | SPA. WebSearch 우회 |
| 여신티켓 | WebFetch | Playwright | SSR 일부 포함 |
| 성예사 | curl / WebFetch | — | SSR, 정적 |

도구 가용성을 모르겠으면 가벼운 호출로 한 번 시도해보고 실패 시 폴백한다. **"이 도구가 없어서 못 합니다" 라고 일찍 포기하지 말 것** — 가용한 도구로 best-effort 채우고 부족한 필드는 `null` + `verification_status: "unverified"`.

## 작업 워크플로

### 1단계 — 준비 (1턴에 완료)
- 입력 dict 를 받아 `hospital.identifier.hospital_id_external` 후보를 정한다. 규칙: `naver_place_id` 가 있으면 `PD-{naver_place_id}`, 없고 입력에 `id` 가 있으면 `PD-{id}`, 둘 다 없으면 발견 후 결정.
- **다음 4개 파일을 한 턴에 병렬 Read**:
  1. `assets/output_skeleton.json` — 빈 출력 템플릿 (이 구조에 값을 채워 넣는다)
  2. `data/output-schema/sample_output.json` — 모범 예시 (필드명·구조 참고)
  3. `data/products.json` — 제품 표준명 (`product_kr` 필드만 매칭에 사용)
  4. `data/equipment.json` — 장비 표준명 (`name_kr` 필드만 매칭에 사용)
- `data/aliases.json` 도 함께 Read (5개 병렬 가능하면 같이, 아니면 다음 턴에).
- `references/channels.md`, `references/matching.md` 는 이미 SKILL.md 에 요약되어 있으므로 **Read 하지 않는다**. 필요할 때만 참조.

### 2단계 — 네이버 플레이스 + 채널 발굴 (2~3턴)
1. `naver_place_url` 이 입력에 있으면 Playwright `browser_navigate` → `browser_evaluate` 로 **한 번에** 이름·주소·전화·리뷰수·영업시간·외부링크(홈페이지·블로그·인스타·카카오) 일괄 추출. snapshot·click 불필요.
2. 없으면 WebSearch 로 `"{hospital_name} {sggu}" 네이버 지도` 검색.
3. **own 2종** (네이버플레이스·홈페이지) — 보통 둘 다 존재.
4. **SNS 4종** (인스타·네이버블로그·카카오채널·유튜브) — 모두 운영 여부 확인. 미운영도 `verification_status:"unverified"` + 빈 metadata 로 명시적 기록.
5. **광고채널 4종** (강남언니·바비톡·여신티켓·성예사) — 모두 등록 여부 확인. 미등록도 명시적 기록.

### 3단계 — 채널별 정보 추출 (10~15턴, 병렬 활용)

**병렬화 가능한 것은 한 턴에 묶어라:**
- 홈페이지 WebFetch (메인 + 시술소개/의료진/이벤트 서브페이지) — 2~3회 WebFetch 병렬
- SNS 4종 curl — 인스타·블로그RSS·카카오·유튜브 메타태그를 한 턴에 4개 병렬 Bash
- 광고채널 4종 WebSearch — 강남언니·바비톡·여신티켓·성예사 검색을 한 턴에 4개 병렬

**채널별 추출:**
- 네이버 플레이스: 2단계에서 이미 추출 완료
- 홈페이지: **시술소개(product) 페이지를 우선 크롤링** → 의사 상세·장비·제품·이벤트·가격표·언어 옵션·지점 정보
- SNS 4종: 운영 여부 + 활성도(팔로워·포스트수·최근 게시일·구독자수)
- 광고채널 4종: 등록 여부·평점·이벤트 카드·가격·시술명·후기 수

### 4단계 — products / equipment / treatments 추출
- 본문에서 제품·장비·시술명이 나오면 `raw_name` 에 원문 그대로 기록.
- `references/matching.md` 의 규칙에 따라 `matched_name_kr` 을 `data/products.json`·`data/equipment.json` 에서 **정확히 복사**. 모르면 `null`. **추측 금지.**
- `mention_count` 는 전체 수집된 본문 전반에서 그 항목이 언급된 횟수 (영업 신호).
- 같은 항목이 여러 채널에 나오면 `sources` 배열에 모두 기록.
- 시술 가격은 `price.text` 원문 + `price.low/high` 정수 분리. "상담 후 결정" 같은 텍스트는 `low/high = null`.

### 5단계 — JSON 조립 + 검증 (2~3턴)
- `assets/output_skeleton.json` 의 구조에 수집한 값을 채워 JSON 을 완성한다. **skeleton 의 키 이름을 그대로 사용** — 특히 `treatment_name` (❌ `name`).
- `crawl_meta` 채우기:
  - `status`: 전 채널 정상 = `"success"`, 일부 실패 = `"partial"`, 핵심 정보 없음 = `"failed"`
  - `sources_used`: 실제로 열어본 URL 배열
  - `crawl_date`: 오늘 날짜 ISO (YYYY-MM-DD)
  - `notes`: 영업 인사이트 배열
- `run_meta` 는 호출자(runner)가 SDK 응답에서 주입. 모르면 `null` 로.
- 결과 JSON 을 **Write 도구로 파일에 저장**한다. 파일 경로는 `output/{slug}_{naver_place_id}.json`. Write 는 도구 입력으로 전달되므로 즉시 쓰기가 가능하다 (LLM 출력 토큰으로 스트리밍하지 않음).
- `scripts/validate_output.py` 로 검증. 실패 시 수정 후 재검증.

### 6단계 — 회고 로그 (retro)
크롤링 중 겪은 문제·우회·누락을 `retro/issues.jsonl` 에 **append** 한다. 크롤링 결과(JSON)와 별개로, 스킬 자체를 개선하기 위한 기록이다.

**비용은 거의 0** — JSON 저장 직후 짧은 JSONL 몇 줄 쓰는 것뿐. 크롤링 워크플로를 늘리지 않는다.

**기록할 것**: 크롤링 도중 발생한 이슈 중 **스킬 파일을 고치면 다음번에 안 생길 것들**만. 단순한 네트워크 에러나 일회성 문제는 기록하지 않는다.

**JSONL 포맷** (한 줄에 하나의 이슈):
```jsonl
{"date":"2026-05-26","hospital":"우유빛의원","id":"1241080664","type":"search_miss","target":"channels.md","detail":"바비톡 site: 검색 실패. SPA 구조로 인덱싱 안 됨","fix":"바비톡 검색 전략에 Playwright 직접 검색 병행 추가"}
```

| 필드 | 설명 |
|---|---|
| `date` | 크롤링 날짜 |
| `hospital` | 병원명 |
| `id` | naver_place_id 또는 hospital_id |
| `type` | `search_miss` · `alias_miss` · `tool_fail` · `data_gap` · `workflow_gap` |
| `target` | 수정 대상 파일 (`channels.md`, `aliases.json`, `equipment.json`, `products.json`, `SKILL.md`, `matching.md`, `schema-fields.md`) |
| `detail` | 무슨 일이 있었는지 |
| `fix` | 어떻게 고치면 되는지 (구체적일수록 좋음) |

**이슈가 0건이면 파일에 아무것도 쓰지 않는다.** 문제가 없었다는 건 스킬이 잘 동작한 것이므로.

#### retro 활용: 스킬 개선 배치

`retro/issues.jsonl` 이 5건 이상 쌓이면, 별도 대화에서 다음과 같이 요청:
```
retro/issues.jsonl 을 읽고 hospital-crawler 스킬 파일들을 개선해줘
```
에이전트는 이슈를 target 별로 그룹핑한 뒤, 각 파일에 필요한 수정을 제안·적용한다. 상세 프로세스는 `references/retro.md` 참조.

## 핵심 원칙 (꼭 지킬 것)

**1. 추측 금지, 정확 복사 원칙.** `matched_name_kr` 은 reference 의 표준명을 **글자 그대로** 복사. 비슷한 이름을 fuzzy 추정하지 않는다. 비슷한 게 없으면 `null` + `raw_name` 만 남긴다. 이 원칙을 어기면 후처리 시스템에서 잘못 매칭된 데이터로 영업 의사결정이 오염된다.

**2. enum 엄수.** `channel_type` 은 스키마에 정의된 값만 사용. own 2종 (`naver_place`, `homepage`), SNS 4종 (`instagram`, `blog_naver`, `kakao_channel`, `youtube`), 광고채널 4종 (`gangnamunni`, `babitalk`, `yeoshin`, `sungyesa`) + `other`. 자주 틀리는 표기: `naver_blog`→`blog_naver`, `kakao`→`kakao_channel`. 호출자가 enum 으로 분기할 수 있어야 한다.

**3. 미확인을 정직하게 표시.** 정보가 없을 때 빈 문자열 `""` 대신 `null` 사용. `verification_status` 는 직접 본문에서 확인했으면 `"verified"`, 못 봤으면 `"unverified"`, 추론했으면 `"inferred"`. 광고채널 미등록도 "확인했음"의 결과이므로 `unverified` 로 기록하고 `raw_notes` 에 사유 적기.

**4. 영업 신호를 잘 살릴 것.** `mention_count`, `event_count`, `ad_active`, `follower_count`, `last_post_at` 같은 숫자·날짜는 영업팀이 가장 먼저 보는 신호다. 본문에서 확인 가능하면 반드시 채운다.

**5. 검증된 출력만 반환.** 마지막에 반드시 `scripts/validate_output.py` 로 검증하고, 실패 시 호출자에게 어떤 필드가 문제인지 알린다.

**6. JSON 은 Write 도구로 저장.** 결과 JSON 을 Write 도구로 `output/` 에 직접 저장한다. Write 의 content 는 도구 입력 파라미터로 전달되어 즉시 쓰기가 가능하다. 응답 본문에 JSON 전체를 포함하면 LLM 이 토큰 단위로 스트리밍하게 되어 5분+ 낭비.

**7. 턴 효율.** 20~25턴 목표. 독립적인 도구 호출은 반드시 한 턴에 병렬로 묶는다. 중간 진행 보고 text 는 최소화.

## claude-agent-sdk 에서 사용할 때

이 스킬은 SDK 의 system prompt 에 디렉토리 그대로 마운트하거나, 본문을 system 메시지에 inline 으로 포함시켜 사용할 수 있다. 권장 패턴:

```python
from claude_agent_sdk import query, ClaudeAgentOptions

options = ClaudeAgentOptions(
    cwd="/path/to/project",  # .claude/skills/hospital-crawler/ 가 보이는 위치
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
- `references/retro.md` — 회고 로그 기반 스킬 개선 프로세스
- `retro/issues.jsonl` — 크롤링 회고 로그 (자동 누적)
