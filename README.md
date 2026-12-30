# 청년마켓 GitHub Pages 정적 홍보 사이트

기존 PHP 소개 페이지의 한국어·베트남어·영어 문구, 청년마켓 색상·레이아웃·섹션 순서와 제공된 이미지를 보존한 정적 버전입니다. 리디자인이나 주문·관리자 앱 구현이 아닙니다. **PHP 서버, 관리자 API, 운영 키가 필요하지 않습니다.**

GitHub Pages에서 정적 사이트로 운영합니다. 한국어·베트남어·영어 페이지에 동일한 청년마켓 고객 문의 폼이 표시됩니다.

## 1. 설치 없이 빌드·테스트·미리보기

Python 3.12 이상과 표준 라이브러리만 사용합니다. npm/pip/PHP 설치는 없습니다. 프로젝트 루트에서:

```bash
python3 -m unittest discover -s tests -v
python3 build.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

브라우저에서 `http://127.0.0.1:8000/`, `/ko/`, `/vi/`, `/en/`를 확인합니다. 서버 종료는 Ctrl+C입니다. Python 실행명이 `python`인 환경에서는 `python3` 대신 `python`을 사용합니다.

- `dist/index.html`은 한국어 본문이 있는 실제 페이지입니다. JS 리다이렉트가 아닙니다.
- 모든 본문·언어 전환·지점 주소 지도 링크는 JS를 꺼도 제공됩니다.
- JS를 켜면 모바일 메뉴, 지점명·주소 검색(대소문자/베트남어 발음부호 무시), 선택 지점 지도 갱신이 동작합니다.
- `build.py`의 기본 미리보기는 프로젝트의 `source/`를 읽습니다. YD 콘텐츠를 가져오는 옵션은 `--sync-yd`입니다. 원본 PHP 폴더와 importer는 빌드에 필요 없습니다.
- `dist/`는 매 빌드마다 새로 생성합니다. 직접 고치지 말고 `source/`를 수정하세요. 기본 출력 경로는 `dist`, 테스트용 출력은 `.test-output/` 하위만 허용합니다. 소스/프로젝트 루트 덮어쓰기는 거부합니다.
- 디자인 유지를 위해 원본과 동일한 Bootstrap **5.3.0**, Bootstrap Icons **1.10.5**, Noto Sans KR 외부 스타일을 사용합니다. 이 CDN/폰트는 브라우저 런타임 의존성이며 빌드 네트워크 의존성이 아닙니다. 배너는 여러 장이면 5초마다 한 장씩 이동하며, 이전·다음·일시정지 버튼과 모바일 스와이프를 지원합니다. JavaScript 없이도 배너와 상품을 가로로 넘겨 볼 수 있습니다.
- QR은 원본 외부 QR의 검증된 PNG를 로컬에 보관하므로 별도 QR 서비스 요청이 없습니다. 지도는 외부 Google Maps 주소 검색입니다.

## 2. 편집하는 소스

```text
build.py                      # stdlib builder, validation, escaping, SEO
source/template.html          # PHP 없는 공용 HTML 템플릿
source/locales/{ko,vi,en}.json # 원본의 언어별 54개 문구, 원문 보존
source/ui.json                # 추가된 준비 중·지도·검색 UI 번역
source/settings.json          # 문의·앱 링크 설정(공개 정보만)
source/content.json           # 운영자가 승인한 공개 콘텐츠
source/content.schema.json    # 허용된 콘텐츠 필드/자료형
source/assets/original.css    # 원본 스타일 그대로
source/assets/site.css        # 최소 접근성/반응형/가로 스크롤 보완
source/assets/site.js         # 서버 요청 없는 점진적 UI 향상
source/assets/app-qr.png      # 원본 앱 URL을 가리키는 로컬 QR
source/uploads/               # 원본 22개 이미지, 경로/바이트 보존
.github/workflows/pages.yml   # GitHub Pages 배포 워크플로
 tests/                       # 실제 unittest + 선택적 Node DOM 이벤트 검사
 evidence/                    # 원본 이미지 SHA-256 검증 자료
```

`tools/import_design.py`는 제공된 읽기 전용 PHP 자료에서 **문자열·CSS·허용된 이미지**만 일회성으로 추출한 이관 도구입니다. PHP 코드를 실행하거나 복사하지 않습니다. 일반 빌드·배포에서 실행하지 마세요.

## 3. 콘텐츠 JSON 수정

로컬 미리보기에는 `source/content.json`을 사용합니다. GitHub Actions에서 YD 연동을 설정하면 배너·신상품·공지의 공개 정보가 배포 시 반영됩니다.

`stores`의 한 지점은 원본 PHP가 제공한 fallback **청년마켓 7군 스카이가든점**, 주소, `0332210975`, `7:00 - 24:00`만 재사용했습니다. 이 정보의 최신성은 운영자가 확인해야 합니다. 지도에 원본 기본 위경도를 넣지 않고 주소 검색을 사용하며, 검색 결과가 정확한 방문 위치라는 보장은 하지 않습니다.

`source/content.json`의 구조를 유지하고 승인된 공개 데이터만 추가하세요. 저장 후 테스트·빌드를 다시 실행하면 HTML에 직접 반영됩니다. 리뷰와 로컬 미리보기용 콘텐츠는 이 파일로 관리합니다.

| 배열 | 필수 필드 | 선택 필드 |
|---|---|---|
| `banners` | `image`, `alt` | `link` |
| `new_products` | `name` | `category`, `image`, `price` |
| `promotions` | `title` | `body`, `date`, `link` |
| `reviews` | `author`, `body` | `rating` |
| `stores` | `name`, `address` | `phone`, `hours`, `image` |

- 문구는 공용 문자열 또는 `{"ko": "한국어 원문", "vi": "베트남어 번역", "en": "영어 번역"}` 형태의 **3언어 모두 있는 객체**입니다. 번역을 자동 창작하지 않습니다.
- `price`는 실제 입력된 0 이상의 정수만 VND로 표시합니다. 생략하면 가격을 표시하지 않습니다. `rating`은 실제 입력된 1–5 정수이며 생략하면 별점을 표시하지 않습니다.
- `date`는 실제 날짜의 `YYYY-MM-DD` 형식입니다. 없는 날짜/평점/가격을 기본값으로 만들지 않습니다.
- `image`는 `uploads/...png` 같은 존재하는 프로젝트 상대 경로 또는 HTTPS 이미지 URL입니다. 앞 `/`, `../`, `data:`, `javascript:`는 금지됩니다. 상품 이미지가 없으면 이미지 태그를 생성하지 않습니다. 지점 이미지를 생략하면 원본 기본 지점 이미지를 사용합니다.
- `link`는 HTTPS URL만 허용합니다. 프로모션·리뷰는 원본처럼 최대 5개를 표시합니다. 나머지 레코드도 빌드 시 검증합니다.
- 알려지지 않은 필드, 누락된 필수값, 잘못된 자료형·URL·로컬 이미지 경로는 빌드 실패로 알립니다. JSON 문자열은 HTML/속성에서 escape되어 코드가 아니라 글자로 표시됩니다.
- 모든 자료는 공개된다고 가정하세요. API 키·비밀번호·개인정보·내부 응답·백업은 소스에도 넣지 마세요. 배포 산출물에는 HTML/CSS/JS/허용 이미지/robots/sitemap/.nojekyll만 포함되며 PHP·설정 JSON·테스트·문서·백업은 제외됩니다.

## 4. 구글폼 연결

문의 양식은 `source/settings.json`의 `contact_form_url`로 관리합니다. 현재 청년마켓 Google Forms가 홈페이지 문의 섹션에 표시되며, 응답은 Google Forms 편집 화면의 **응답** 탭에서 확인할 수 있습니다. 주소가 비어 있으면 문의 양식 준비 중 메시지가 표시됩니다.

양식을 교체할 때는 게시된 HTTPS `docs.google.com/forms/.../viewform` 응답자 주소를 넣고 테스트·빌드하세요. 이 주소는 사이트에 양식으로 삽입되며, 새 탭에서 여는 링크도 함께 표시됩니다. `forms.gle` 단축 주소를 넣으면 새 탭 링크가 표시됩니다. 응답 권한과 알림은 Google Forms에서 관리합니다.

## 5. 앱 주소와 QR

- `app_url`: 원본 QR의 근거가 있는 `https://youthmarket.vn` 그대로입니다. 현재 유효성/최종 도착지와 앱 다운로드 역할은 **운영자 확인 필요**입니다. 기존 만료 도메인을 사이트 canonical로 쓰지 않습니다.
- `qr_target_url`: 현재 QR에 인코딩된 실제 주소를 기록합니다. `app_url`과 다르면 잘못된 QR을 보여주지 않도록 QR 이미지는 숨깁니다.
- 앱 주소 변경 시 `source/assets/app-qr.png`를 실제 새 주소의 QR로 교체하고, 실제 QR 내용과 확인된 `qr_target_url`을 일치시키세요. URL 문자열만 바꿔도 PNG 내부 QR이 자동으로 바뀌지는 않습니다.
- `app_store_url`, `play_store_url`은 제공되지 않아 빈값이며 해당 버튼도 없습니다. 운영자가 승인한 실제 HTTPS 스토어 URL이 생겼을 때만 각각 설정하세요.

## 6. 배포 URL과 검색 메타데이터

로컬 기본 `python3 build.py`는 **preview 모드**입니다. 잘못된 absolute 도메인을 만들지 않도록 canonical/og:url/절대 og:image는 생략하고, 상대 hreflang과 JSON-LD를 제공하며 `noindex, nofollow`, 빈 sitemap, robots의 `Disallow: /`를 생성합니다. 공개 배포 전에 URL을 꼭 지정하세요.

GitHub 프로젝트 Pages의 최종 URL을 확인한 뒤:

```bash
python3 build.py --site-url 'https://OWNER.github.io/REPOSITORY'
```

승인된 커스텀 도메인이 이미 설정된 경우:

```bash
python3 build.py --site-url 'https://YOUR-APPROVED-DOMAIN'
```

위 OWNER/REPOSITORY/도메인은 설명용 자리표시자이므로 실제 확인된 값으로 바꿉니다. `--site-url`은 **프로젝트 접두 경로를 포함한 전체 HTTPS base URL**입니다. 끝 슬래시는 있어도 됩니다. 쿼리/fragment는 허용하지 않습니다. 이를 기준으로 canonical, 3언어 hreflang + x-default, OG/Twitter 이미지, JSON-LD, robots의 sitemap 링크, 3언어 sitemap을 생성합니다. 본문 asset/언어 링크는 계속 상대 경로라 도메인 루트·GitHub 프로젝트 경로 둘 다 지원합니다. 루트 한국어 별칭 canonical은 `/ko/`로 모읍니다.

CNAME 파일은 생성하지 않습니다. 이번 작업은 도메인 변경 승인이 아니며 기존 DNS·운영 호스팅·인증을 건드리지 않습니다.

## 7. GitHub Pages 업로드 실제 단계 — 승인 후 사용자가 수행

GitHub Pages의 기본 프로젝트 주소로 배포할 때는 아래 순서를 사용하세요.

1. 본인 계정의 새 GitHub 저장소를 준비하고 공개할 이미지·문구 권리를 확인합니다. 업로드/인증/공개 여부를 승인합니다.
2. 저장소 파일 업로드 화면 또는 평소 사용하는 Git 도구로 **`source/`, `build.py`, `tests/`, `.github/workflows/pages.yml`, README 등 프로젝트 소스**를 `main`에 올립니다. 숨김 `.github` 디렉터리도 포함해야 합니다. `.test-output/`, `__pycache__/`, 기존 PHP/설정/운영키/백업은 올리지 않습니다. 빌드 산출물 `dist/`를 소스 저장소에 올릴 필요는 없습니다.
3. 저장소 **Settings → Pages → Build and deployment → Source: GitHub Actions**를 선택합니다. 인증/Pages 권한이 없으면 소유자에게 요청하세요. 커스텀 도메인·DNS는 별도 승인 없이는 설정하지 않습니다.
4. Actions 탭의 **Deploy static Youth Market site to Pages**를 열고 `Run workflow`를 실행합니다. 또는 승인된 main 업데이트로 실행합니다.
5. 워크플로는 checkout → Python 준비 → configure-pages → unittest → 정적 build → **dist만** upload-pages-artifact → deploy-pages 순서입니다. `configure-pages@v5`의 `outputs.base_url`을 `--site-url`로 전달하므로 `/REPOSITORY` 접두 경로를 잃지 않습니다. environment는 `github-pages`입니다.
6. 실행된 workflow의 테스트·빌드·배포 성공을 확인하고 환경의 `page_url`로 접속합니다. `/<프로젝트>/`, `/ko/`, `/vi/`, `/en/`, 이미지, 삽입된 문의 양식, 지도 링크와 모바일 메뉴를 확인합니다. `/robots.txt`, `/sitemap.xml`이 실제 Pages base URL을 가리키는지도 확인합니다.
7. 문의 폼이나 앱 링크를 수정할 때는 설정 JSON을 편집하고 `main`에 반영합니다. YD 콘텐츠는 8절의 워크플로로 갱신합니다.

## 8. YD 콘텐츠 자동 갱신

기본 배포는 `server.youthmarketvn.com`에서 스카이가든점 배너와 프로모션을 조회합니다. 신상품은 스카이가든점 고객용 상품 API에서 공개 상태와 NEW 표시를 확인합니다. 여러 카테고리의 중복 상품을 제거하고, 등록일이 최근인 30개까지 홈페이지에 표시합니다. 지점 목록은 YD에서 공개 중인 청년마켓 오프라인 매장을 조회해 갱신합니다. 테스트 매장과 온라인 전용 매장은 지점 목록에서 제외합니다.

별도의 통합 콘텐츠 API를 사용하려면 저장소 **Settings → Secrets and variables → Actions**에서 `YD_CONTENT_API_URL` 변수와 `YD_CONTENT_API_KEY` 시크릿을 함께 설정하세요.

배포 워크플로는 베트남 시간 00:17, 06:17, 12:17, 18:17에 실행됩니다. 바로 갱신하려면 **Actions → Deploy static Youth Market site to Pages → Run workflow**에서 `main`을 선택하세요.

배너·신상품·프로모션 목록을 검증한 뒤 HTML을 빌드합니다. 인증 실패, 응답 오류 또는 데이터 원본 오류가 발생하면 그 실행의 배포를 중단합니다.

## 9. 검증 범위·증거·남은 입력

`evidence/source-assets.json`에서 원본 이미지 22개의 SHA-256과 이관 근거를 확인할 수 있습니다.

unittest는 root/project 경로 상대 링크·3언어·원문·이미지 해시·콘텐츠 누락/입력 스키마·escape·문의 비접수·허용 URL·출력 파일 whitelist·offline build·SEO를 검사합니다. Node가 있으면 추가 DOM 이벤트 adapter에서 메뉴/검색/지도 선택/빈 목록을 실행하고, Node가 없으면 그 선택 검사만 skip합니다. Node 테스트는 실제 브라우저 시각 검증을 대체하지 않습니다.

남은 입력/확인:

- 승인된 구글폼 주소와 폼 권한·개인정보 안내·알림 설정
- 실제 App Store / Google Play 주소 및 원본 앱 URL의 현재 유효성
- 관리자 실데이터를 대신할 승인된 상품·배너·프로모션·리뷰 JSON과 최신 지점정보
- 최종 GitHub 소유자/저장소·공개 범위·Pages URL·배포 권한·인증
- 실제 배포 후 브라우저·외부 CDN/지도·검색 색인 검증

브라우저에는 정적 홈페이지와 공개 이미지가 전달됩니다. YD API 키는 배포 워크플로에서만 사용합니다.
