#!/usr/bin/env python3
"""손으로 고치는 links.json · toss.json 이 사이트에서 제대로 읽히는지 검사한다.

문제가 있으면 무엇을 고쳐야 하는지 한국어로 적고 실패(종료 코드 1)로 끝난다.
GitHub Actions(.github/workflows/check-json.yml)가 두 파일이 바뀔 때마다 돌린다.

사용법:  python3 scripts/check_json.py
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTTPS = re.compile(r"^https://", re.I)


def load(name, problems):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except ValueError as err:
        line = getattr(err, "lineno", "?")
        problems.append(
            "%s %s번째 줄 근처를 읽지 못했습니다 (%s). 빠진 쉼표(,)·따옴표(\")·괄호가 없는지 확인해 주세요. "
            "이대로면 이 파일의 내용이 사이트에 하나도 나오지 않습니다." % (name, line, err.msg)
        )
        return None


def price_ok(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value > 0
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    return bool(digits) and int(digits) > 0


def check_links(data, problems):
    if not isinstance(data, dict):
        problems.append("links.json 은 { } 로 감싼 모양이어야 합니다.")
        return
    links = data.get("links", {})
    if not isinstance(links, dict):
        problems.append('links.json 의 "links" 는 { "상품번호": "링크" } 모양이어야 합니다.')
    else:
        for key, value in links.items():
            if key.startswith("_"):
                continue
            if not isinstance(value, str) or not HTTPS.match(value):
                problems.append('links.json "links" 의 %s: 링크가 https:// 로 시작하지 않습니다.' % key)
    toss = data.get("toss", {})
    if not isinstance(toss, dict):
        problems.append('links.json 의 "toss" 는 { "상품번호": "링크" } 모양이어야 합니다.')
    else:
        for key, value in toss.items():
            if key.startswith("_"):
                continue
            if not isinstance(value, str) or not HTTPS.match(value):
                problems.append(
                    'links.json "toss" 의 %s: 링크가 https:// 로 시작하지 않아 토스 버튼이 나오지 않습니다.' % key
                )


def check_toss(data, problems):
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        problems.append('toss.json 에는 "items": [ ... ] 목록이 있어야 합니다.')
        return 0
    count = 0
    for index, item in enumerate(data["items"], 1):
        label = "toss.json %d번째 상품" % index
        if not isinstance(item, dict):
            problems.append("%s: { } 로 감싼 모양이 아닙니다." % label)
            continue
        title = str(item.get("title") or "").strip()
        if title:
            label += "(%s)" % title
        price_text = item.get("price_text")
        price_text = price_text.strip() if isinstance(price_text, str) else ""
        known_price = price_ok(item.get("price"))
        missing = []
        if not title:
            missing.append("title(상품 이름)")
        if not known_price and not price_text:
            missing.append("price(가격) 또는 price_text(가격 미확인 안내)")
        link = item.get("link")
        if not isinstance(link, str) or not HTTPS.match(link.strip()):
            missing.append("link(https:// 로 시작하는 쉐어링크)")
        if missing:
            problems.append("%s: %s 이(가) 없거나 잘못돼 화면에 나오지 않습니다." % (label, ", ".join(missing)))
            continue
        if not known_price and item.get("orig_price") not in (None, ""):
            problems.append("%s: 가격을 모르면 orig_price(정가)도 비워 주세요(할인율을 계산할 수 없습니다)." % label)
        for field, name in (("price_text", "price_text(가격 미확인 안내)"),
                            ("info", "info(별점·판매자 등)"),
                            ("note", "note(안내 문구)")):
            value = item.get(field)
            if value not in (None, "") and not isinstance(value, str):
                problems.append("%s: %s 는 글자로 적어 주세요." % (label, name))
        orig = item.get("orig_price")
        if orig not in (None, "") and not price_ok(orig):
            problems.append("%s: orig_price(정가)를 숫자로 적어 주세요." % label)
        checked = item.get("checked")
        if checked not in (None, "") and not re.match(r"^\d{4}-\d{1,2}-\d{1,2}", str(checked)):
            problems.append('%s: checked 는 "2026-12-18" 모양으로 적어 주세요.' % label)
        count += 1
    return count


def check_toss_pages(data, problems):
    pages = data.get("pages", []) if isinstance(data, dict) else []
    if not isinstance(pages, list):
        problems.append('toss.json 의 "pages" 는 [ ... ] 목록이어야 합니다.')
        return 0
    count = 0
    for index, page in enumerate(pages, 1):
        label = "toss.json pages %d번째" % index
        if not isinstance(page, dict):
            problems.append("%s: { } 로 감싼 모양이 아닙니다." % label)
            continue
        link = page.get("link")
        if not isinstance(link, str) or not HTTPS.match(link.strip()):
            problems.append("%s: link 가 https:// 로 시작하지 않아 버튼이 나오지 않습니다." % label)
            continue
        count += 1
    return count


def check_toss_top(data, problems):
    if not isinstance(data, dict):
        return
    disclosure = data.get("disclosure")
    if disclosure not in (None, "") and (not isinstance(disclosure, str) or not disclosure.strip()):
        problems.append("toss.json 의 disclosure(대가성 고지 문구)는 글자로 적어 주세요.")


def main():
    problems = []
    links = load("links.json", problems)
    if links is not None:
        check_links(links, problems)
    toss = load("toss.json", problems)
    if toss is not None:
        check_toss_top(toss, problems)
    shown = check_toss(toss, problems) if toss is not None else 0
    page_count = check_toss_pages(toss, problems) if toss is not None else 0

    if problems:
        print("고칠 곳이 %d군데 있습니다:" % len(problems))
        for problem in problems:
            print(" - " + problem)
        return 1
    print("links.json · toss.json 이상 없음 (토스 탭: 직접 넣은 상품 %d개, 페이지 버튼 %d개)" % (shown, page_count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
