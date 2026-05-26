# 회고 로그 기반 스킬 개선 프로세스

## 목적

크롤링은 가볍게 유지하되, 매번 겪는 문제를 기록해서 스킬을 점진적으로 고도화한다.
크롤링 비용을 늘리지 않고 학습 효과를 얻는 구조.

```
크롤링 → JSON + retro 로그 → (5건+ 쌓이면) → 배치 개선 → 스킬 파일 업데이트
```

## 이슈 타입별 수정 대상

| type | 설명 | 주요 target |
|---|---|---|
| `search_miss` | 등록된 채널을 검색으로 못 찾음 | `channels.md` |
| `alias_miss` | 표준명 매칭 실패 (추가 가능한 별칭) | `aliases.json` |
| `tool_fail` | 도구가 정보 추출에 실패 | `channels.md`, `SKILL.md` |
| `data_gap` | 특정 필드를 채울 방법이 없었음 | `schema-fields.md`, `channels.md` |
| `workflow_gap` | 워크플로 단계에 빠진 절차 | `SKILL.md` |

## 개선 배치 실행 방법

`retro/issues.jsonl` 이 5건 이상 쌓였을 때, 별도 대화에서:

```
retro/issues.jsonl 을 읽고 hospital-crawler 스킬 파일들을 개선해줘
```

## 개선 배치 워크플로

### 1. 이슈 로드 & 그룹핑
- `retro/issues.jsonl` 전체를 읽는다
- `target` 기준으로 그룹핑한다
- 같은 문제가 여러 병원에서 반복되면 우선순위를 높인다

### 2. target 별 수정 적용

#### `aliases.json` (alias_miss)
- `detail` 에서 raw_name 과 의도한 canonical_name 을 파악
- `data/equipment.json` 또는 `data/products.json` 에 해당 canonical_name 이 실제 존재하는지 확인
- 존재하면 `aliases.json` 의 해당 항목 `aliases` 배열에 추가
- 존재하지 않으면 **새 장비/제품 등록이 필요한지** 판단 → 필요하면 equipment.json 또는 products.json 에도 추가

#### `channels.md` (search_miss, tool_fail)
- 실패한 검색 전략을 파악하고, 성공한 대안(fix 필드)을 가이드에 반영
- 예: "바비톡은 site: 검색이 SPA 때문에 불안정 → Playwright 직접 검색 병행" 을 해당 섹션에 추가

#### `SKILL.md` (workflow_gap)
- 워크플로 단계에서 빠진 절차를 추가
- 단, 단계를 늘리는 것보다 기존 단계 안에 분기/체크를 추가하는 방향 선호

#### `schema-fields.md` (data_gap)
- 특정 필드를 채우기 어려운 이유와 대안을 가이드에 반영

#### `equipment.json` / `products.json` (alias_miss 에서 파생)
- 완전히 새로운 장비/제품이 발견되면 추가
- 기존 항목의 정보 보강 (category, notes 등)

### 3. 검증
- 수정된 aliases.json 이 유효한 JSON 인지 확인
- `scripts/match_reference.py` 로 이번에 실패했던 raw_name 들을 재매칭해서 통과하는지 확인
- 수정된 channels.md 의 가이드가 구체적이고 실행 가능한지 확인

### 4. 처리 완료 표시
- 적용된 이슈는 `retro/issues.jsonl` 에서 삭제하거나, `retro/applied/` 로 이동
- 적용 불가한 이슈는 `retro/issues.jsonl` 에 남겨두되 사유를 코멘트

## 기록하지 않을 것

- 일회성 네트워크 에러, 타임아웃
- 병원 자체의 데이터 부재 (홈페이지가 없는 것은 스킬 문제가 아님)
- 이미 `null` + `unverified` 로 정직하게 처리된 항목
- 크롤링 결과 자체에 대한 피드백 (그건 output JSON 의 crawl_meta.notes 에)
