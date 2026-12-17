# 바른핫딜 (barun-hotdeal)

오늘 뜬 쿠팡 핫딜과 실시간 이슈를 한 화면에서 보는 공개 페이지입니다.
아이폰 홈 화면에 추가해 앱처럼 쓰거나, 인스타그램·스레드·유튜브에 링크로 공유할 수 있습니다.

- 사이트: <https://jiyeongmun55-ship-it.github.io/barun-hotdeal/>
- 자동 갱신: GitHub Actions 가 매시 7분(한국시간 매시 07분)에 `data.json` 을 새로 만듭니다.

## 화면

- **핫딜** — 할인율·가격·로켓배송 여부로 골라 보기, 상품명 검색, 정렬
- **실시간 이슈** — 지금 많이 찾는 키워드와 관련 뉴스 제목
- **커뮤니티** — 생활·IT·경제 쪽 커뮤니티 인기글만 추림

## 내 쿠팡 파트너스 링크 넣는 법

`links.json` 의 `links` 안에 `"상품번호": "내 제휴 링크"` 형식으로 추가하면
그 상품의 **쿠팡에서 보기** 버튼이 내 링크로 바뀝니다. 상품번호는 `data.json` 의
`product_id` 와 같습니다.

```json
{
  "links": {
    "2310625403": "https://link.coupang.com/a/내링크",
    "9782699655": "https://link.coupang.com/a/내링크2"
  }
}
```

- `links.json` 에 없는 상품은 쿠팡 상품 페이지
  (`https://www.coupang.com/vp/products/{상품번호}`)로 연결됩니다. 이 경우 수수료는 발생하지 않습니다.
- 다른 사람의 제휴 링크(`link.coupang.com/...`)는 이 저장소에 넣지 마세요. 수수료가 그 사람에게 갑니다.
- 상품은 매일 바뀌므로, 자주 노출되는 상품 위주로 링크를 채워 두면 됩니다.

## 쿠팡 파트너스 고지

쿠팡 파트너스 활동의 일환으로 수수료를 받는 페이지이므로, 페이지 상단과 하단에 아래 문구를
항상 표시합니다. 이 문구를 지우지 마세요.

> 이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.

## 직접 갱신하기

```bash
python3 scripts/fetch_deals.py          # data.json 갱신 (내용이 같으면 그대로 둠)
python3 scripts/fetch_deals.py --force  # 강제로 다시 쓰기
python3 scripts/make_icons.py           # 아이콘 PNG 다시 만들기
```

## 파일

| 파일 | 설명 |
| --- | --- |
| `index.html` | 페이지 뼈대, 홈 화면 추가용 메타 태그 |
| `styles.css` | 모바일 우선 스타일 (라이트/다크) |
| `app.js` | 목록·필터·검색·정렬·공유 |
| `data.json` | 오늘의 핫딜·이슈·커뮤니티 (자동 생성) |
| `links.json` | 상품번호 → 내 쿠팡 파트너스 링크 |
| `scripts/fetch_deals.py` | 데이터 수집 스크립트 (파이썬 표준 라이브러리만 사용) |
| `icons/` | 홈 화면 아이콘 |
| `.github/workflows/update-deals.yml` | 매시간 자동 갱신 |

## 참고

- 상품명·가격·할인율은 쿠팡과 공개 핫딜 보드에 표시된 값이며, 결제 시점에 달라질 수 있습니다.
  페이지에도 "결제 화면에서 최종 금액을 확인해 주세요" 안내를 넣어 두었습니다.
- 이 저장소는 공개입니다. 커밋 기록에 개인 이메일 등 개인정보가 남지 않도록
  커밋 작성자는 `jiyeongmun55-ship-it <364055079+jiyeongmun55-ship-it@users.noreply.github.com>` 을 사용합니다.
