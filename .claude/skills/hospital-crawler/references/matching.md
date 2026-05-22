# 표준명 매칭 규칙

`products[]` 와 `equipment[]` 의 `matched_name_kr` 은 `data/` 의 표준명을 **글자 그대로 복사**한다. 이 규칙이 매칭 신뢰성의 근간이다.

## 데이터 소스

- `data/products.json` — 제품 목록. 각 row 의 `product_kr` 가 표준명.
- `data/equipment.json` — 장비 목록. 각 row 의 `name_kr` 가 표준명.
- `data/aliases.json` — `{equipment: [...], product: [...]}` 구조. 각 항목은 `canonical_name` + `aliases` 배열.

## 매칭 알고리즘 (3단계, 위에서 아래로)

### 1단계: 정확 일치 (canonical)
병원 본문에 나타난 `raw_name` 의 **정규화된 문자열**(공백·기호 제거 + 소문자/한글 그대로)이
- `products.json` 의 어떤 row 의 `product_kr` 와 같으면 → `matched_name_kr` = 그 `product_kr`
- `equipment.json` 의 어떤 row 의 `name_kr` 와 같으면 → `matched_name_kr` = 그 `name_kr`

### 2단계: 별칭 일치 (aliases)
1단계 실패 시 `aliases.json` 의 `aliases` 배열을 검사. 정규화 일치하는 alias 가 있으면 그 `canonical_name` 을 사용. 단, `canonical_name` 이 실제로 products.json 또는 equipment.json 에 표준명으로 등재되어 있는지 한 번 더 확인하고 사용한다.

### 3단계: 매칭 실패
1·2단계 모두 실패하면 **`matched_name_kr` 을 `null`**, `verification_status: "unverified"` 로 둔다. **유사 표기를 추측하지 않는다.** raw_name 만 보존하면 후처리에서 새 alias 로 추가하거나 신규 제품으로 인식할 수 있다.

## 정규화 규칙

비교 전 양쪽 문자열에 같은 정규화를 적용:
- 양 끝 공백 제거
- 연속 공백 → 단일 공백
- 전각 → 반각
- 영문 대소문자 통일 (소문자)
- `™`, `®`, `()` 안의 단위 표기 등 부가 기호 제거는 신중하게 — 의미가 달라질 수 있음

## 예시

| raw_name (병원 표기) | 매칭 단계 | matched_name_kr | 비고 |
|---|---|---|---|
| `써마지 FLX` | 1단계 정확 | `써마지 FLX` | equipment.json no.4 |
| `Thermage FLX` | 2단계 alias | `써마지 FLX` | aliases.equipment 의 alias |
| `써마지` | 2단계 alias | `써마지 FLX` | "써마지" 가 FLX 의 alias 로 등록됨 |
| `울쎄라` | 1단계 정확 | `울쎄라` | (FLX와 별개 — 1세대) |
| `울쎄라피` | 2단계 alias | `울쎄라` | aliases.equipment |
| `울쎄라 프라임` | 2단계 alias | `울쎄라피 프라임` | 2세대 |
| `리쥬란` | 2단계 alias | `리쥬란 힐러` | aliases.product |
| `엘라비에 리투오` | 1단계 정확 | `엘라비에 리투오` | products.json |
| `Rejuran HB` | 2단계 alias | `리쥬란 HB` |  |
| `옵디뉴` | 매칭 실패 | `null` | `data/` 에 없음. raw_name 만 보존 |

## 같은 raw_name 이 products / equipment 양쪽에 매칭될 때

거의 일어나지 않지만 일어난다면(예: 어떤 표기가 양쪽에 등재) **시술 컨텍스트에서 의미 있는 쪽**을 선택하라:
- 본문이 "...주사", "...제제", "...앰플" 맥락이면 product
- "...장비", "...레이저", "...HIFU" 맥락이면 equipment

## treatments 의 linked_equipment / linked_product

`treatments[].linked_equipment` 와 `linked_product` 는 시술이 사용하는 장비·제품의 `matched_name_kr` 를 그대로 복사한다. matched_name_kr 가 `null` 이면 linked 도 `null`. **여기서도 추측 매칭 금지.** 예시:

```json
{
  "treatment_name": "써마지 FLX 600샷",
  "linked_equipment": "써마지 FLX",   // equipment[] 중 matched_name_kr 와 동일
  "linked_product": null
}
```

## 헬퍼 스크립트

`scripts/match_reference.py` — raw_name 을 받아 매칭 결과를 반환하는 헬퍼:
```bash
python .claude/skills/hospital-crawler/scripts/match_reference.py "써마지 FLX"
# → {"type": "equipment", "matched_name_kr": "써마지 FLX"}
```

크롤 결과를 정리할 때 일괄 검증하거나, 매칭 실패 항목만 추려 추가 alias 후보로 보고할 때 유용. **단, 스킬의 매칭 책임은 에이전트가 `data/` 를 읽고 직접 결정하는 것이고, 이 스크립트는 검증·보조용**이다.
