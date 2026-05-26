# 출력 필드 채움 가이드 (자주 놓치는 부분 포함)

`data/output-schema/output_schema.json` 의 7개 키별로 자주 빠뜨리는 부분과 채움 요령. 스키마 정의 자체는 그쪽에 있으니 여긴 **실용 팁** 위주.

---

## hospital

### identifier
- `hospital_id_external`: 입력 dict 에 별도 외부 id 가 없으면 다음 규칙으로 생성:
  - naver_place_id 가 있으면 `PD-{naver_place_id}`
  - 없고 입력 dict 의 `id` 가 있으면 `PD-{id}`
- `naver_place_url` / `naver_place_id`: 입력에서 그대로 또는 발굴 결과로 채움.

### identity_verification
- 입력의 hospital_name 과 실제 발견한 official 명이 일치 = `"match"`
- 부분 일치 (예: "더힐피부과의원" vs "더힐피부과의원 잠실") = `"partial"`
- 다른 병원 같음 (다른 주소) = `"mismatch"` — 이 경우 `crawl_meta.status = "failed"` 로 가야 한다

### address
- `sido`, `sigungu` 는 필수. 입력에 있으면 그대로, 없거나 다르면 발견한 값으로.
- `latitude/longitude` 는 number (float). 문자열 금지.

### operations.facilities
- 배열 권장. 네이버 플레이스의 칩들("주차", "예약", "단체 이용") 을 그대로 배열에 담는다.
- 문자열로 받았으면 그대로 둬도 schema 허용.

### branches
- **이 병원이 그룹의 한 지점인지** 정확히 판정.
  - `type: "single"` — 단독
  - `type: "branch"` — 그룹의 한 지점
  - `type: "headquarters"` — 그룹의 본점
- `sibling_branches` 에는 **본 지점은 제외**. 본점이라면 모든 지점, 지점이라면 본점 + 다른 지점들.
- 형제 지점의 `naver_place_id` 를 알 수 있으면 채움. 모르면 `null`.

### languages
- `supported`: ISO 639-1. 한국어만이면 `["ko"]`. 영중일러시아 모두면 `["ko", "en", "zh-CN", "ja", "ru"]`.
- `detection_evidence`: 어떻게 알았는지를 객체 배열로. 빈 배열도 OK.

---

## doctors

- `representative` (대표원장 여부) 와 `role` 을 잘 구분. 대표원장 한 명만 `true`, 나머지는 `false`.
- `is_specialist`: 의사 전문의 여부. "피부과 전문의" 표기 있으면 `1`, 일반의면 `0`, 모르면 `null`. (schema 는 boolean/integer 모두 허용하지만 integer 권장)
- `introduction`: 한 줄. 문장이 여러 줄이면 배열로 분리해도 OK.
- `career`, `society`, `awards`, `license_school`: 텍스트 또는 배열. 가능하면 배열로 (구조화 가치 높음).
- `consultation_areas`: 진료 영역 키워드 배열. 자유 텍스트보다 표준 카테고리("리프팅", "스킨부스터", "여드름", "안티에이징" 등) 권장.
- `verification_status`: 홈페이지에서 직접 본 정보면 `"verified"`, 네이버 플레이스 일부만 봤으면 `"unverified"`, 추론(예: 사진만 보고 역할 추정)이면 `"inferred"`.

---

## channels

- 각 채널은 **반드시 한 번**만 등장. 같은 인스타 계정을 두 번 적지 말 것.
- `channel_type`: 스키마 enum 엄수. 자주 틀리는 표기:
  - ❌ `naver_blog` → ✅ `blog_naver`
  - ❌ `kakao` → ✅ `kakao_channel`
  - ❌ `naver` → ✅ `naver_place`
- `category` 는 channel_type 에서 결정적:
  - `own`: naver_place, homepage
  - `sns`: instagram, blog_naver, kakao_channel, youtube
  - `advertising`: gangnamunni, babitalk, yeoshin, sungyesa

### metadata
- 숫자 필드는 모두 nullable. 본문에 명시되지 않은 값은 `null`. 0 이라고 추정하지 말 것.
- `event_count`:
  - 광고채널: 활성 이벤트 시술 카드 개수
  - 자체 채널: 홈페이지 이벤트 페이지의 항목 수
- `ad_active`: 광고채널에서 유료 광고 노출 여부 (검색 상단/스폰서 표시). 0/1.
- `last_post_at`: ISO 날짜 (YYYY-MM-DD).

---

## products / equipment

- `raw_name`: 병원 표기 **원문 그대로**. "써마지FLX(4세대)" 라고 적혀 있으면 그대로.
- `matched_name_kr`: `data/` 의 표준명을 글자 그대로. 모르면 `null` ← **추측 금지** (자세한 매칭 규칙은 `matching.md`)
- `matched_name_en`: `data/` 에 `product_en`/`name_en` 있으면 복사.
- `category`: `data/` 의 `category` 그대로 복사.
- `mention_count`: 모든 수집 본문(홈페이지 + 블로그 + 인스타 캡션 등)에서 그 항목이 언급된 총 횟수. 영업 신호.
- `sources[]`: 채널마다 한 객체. 같은 SKU 가 홈페이지·블로그·인스타에 나오면 3개 source.
- `sources[].channel`: `channels[].channel_type` 값을 권장 (예: `"homepage"`, `"blog_naver"`).
- `sources[].evidence`: 인용된 본문 일부 (한 줄). 사람이 검증할 때 단서.

---

## treatments

- `treatment_name`: 시술명 원문 (예: "써마지 FLX 600샷").
- `linked_equipment` / `linked_product`: equipment[]/products[] 의 `matched_name_kr` 그대로. 둘 다 null 도 가능 (예: 보톡스 사각턱 → 톡신은 시술 카테고리, 특정 제품 명시 없을 때).
- `price.text`: 원문 ("180만원", "5~12만원", "상담 후 결정", "이벤트가 33만원(정가 50만원)").
- `price.low`/`price.high`: 정수 KRW. 단일 가격이면 같은 값. "상담 후 결정" 같은 경우 둘 다 `null`.
- `price.unit`: "회", "cc", "샷", "부위", "패키지" 등.
- `package.event_period`: 기간이 있는 이벤트면 `"2026-05-01 ~ 2026-05-31"` 형태.
- `source.channel` / `source.url`: 이 시술 정보를 본 채널. 같은 시술이 홈페이지·강남언니 양쪽에 있으면 보통 광고채널 가격을 우선 (이벤트가 반영).

---

## crawl_meta

- `status`:
  - `"success"`: 핵심 정보(이름·주소·식별자 + 채널 1개 이상) 확보 + 의사·장비·제품·시술 중 2개 이상 카테고리 채움
  - `"partial"`: 위 기준 미달이지만 일부 확보. 어떤 부분이 부족한지 `notes` 에 명시.
  - `"failed"`: 병원 식별 자체 실패 또는 mismatch. `error_message` 에 사유.
- `sources_used`: 실제 열어본(또는 검색한) URL 들. 검색만 한 광고채널도 검색 결과 페이지 URL 을 적어두면 재현성 좋음.
- `crawl_date`: 오늘 날짜 ISO.
- `notes`: 영업팀이 한 줄로 읽을 만한 인사이트. 예:
  - "강남언니·바비톡 잠실점 미등록, 형제 지점은 등록 — 잠실점 신규 영업 기회"
  - "홈페이지 5개 언어 운영 — K-뷰티 인바운드 영업 가치 높음"
  - "최근 30일 인스타 포스트 다수, 최근 블로그 포스트 미공개 → SNS 활성"
- `tool_calls_approx`: 대략. 정확치 몰라도 됨.

---

## run_meta

호출자(runner) 가 SDK 응답에서 채워 넣는 영역. 에이전트가 모르면 모두 `null` 로 둬도 됨. 단, `model` 필드만 스킬이 자기 모델명을 알면 채울 수 있다.

---

## 자주 발생하는 검증 오류 패턴

`scripts/validate_output.py` 가 자주 잡는 오류:
1. `channel_type` 이 enum 에 없는 값 (`naver_blog`, `kakao`)
2. `category` 가 enum 에 없는 값 (`SNS` 대문자, `own_channel`)
3. `verification_status` 가 enum 에 없는 값 (`확인됨`, `partial`)
4. number 필드에 string 들어감 (`"4.7"` 대신 `4.7`)
5. required 필드 누락 (`hospital.address.sido`, `doctors[].name`, `products[].raw_name`)
6. `hospital.identifier.hospital_id_external` 누락 또는 빈 문자열
7. `address.latitude/longitude` 가 string 으로 들어감

검증 실패 시 위 패턴부터 점검.
