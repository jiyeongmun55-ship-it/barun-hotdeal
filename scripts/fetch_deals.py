#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바른핫딜 데이터 수집 스크립트.

공개 핫딜 보드(https://gokuroku720818.github.io/quiz-hotdeal/)의 화면에 표시된
상품명·할인율·가격·카테고리와 실시간 이슈 키워드, 커뮤니티 게시글 제목만 읽어
data.json 으로 저장한다.

원칙
- 저 쪽 페이지의 제휴(link.coupang.com) 링크는 절대 가져오지 않는다.
  상품 링크는 쿠팡 상품 페이지(https://www.coupang.com/vp/products/{상품번호})로
  만들고, 대표님 본인 제휴 링크는 links.json 에서 덮어쓴다.
- 저 쪽 페이지의 분석 문장(긴 설명문)은 옮기지 않는다. 상품명·가격·할인율 같은
  사실 정보와 카테고리만 사용한다.
- fetch/parse 실패 시 기존 data.json 을 덮어쓰지 않고 종료코드 1로 끝난다.
"""
from __future__ import annotations

import argparse
import hashlib
import html as htmllib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

SOURCE_URL = "https://gokuroku720818.github.io/quiz-hotdeal/"
KST = timezone(timedelta(hours=9))
DISCLOSURE = (
    "이 페이지는 쿠팡 파트너스 활동의 일환으로, "
    "이에 따른 일정액의 수수료를 제공받습니다."
)

# 공개 페이지에 올려도 무리가 없는 주제만 남긴다(생활·IT·경제 등).
SAFE_CATEGORIES = {"경제", "IT", "생활", "과학", "테크", "AI"}


# ---------------------------------------------------------------- parsing ---
def _clean(fragment: str) -> str:
    if not fragment:
        return ""
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = htmllib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _grab(pattern: str, source: str, flags=re.S) -> str:
    match = re.search(pattern, source, flags)
    return match.group(1) if match else ""


def _region(doc: str, name: str) -> str:
    match = re.search(
        r"<!-- GEN:%s:START -->(.*?)<!-- GEN:%s:END -->" % (name, name), doc, re.S
    )
    return match.group(1) if match else ""


def _num(text: str):
    digits = re.sub(r"[^\d.]", "", text or "")
    try:
        return float(digits) if "." in digits else int(digits)
    except (TypeError, ValueError):
        return None


def fetch_source(url: str = SOURCE_URL, timeout: int = 20) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; barun-hotdeal/1.0)",
            "Accept-Language": "ko-KR,ko;q=0.9",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


# 상품명에 따라 우리 쪽에서 붙이는 분류(원본 표기는 상품마다 달라 믿기 어렵다).
# 위에서부터 먼저 맞는 규칙을 쓴다.
CATEGORY_RULES = [
    ("가전·디지털", ["청소기", "다리미", "건전지", "충전", "케이블", "이어폰", "스피커",
                    "모니터", "키보드", "마우스", "조명", "가습기", "선풍기", "밥솥",
                    "에어프라이어", "블렌더", "냉장고", "공기청정"]),
    ("뷰티·패션", ["크림", "세럼", "로션", "스킨", "필링", "마스크", "각질패드", "향수",
                  "샴푸", "바디", "양말", "티셔츠", "의류", "신발", "가방"]),
    ("식품·음료", ["계란", "김치", "콤부차", "아메리카노", "커피", "육수", "멸치", "생수",
                  "음료", "주스", "과자", "라면", "간식", "쌀", "고기", "해산물", "디저트",
                  "빵", "유제품", "우유", "녹차", "홍차", "과일", "채소", "정육"]),
    ("생활·주방", ["세제", "유연제", "유연시트", "세탁", "표백", "물티슈", "휴지", "행주",
                  "수세미", "용기", "프라이팬", "냄비", "식기", "커튼", "소파패드", "매트",
                  "베개", "이불", "수납", "정리", "행거", "방향제", "디퓨저", "타월", "수건", "주방",
                  "키친", "홈/키친"]),
    ("계절·방한", ["핫팩", "발난로", "난로", "넥워머", "바라클라바", "기모", "방한", "겨울",
                  "장갑", "전기요", "온수매트", "크리스마스", "트리 "]),
]


def classify(title: str) -> str:
    """상품명 키워드로 분류를 정한다. 어느 규칙에도 없으면 '생활·주방'."""
    text = (title or "").lower()
    for name, words in CATEGORY_RULES:
        for word in words:
            if word.lower() in text:
                return name
    return "생활·주방"


def parse_deals(region: str):
    deals = []
    pattern = re.compile(
        r'<article class="card" data-tags="([^"]*)" data-deal-id="([^"]+)"(.*?)</article>',
        re.S,
    )
    for tags, deal_id, body in pattern.findall(region):
        title = _clean(_grab(r'class="q-title">(.*?)</div>', body))
        if not title:
            continue
        category = classify(title)
        discount = _clean(_grab(r'class="deal-discount">(.*?)</span>', body))
        price_label = _clean(_grab(r'class="deal-price-label">(.*?)</span>', body))
        price = _clean(_grab(r'class="deal-price">(.*?)</span>', body))
        orig_price = _clean(_grab(r'class="deal-origin">(.*?)</span>', body))
        hint = _clean(_grab(r'class="q-hint">(.*?)</div>', body))
        gauge_src = _clean(_grab(r'class="gauge-src">(.*?)</div>', body))
        ship_note = _clean(_grab(r'class="ship-note">(.*?)</div>', body))

        product_id = deal_id.rsplit("-", 1)[-1] if deal_id else ""
        if not product_id.isdigit():
            number = _grab(r"상품번호\s*(\d{6,})", hint + " " + gauge_src)
            product_id = number or re.sub(r"[^\d]", "", deal_id)
        if not product_id:
            continue

        tags_list = [t for t in tags.split() if t]
        rocket = ("rocket" in tags_list) or ("로켓배송" in ship_note)
        unit = ""
        for label in re.findall(r'class="deal-price-label">(.*?)</span>', body, re.S):
            cleaned = _clean(label)
            if "당" in cleaned:
                unit = cleaned
                break

        deals.append(
            {
                "product_id": product_id,
                "title": title,
                "category": category,
                "unit": unit,
                "discount": discount or "",
                "discount_num": _num(discount) or 0,
                "price_label": price_label or "판매가",
                "price": price,
                "price_num": _num(price) or 0,
                "orig_price": orig_price,
                "orig_num": _num(orig_price) or 0,
                "rocket": bool(rocket),
            }
        )

    seen, unique = set(), []
    for deal in deals:
        if deal["product_id"] in seen:
            continue
        seen.add(deal["product_id"])
        unique.append(deal)
    return unique


def parse_trends(region: str):
    trends = []
    pattern = re.compile(r'<article class="trend-card" data-set="keywords"(.*?)</article>', re.S)
    for body in pattern.findall(region):
        keyword = _clean(_grab(r'class="trend-keyword"[^>]*>(.*?)</a>', body))
        if not keyword:
            continue
        rank = _num(_grab(r'class="trend-rank[^"]*">(.*?)</span>', body))
        category = _clean(_grab(r'class="trend-cat">(.*?)</span>', body)) or "기타"
        news_url = htmllib.unescape(_grab(r'class="trend-news" href="([^"]+)"', body))
        news_source = _clean(_grab(r'class="trend-news-src">(.*?)</span>', body))
        news_title = _clean(_grab(r'class="trend-news"[^>]*>(.*?)</a>', body))
        news_title = news_title.replace(news_source, "", 1).strip()
        trends.append(
            {
                "rank": int(rank) if rank else len(trends) + 1,
                "keyword": keyword,
                "category": category,
                "link": "https://search.naver.com/search.naver?query="
                + urllib.parse.quote(keyword),
                "news_title": news_title,
                "news_source": news_source.strip("[]"),
                "news_url": news_url,
            }
        )
    return trends


def parse_community(region: str):
    items = []
    pattern = re.compile(r'<article class="trend-card" data-set="community"(.*?)</article>', re.S)
    for body in pattern.findall(region):
        title = _clean(_grab(r'class="trend-keyword"[^>]*>(.*?)</a>', body))
        if not title:
            continue
        category = _clean(_grab(r'class="trend-cat">(.*?)</span>', body)) or "기타"
        if category not in SAFE_CATEGORIES:
            continue  # 공개 페이지에는 생활·IT·경제 등 안전한 주제만 노출
        rank = _num(_grab(r'class="trend-rank[^"]*">(.*?)</span>', body))
        items.append(
            {
                "rank": int(rank) if rank else len(items) + 1,
                "title": title,
                "category": category,
                "source": _clean(_grab(r'class="comm-src-chip[^"]*">(.*?)</span>', body)),
                "url": htmllib.unescape(_grab(r'class="trend-keyword" href="([^"]+)"', body)),
            }
        )
    return items


def parse_page(doc: str):
    deal_region = _region(doc, "DEALS_LIST") or doc
    trend_region = _region(doc, "TRENDS_LIST")
    deals = parse_deals(deal_region)
    trends = parse_trends(trend_region)
    community = parse_community(trend_region)
    if not deals:
        raise ValueError("상품 목록을 읽지 못했습니다")
    return deals, trends, community


# ---------------------------------------------------------- price history ---
# 상품별 가격 기록. 가격이 바뀔 때만 한 줄씩 쌓는다(같은 가격이면 그대로).
STALE_HOURS = 12      # 원본 내용이 이 시간 넘게 그대로면 실패로 알린다
MIN_DEALS = 5         # 상품이 이보다 적으면 원본 구조가 바뀐 것으로 본다

LOW_WINDOW_DAYS = 30   # "최근 N일 최저가"의 최대 기간
LOW_MIN_DAYS = 3       # 기록이 이 기간보다 짧으면 최저가로 표시하지 않는다
KEEP_DAYS = 60         # 목록에서 사라진 상품은 이 기간이 지나면 기록을 지운다


def load_history(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        products = data.get("products") if isinstance(data, dict) else None
        return {"version": 1, "products": products if isinstance(products, dict) else {}}
    except (OSError, ValueError):
        return {"version": 1, "products": {}}


def _parse_time(text: str):
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def update_history(history: dict, deals, now: datetime) -> None:
    """이번에 본 가격을 기록에 더하고, 오래된 기록을 정리한다."""
    products = history.setdefault("products", {})
    stamp = now.isoformat(timespec="seconds")
    current = set()
    for deal in deals:
        price = deal.get("price_num") or 0
        if price <= 0:
            continue
        pid = deal["product_id"]
        current.add(pid)
        entry = products.setdefault(pid, {"title": deal["title"], "points": []})
        entry["title"] = deal["title"]
        points = entry.setdefault("points", [])
        if not points or points[-1][1] != price:
            points.append([stamp, price])

    window_start = now - timedelta(days=LOW_WINDOW_DAYS)
    for pid in list(products):
        points = products[pid].get("points") or []
        # 기간 밖의 기록은 지우되, 기간 시작 시점의 가격을 알 수 있게 마지막 한 줄은 남긴다.
        inside = [p for p in points if (_parse_time(p[0]) or now) >= window_start]
        before = [p for p in points if (_parse_time(p[0]) or now) < window_start]
        products[pid]["points"] = before[-1:] + inside
        last = _parse_time(points[-1][0]) if points else None
        if pid not in current and (last is None or now - last > timedelta(days=KEEP_DAYS)):
            del products[pid]


def mark_lowest(deals, history: dict, now: datetime) -> None:
    """지금 가격이 기록된 기간 안에서 가장 낮으면 is_low 를 켠다.

    - 기록이 LOW_MIN_DAYS 일보다 짧으면 표시하지 않는다.
    - 기간 안에 더 비싼 가격이 한 번은 있어야 한다(가격이 그대로면 '최저가'라 하지 않는다).
    """
    products = history.get("products", {})
    window_start = now - timedelta(days=LOW_WINDOW_DAYS)
    for deal in deals:
        deal["is_low"] = False
        deal["low_days"] = 0
        price = deal.get("price_num") or 0
        points = (products.get(deal["product_id"]) or {}).get("points") or []
        if price <= 0 or not points:
            continue
        first = _parse_time(points[0][0]) or now
        days = min(LOW_WINDOW_DAYS, int((now - max(first, window_start)).total_seconds() // 86400))
        prices = [p[1] for p in points]
        deal["low_days"] = days
        deal["low_price_num"] = min(prices)
        deal["is_low"] = (
            days >= LOW_MIN_DAYS and price <= min(prices) and max(prices) > price
        )


# ------------------------------------------------------------------ build ---
def sanity_problem(deals) -> str:
    """수집 결과가 이상하면 이유를, 괜찮으면 빈 문자열을 돌려준다."""
    if len(deals) < MIN_DEALS:
        return "상품이 %d건뿐입니다(최소 %d건)" % (len(deals), MIN_DEALS)
    no_price = sum(1 for deal in deals if not deal.get("price_num"))
    if no_price * 2 > len(deals):
        return "상품 %d건 중 %d건의 가격을 읽지 못했습니다" % (len(deals), no_price)
    no_id = sum(1 for deal in deals if not deal.get("product_id"))
    if no_id:
        return "상품번호가 없는 상품이 %d건 있습니다" % no_id
    return ""


def digest_of(deals, trends, community) -> str:
    payload = {
        "deals": [[d["product_id"], d["title"], d["price"], d["discount"],
                   d.get("is_low", False), d.get("low_days", 0)] for d in deals],
        "trends": [[t["rank"], t["keyword"]] for t in trends],
        "community": [[c["rank"], c["title"]] for c in community],
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_links(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        links = data.get("links", data) if isinstance(data, dict) else {}
        return {str(k): str(v) for k, v in links.items() if v} if isinstance(links, dict) else {}
    except (OSError, ValueError):
        return {}


def build_payload(deals, trends, community, links):
    now = datetime.now(KST)
    for deal in deals:
        override = links.get(deal["product_id"])
        deal["coupang_url"] = override or (
            "https://www.coupang.com/vp/products/%s" % deal["product_id"]
        )
        deal["own_link"] = bool(override)
    return {
        "version": 1,
        "updated_at": now.isoformat(timespec="seconds"),
        "updated_label": now.strftime("%m월 %d일 %H:%M"),
        "disclosure": DISCLOSURE,
        "deals": deals,
        "categories": sorted({d["category"] for d in deals}),
        "trends": trends,
        "community": community,
        "counts": {
            "deals": len(deals),
            "trends": len(trends),
            "community": len(community),
        },
    }


def write_json(path: str, data, indent=1) -> None:
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=indent)
        handle.write("\n")
    os.replace(temp, path)


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    parser = argparse.ArgumentParser(description="바른핫딜 data.json 갱신")
    parser.add_argument("--out", default=os.path.join(root, "data.json"))
    parser.add_argument("--links", default=os.path.join(root, "links.json"))
    parser.add_argument("--history", default=os.path.join(root, "price_history.json"))
    parser.add_argument("--source", default=SOURCE_URL)
    parser.add_argument(
        "--force", action="store_true", help="내용이 같아도 파일을 다시 쓴다"
    )
    args = parser.parse_args()

    try:
        doc = fetch_source(args.source)
        deals, trends, community = parse_page(doc)
    except Exception as exc:  # noqa: BLE001 - 실패하면 기존 파일을 지킨다
        print("수집 실패: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1

    problem = sanity_problem(deals)
    if problem:
        # 파일을 쓰지 않고 실패로 끝낸다 → GitHub Actions 가 실패로 표시하고 메일을 보낸다
        print("수집 이상: %s. 원본 페이지 구조가 바뀌었는지 확인해 주세요." % problem, file=sys.stderr)
        return 1

    now = datetime.now(KST)
    history = load_history(args.history)
    update_history(history, deals, now)
    mark_lowest(deals, history, now)
    write_json(args.history, history, indent=None)

    links = load_links(args.links)
    payload = build_payload(deals, trends, community, links)
    digest = digest_of(deals, trends, community)

    previous_digest = None
    previous_updated = None
    try:
        with open(args.out, encoding="utf-8") as handle:
            previous = json.load(handle)
        previous_digest = previous.get("digest")
        previous_updated = _parse_time(previous.get("updated_at") or "")
    except (OSError, ValueError):
        pass

    if previous_digest == digest and not args.force:
        print("변경 없음 (%d건, 링크 %d개)" % (len(deals), len(links)))
        if (previous_updated and previous_updated.tzinfo
                and now - previous_updated > timedelta(hours=STALE_HOURS)):
            hours = int((now - previous_updated).total_seconds() // 3600)
            print(
                "원본 내용이 %d시간째 그대로입니다. 원본 페이지 갱신이 멈췄는지 확인해 주세요." % hours,
                file=sys.stderr,
            )
            return 1
        return 0

    payload["digest"] = digest
    write_json(args.out, payload)
    print(
        "갱신 완료: 핫딜 %d건 · 최저가 %d건 · 이슈 %d건 · 커뮤니티 %d건 · 내 링크 %d개"
        % (len(deals), sum(1 for d in deals if d.get("is_low")), len(trends),
           len(community), len(links))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
