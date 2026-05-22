# 채널별 발굴·추출 가이드

`channels[]` 배열에 들어갈 후보 채널은 스키마 enum 에 정의되어 있다:

```
own (2종):         naver_place, homepage
sns (4종):         instagram, blog_naver, kakao_channel, youtube
advertising (4종): gangnamunni, babitalk, yeoshin, sungyesa
other:             other
```

**핵심**: own 2종 + SNS 4종 + 광고 4종 = **총 10개 슬롯을 각각 "있다/없다" 명시적으로 판정**해 출력에 기록한다. 운영 여부 자체가 영업 신호이므로, 검색했으나 미운영/미등록인 경우에도 `verification_status: "unverified"` + 빈 metadata + `raw_notes: "운영 흔적 없음"` 형태로 기록한다. (own 2종은 거의 항상 존재하므로 발견 안 되면 자연스럽게 누락.)

---

## 1. 네이버 플레이스 (`naver_place`, category: `own`)

**URL 패턴**: `https://m.place.naver.com/hospital/{id}` 또는 `https://map.naver.com/v5/entry/place/{id}`

**시작점**: 입력의 `naver_place_url` 이 있으면 그대로 사용. 없으면 WebSearch 로 `"{병원명} {지점명} 네이버 지도"`.

**추출 포인트**:
- `hospital.name.official` — 페이지 상단의 공식 명
- `hospital.address.*` — 도로명·상세 주소, 좌표는 URL 또는 메타에서
- `hospital.contact.phone`
- `hospital.operations.business_hours`, `parking`, `facilities`
- `metadata.rating`, `metadata.review_visitor_count`, `metadata.review_blog_count`
- `metadata.id_in_platform` — URL 의 hospital id 부분
- 페이지 내 외부 링크: 홈페이지·블로그·인스타·카카오 — `channels[]` 에 별도 항목으로 추가
- 의사 정보가 노출되어 있으면 `doctors[]` 시드로 활용 (보통 홈페이지에서 더 풍부함)

**도구 우선순위**: Playwright (동적 렌더링) → WebFetch (fallback, 일부 텍스트만)

---

## 2. 홈페이지 (`homepage`, category: `own`)

**시작점**: 네이버 플레이스에서 외부 링크로 발견. 없으면 WebSearch `"{병원명} 공식홈페이지"`.

**추출 포인트** (홈페이지가 가장 풍부한 정보원):
- `hospital.business.specialty`, `business_no`, `opened_at` — 푸터/회사소개
- `hospital.operations.business_hours` 더 자세히
- `hospital.branches` — "지점안내" / "branches" 페이지에서 sibling_branches 수집
- `hospital.languages.supported` — 우상단 언어 토글, hreflang, /en/, /jp/, /zh-cn/ 같은 경로
- `doctors[]` — "의료진" / "doctors" 페이지에서 풀 정보 (학력·경력·학회·수상)
- `equipment[]` — "장비안내" / "equipment" / "equipments"
- `products[]` — "시술안내" 본문에서 제품명 언급
- `treatments[]` — "비급여 수가표" / "이벤트" / "프로모션" 페이지의 시술명·가격
- `channels` 의 자체 channel `metadata.event_count` — 이벤트 페이지 항목 수

**도구**: 대부분 WebFetch 로 충분. 일부 SPA 는 Playwright 가 필요.

**주의**: 네트워크 그룹(예: "더힐피부과의원") 의 본점/지점 사이트가 분리되어 있을 수 있음. 입력 병원이 어느 지점인지 정확히 매칭할 것 — 잠실점 데이터에 신사본점 가격을 끌고 오면 오염된다.

---

## 3. SNS (`category: sns`)

4종 모두 운영 여부 확인 후 `channels[]` 에 기록. 운영 안 해도 `verification_status: "unverified"` + 빈 metadata + raw_notes 명시.

### 3-1. 인스타그램 (`instagram`)
- **시작점**: 홈페이지·네이버 플레이스의 SNS 링크. 없으면 WebSearch `"{병원명} 인스타그램"` 또는 `site:instagram.com {병원명}`.
- **URL**: `https://www.instagram.com/{handle}/`
- **추출**: `id_in_platform`=handle, `follower_count`, `post_count`, `last_post_at`. 본문 캡션·해시태그에서 제품·장비·시술 언급 → sources 추가.
- **도구**: 로그인 벽 때문에 Playwright 권장. WebFetch 는 og:description 정도만.

### 3-2. 네이버 블로그 (`blog_naver`)
- **URL**: `https://blog.naver.com/{id}` 또는 `https://m.blog.naver.com/{id}`
- **추출**: `id_in_platform`=블로그 id, `post_count`, `last_post_at`. 본문에서 제품·장비·시술명 언급 → sources 추가.
- **도구**: WebFetch 로 mobile 페이지 또는 RSS 정적 텍스트 추출 가능.

### 3-3. 카카오 채널 (`kakao_channel`)
- **URL**: `https://pf.kakao.com/{handle}`
- **추출**: handle, `follower_count` (있으면). 본문 정보는 적음 — 채널 존재 자체가 영업 신호.

### 3-4. 유튜브 (`youtube`)
- **시작점**: 홈페이지 푸터 또는 WebSearch `site:youtube.com {병원명}` / `"{병원명}" youtube 채널`.
- **URL**: `https://www.youtube.com/@{handle}` 또는 `https://www.youtube.com/channel/{channel_id}`
- **추출**: handle 또는 channel_id, `follower_count` (구독자 수), `post_count` (영상 수), `last_post_at` (최근 영상 날짜).
- **주의**: 영상 콘텐츠 본문에서 시술·장비 언급은 자막/제목/설명 정도. 본문 추출 효용은 인스타·블로그보다 낮음 — 채널 존재와 활동 빈도가 가장 큰 신호.

---

## 4. 광고채널 (`category: advertising`)

4종 모두 등록 여부 확인 후 `channels[]` 에 기록. 미등록도 `url=null`, `event_count=0`, `ad_active=0`, `verification_status: "unverified"` + raw_notes 명시.

### 병원 상세 페이지 URL 패턴

| 채널 | URL 패턴 | id_in_platform |
|---|---|---|
| `gangnamunni` | `https://www.gangnamunni.com/hospitals/{key}` | `{key}` (정수) |
| `babitalk` | `https://web.babitalk.com/hospitals/{key}` | `{key}` (정수) — **`web.` 서브도메인 주의** |
| `yeoshin` | `https://www.yeoshin.co.kr/hospitals/{key}` | `{key}` (정수) |
| `sungyesa` | `https://sungyesa.com/hlist/{key}` | `{key}` (정수) |

`{key}` 는 직접 추측할 수 없고 검색으로 발견해야 한다. 다만 패턴을 알면:
- 검색 결과에서 어떤 형태의 URL 만 골라낼지 명확 (`/hospitals/{n}` 또는 `/hlist/{n}` 형태가 병원 상세, 나머지는 후기·카드·이벤트 페이지)
- `id_in_platform` 은 URL 마지막 path segment 그대로
- 발견된 URL 을 패턴에 맞춰 정규화

### 검색 전략 (key 발견 → 상세 페이지 진입)

각 채널마다 다음 순서로 시도:

1. **`site:` 검색**으로 도메인 한정해 병원명 검색:
   - `site:gangnamunni.com/hospitals "{병원명}"`
   - `site:web.babitalk.com/hospitals "{병원명}"`
   - `site:yeoshin.co.kr/hospitals "{병원명}"`
   - `site:sungyesa.com/hlist "{병원명}"`
2. 결과에서 위 표의 URL 패턴에 부합하는 결과 추출 → `{key}` 확보
3. 그 상세 페이지를 WebFetch 또는 Playwright 로 직접 열어 메타 추출
4. 검색 결과 0건이거나 다른 지점만 나오면 **미등록**으로 판정

### 추출 포인트 (등록된 경우)

- `url` — 위 표의 패턴 그대로
- `metadata.id_in_platform` — URL 의 `{key}`
- `metadata.rating`, `metadata.event_count` (이벤트 카드 수), `metadata.ad_active` (광고 노출 여부)
- `metadata.review_visitor_count` 또는 `review_blog_count` — 후기 수 (성예사는 "후기/리뷰" 게시물 수)
- 이벤트 카드의 시술명·가격·기간 → `treatments[]` 에 추가, `source.channel = "gangnamunni"` 등

### 미등록은 명시적으로 기록

검색 결과 0건 또는 다른 지점만 노출되면:
```json
{
  "channel_type": "gangnamunni",
  "category": "advertising",
  "url": null,
  "verification_status": "unverified",
  "metadata": {"event_count": 0, "ad_active": 0, ...},
  "raw_notes": "잠실점 미등록 확인. 형제 지점(신사본점 hospitals/7698) 은 등록"
}
```

### 도구 선택

- **강남언니·바비톡**: SPA + JS 리다이렉트 트랩 있음 → Playwright 권장. 단 검색은 일반 검색엔진(WebSearch) 이 빠르고, 발견한 URL 만 Playwright 로 진입.
- **여신티켓**: WebFetch 로도 메타 추출 가능. SSR 일부 포함.
- **성예사**: 검색 결과·상세 페이지 모두 SSR → WebFetch 가 잘 통하는 편.

---

## 5. `other` (예외 채널)

위 10종 중 어디에도 안 들어가는데 영업 가치가 있다고 판단되는 채널은 `channel_type: "other"` + `raw_notes` 에 어떤 채널인지 적어 보존. 단, 가급적 10종 안에서 분류 가능한지 먼저 검토.

---

## 채널 발굴 순서 (한 번 더)

1. **네이버 플레이스** (입력에 url 있음) → 가장 풍부한 메타와 다른 채널 링크
2. **공식 홈페이지** → 의사·장비·제품·시술·지점·언어
3. **SNS 4종** (인스타·네이버블로그·카카오채널·유튜브) — 운영 여부 모두 확인, 미운영도 명시
4. **광고채널 4종** (강남언니·바비톡·여신티켓·성예사) 모두 검색 → 등록 여부 + 등록 시 이벤트·가격·후기 수 추출

각 단계에서 발견한 URL 은 `crawl_meta.sources_used` 에 추가.
