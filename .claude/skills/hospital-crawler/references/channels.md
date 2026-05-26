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

**도구**: **Playwright 필수**. 네이버 플레이스는 JS 렌더링 없이는 정보가 안 보인다. 탭 전환(홈→정보), 영업시간 펼치기, SNS 링크 추출에 모두 상호작용이 필요. `browser_evaluate` 로 DOM 에서 외부 링크(홈페이지·SNS URL)를 일괄 추출하면 효율적:
```javascript
// SNS 링크 일괄 추출 예시
() => {
  const results = {};
  document.querySelectorAll('a[href]').forEach(a => {
    const href = a.getAttribute('href');
    if (href && (href.includes('instagram') || href.includes('youtube') || href.includes('blog.naver') || href.includes('kakao') || href.includes('wooubit')))
      results[href] = a.textContent.trim();
  });
  return results;
}
```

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

**도구**: **WebFetch 우선**, SPA·이미지 중심 사이트는 Playwright 폴백.
- WebFetch 로 메인 페이지 + 하위 페이지(의료진·장비·이벤트) 를 빠르게 훑는다
- **시술소개(product) 페이지를 우선 크롤링** — 네이버 플레이스 소개란보다 정확한 장비명·제품명을 사용하는 경우가 많아 매칭 성공률이 높다
- **이미지 중심 이벤트 페이지**: WebFetch 로 텍스트 추출이 안 되면 **이미지를 직접 읽는다**:
  1. Playwright `browser_evaluate` 로 `<img>` 태그의 src URL 추출
  2. curl 로 이미지 다운로드 (`/tmp/` 에 저장)
  3. Read 도구로 이미지 파일을 열면 멀티모달 LLM이 이미지 내 텍스트(시술명·가격·기간)를 인식
  4. 추출 후 임시 파일 삭제
  - 이 방법은 광고채널 미등록 병원에서 특히 유용 — 홈페이지 이벤트가 유일한 가격 소스
- **SPA** (React/Vue 등 CSR): Playwright 로 렌더링 후 snapshot

**주의**: 네트워크 그룹(예: "더힐피부과의원") 의 본점/지점 사이트가 분리되어 있을 수 있음. 입력 병원이 어느 지점인지 정확히 매칭할 것 — 잠실점 데이터에 신사본점 가격을 끌고 오면 오염된다.

---

## 3. SNS (`category: sns`)

4종 모두 운영 여부 확인 후 `channels[]` 에 기록. 운영 안 해도 `verification_status: "unverified"` + 빈 metadata + raw_notes 명시.

### 3-1. 인스타그램 (`instagram`)
- **시작점**: 홈페이지·네이버 플레이스의 SNS 링크. 없으면 WebSearch `"{병원명} 인스타그램"` 또는 `site:instagram.com {병원명}`.
- **URL**: `https://www.instagram.com/{handle}/`
- **추출**: `id_in_platform`=handle, `follower_count`, `post_count`, `last_post_at`. 본문 캡션·해시태그에서 제품·장비·시술 언급 → sources 추가.

#### 인스타그램 메타태그 추출 (로그인 벽 우회)

인스타그램은 비로그인 시 로그인 페이지로 리다이렉트하지만, **initial HTML 응답의 `<head>`에 메타태그가 이미 포함**되어 있다. 로그인 없이 팔로워 수·게시물 수·bio 전문을 추출할 수 있다.

**도구 우선순위**: Bash(`curl`) > Playwright(`browser_evaluate`) > WebFetch

- **`curl` (가장 가볍고 안정적)**: raw HTML 을 직접 받아 `<head>` 메타태그를 파싱. Playwright 브라우저 불필요.
- **Playwright `browser_evaluate`**: `browser_navigate` 직후 DOM 에서 `document.querySelectorAll('meta')` 실행. snapshot 을 먼저 찍으면 리다이렉트가 완료되므로 evaluate 를 먼저 호출.
- **WebFetch (비추)**: HTML→markdown 변환 과정에서 `<head>` 메타태그가 제거되어 정보 유실.

**curl 방법** (권장):
```bash
# og:description (팔로워/게시물 수)
curl -s -L -H "User-Agent: Mozilla/5.0" "https://www.instagram.com/{handle}/" \
  | grep -oP '<meta\s+(property|name)="(og:description|description)"[^>]*content="[^"]*"'

# description (bio 전문 포함)
curl -s -L -H "User-Agent: Mozilla/5.0" "https://www.instagram.com/{handle}/" \
  | grep -oP 'content="[^"]*"' | head -20
```

**Playwright 방법** (Bash 불가 시):
```javascript
// browser_navigate 직후, browser_snapshot 전에 실행
() => {
  const metas = {};
  document.querySelectorAll('meta').forEach(m => {
    const key = m.getAttribute('property') || m.getAttribute('name');
    const val = m.getAttribute('content');
    if (key && val) metas[key] = val;
  });
  return metas;
}
```

**추출 가능한 메타태그와 매핑**:

| 메타 키 | 예시 값 | 매핑 필드 |
|---|---|---|
| `og:title` | `유라인클리닉 [컷주사 ㅣ ...](@handle)` | 프로필명, 시술 키워드 |
| `og:description` | `팔로워 9,408명, 팔로잉 4,081명, 게시물 1,535개 - ...` | `follower_count`, `post_count` |
| `description` | `...님의 Instagram 계정: 'bio 전문...'` | bio 텍스트 (전화번호·카카오톡 등 연락처 포함) |
| `og:image` | CDN 프로필 사진 URL | `image_url` (필요 시) |
| `og:url` | `https://www.instagram.com/{handle}/` | 정규 URL |
| `og:type` | `profile` | 계정 유형 확인 |
| `al:ios:url` | `instagram://user?username={handle}` | handle 재확인 |

**파싱 규칙**:
- `og:description` 에서 정규식 `팔로워 ([\d,]+)명, 팔로잉 ([\d,]+)명, 게시물 ([\d,]+)개` 로 숫자 추출. 영문 응답일 경우 `([\d,]+) Followers, ([\d,]+) Following, ([\d,]+) Posts`
- `description` 에서 `님의 Instagram 계정: '...'` 또는 `Instagram: '...'` 부분이 bio 전문 (줄바꿈 `\n` 포함)
- bio 에서 전화번호·카카오톡 ID·외부 링크 등 연락처 정보 추가 추출 가능

### 3-2. 네이버 블로그 (`blog_naver`)
- **URL**: `https://blog.naver.com/{id}` 또는 `https://m.blog.naver.com/{id}`
- **추출**: `id_in_platform`=블로그 id, `post_count`, `last_post_at`. 본문에서 제품·장비·시술명 언급 → sources 추가.
- **도구**: **Playwright (mobile 버전) 우선**. WebFetch 는 blog.naver.com 을 차단하는 경우가 많다. `m.blog.naver.com/{id}` 로 navigate 후:
  - 총 방문수: 헤더 영역의 "오늘 N / 전체 N" 텍스트
  - 최근 게시일: `browser_evaluate` 로 날짜 패턴(`YYYY. M. D.`) 추출
  - 게시물 제목에서 시술·제품명 키워드 확인
- **curl 폴백**: RSS(`https://rss.blog.naver.com/{id}.xml`) 로 최근 게시물 제목·날짜를 가져올 수 있음 (게시물 수는 불가)

### 3-3. 카카오 채널 (`kakao_channel`)
- **URL**: `https://pf.kakao.com/{handle}`
- **추출**: handle, `follower_count` (있으면). 본문 정보는 적음 — 채널 존재 자체가 영업 신호.
- **도구**: **curl 또는 WebFetch**. 간단한 정적 페이지.

### 3-4. 유튜브 (`youtube`)
- **시작점**: 홈페이지 푸터 또는 WebSearch `site:youtube.com {병원명}` / `"{병원명}" youtube 채널`.
- **URL**: `https://www.youtube.com/@{handle}` 또는 `https://www.youtube.com/channel/{channel_id}`
- **추출**: handle 또는 channel_id, `follower_count` (구독자 수), `post_count` (영상 수), `last_post_at` (최근 영상 날짜).
- **도구**: **Playwright 우선**. 구독자 수·동영상 수가 JS 렌더링 후에만 노출된다. `browser_snapshot` 의 채널 헤더 영역에서 "구독자 N명", "동영상 N개" 텍스트를 읽는다. curl 로 og:description 을 시도할 수 있지만 구독자 수가 포함되지 않는 경우가 많다.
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
   - ~~`site:web.babitalk.com/hospitals "{병원명}"`~~ → **바비톡은 SPA 라 site: 검색 불안정.** `"{병원명}" 바비톡` 으로 일반 검색 우회. 그래도 안 나오면 Playwright 로 `web.babitalk.com` 직접 접속 후 사이트 내 검색.
   - `site:yeoshin.co.kr/hospitals "{병원명}"` → 결과에서 `/hospitals/{key}` URL 이 안 나오면 Playwright 로 yeoshin.co.kr 직접 접속 후 사이트 내 검색.
   - `site:sungyesa.com/hlist "{병원명}"` → URL 형태 주의: `/hlist/{key}` 또는 `/new/bbs/board.php?bo_table=hlist&wr_id={key}` 두 가지 모두 가능. `wr_id` 값이 `id_in_platform`.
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

### 도구 선택 (채널별)

#### 강남언니 (`gangnamunni`) — Playwright 필수
- SPA + JS 리다이렉트 트랩. WebFetch 로는 빈 페이지만 나온다.
- **발견**: WebSearch `"{병원명}" site:gangnamunni.com` → 검색 결과에서 `/hospitals/{key}` URL 추출
- **상세 추출**: Playwright 로 해당 URL 또는 `gangnamunni.com/search?q={병원명}` 에 직접 진입.
  검색 결과 snapshot 에서 병원 카드의 평점·리뷰수·이벤트수·다국어 지원 정보를 한 번에 읽을 수 있다.

#### 바비톡 (`babitalk`) — Playwright 필수
- SPA. **`site:web.babitalk.com` 검색은 불안정** (SPA 라 인덱싱이 안 되는 경우 많음).
- **발견 전략 (2가지 병행)**:
  1. WebSearch `"{병원명}" 바비톡` (일반 검색으로 우회 — site: 대신)
  2. 1에서 못 찾으면 Playwright 로 `web.babitalk.com` 에 직접 접속 → 사이트 내 검색
- **상세 추출**: Playwright 로 `/hospitals/{key}` 진입. 평점·후기수·이벤트수·의사수·상담신청수 등 풍부.

#### 여신티켓 (`yeoshin`) — WebFetch → Playwright 폴백
- SSR 일부 포함. WebFetch 로 병원명·평점·후기수·등록 상태 추출 가능.
- **URL 확보 실패 빈도 높음**: `site:yeoshin.co.kr/hospitals` 검색 결과가 `/hospitals/{key}` 대신 일반 페이지(/en 등)로 연결되는 경우 있음. 이 경우 Playwright 로 `yeoshin.co.kr` 직접 접속 → 사이트 내 검색으로 병원 페이지 진입.
- 이벤트 카드는 동적 로딩일 수 있어 Playwright 폴백.

#### 성예사 (`sungyesa`) — curl → Playwright 폴백
- **WebFetch 가 403 차단되는 경우 있음**. curl 로 직접 HTML 을 받아 파싱하거나 Playwright 폴백.
  ```bash
  curl -s -L -H "User-Agent: Mozilla/5.0" "https://sungyesa.com/hlist/{key}" | grep -oP '(전체\s*[\d.]+|참여자\s*\d+|의사친절\s*[\d.]+|수술점수\s*[\d.]+)'
  ```
- WebSearch `"{병원명}" site:sungyesa.com` 으로 URL 발견. URL 형태가 `/hlist/{key}` 또는 `/new/bbs/board.php?bo_table=hlist&wr_id={key}` 두 가지.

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
