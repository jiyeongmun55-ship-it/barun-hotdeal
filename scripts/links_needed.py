#!/usr/bin/env python3
"""내 쿠팡 파트너스 링크가 아직 없는 상품을, 먼저 채우면 좋은 순서로 보여 준다.

순서
  1. 지금 사이트에 나오는 상품만 고른다. (목록에서 빠진 상품은 링크를 넣어도 눌러 줄 사람이 없다)
  2. 오래 나온 상품이 먼저다. 나온 날수는 data.json 의 커밋 기록에서 세고, 커밋 기록을 읽을 수
     없으면 price_history.json 에 처음 기록된 날부터 센다.
  3. 날수가 같으면 할인율이 높은 상품이 먼저다. (사이트의 기본 정렬과 같아 화면 위쪽에 나온다)

하루는 아침 6시에 바뀌는 것으로 센다. 원본 목록이 매일 아침에 통째로 바뀌기 때문이다.

사용법
  python3 scripts/links_needed.py              위에서 10개
  python3 scripts/links_needed.py --top 0      전부
  python3 scripts/links_needed.py --form       add_links.py 에 넣을 빈 양식으로 출력

외부 라이브러리 없이 파이썬 3.8 이상에서 돈다. 파일을 고치지 않는다.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
DAY_STARTS_AT = 6   # 시
WINDOW_DAYS = 14    # 커밋 기록을 거슬러 보는 기간


def read_json(root, name):
    with open(os.path.join(root, name), encoding="utf-8") as handle:
        return json.load(handle)


def list_day(stamp):
    """이 시각의 상품 목록이 속한 날짜."""
    try:
        when = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=KST)
    return (when.astimezone(KST) - timedelta(hours=DAY_STARTS_AT)).date()


def _git(root, *args):
    return subprocess.run(
        ("git", "-C", root) + args, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ).stdout.decode("utf-8")


def days_from_git(root):
    """data.json 의 지난 커밋에서 상품번호 → 나온 날짜들을 모은다. 못 읽으면 빈 dict."""
    try:
        commits = _git(root, "log", "--since=%d days ago" % WINDOW_DAYS, "--format=%H",
                       "--", "data.json").split()
    except (OSError, subprocess.CalledProcessError):
        return {}
    days = {}
    for commit in commits:
        try:
            data = json.loads(_git(root, "show", commit + ":data.json"))
            day = list_day(data.get("updated_at"))
            ids = [str(deal["product_id"]) for deal in data.get("deals", [])]
        except (OSError, subprocess.CalledProcessError, ValueError, KeyError):
            continue
        if day:
            for pid in ids:
                days.setdefault(pid, set()).add(day)
    return days


def count_days(pid, today, git_days, history):
    seen = set(git_days.get(pid, ()))
    if seen:
        seen.add(today)
        return len(seen)
    points = (history.get(pid) or {}).get("points") or []
    first = list_day(points[0][0]) if points else None
    return max(1, (today - first).days + 1) if first else 1


def rank(data, links, history, git_days):
    """내 링크가 없는 지금 상품을 우선순위대로 돌려준다."""
    today = list_day(data.get("updated_at")) or list_day(datetime.now(KST).isoformat())
    rows = []
    for deal in data.get("deals", []):
        pid = str(deal["product_id"])
        if links.get(pid):
            continue
        rows.append({
            "product_id": pid,
            "title": deal.get("title") or "",
            "price": deal.get("price") or "",
            "discount": deal.get("discount") or "",
            "discount_num": deal.get("discount_num") or 0,
            "days": count_days(pid, today, git_days, history),
            "url": "https://www.coupang.com/vp/products/" + pid,
        })
    rows.sort(key=lambda row: (-row["days"], -row["discount_num"]))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="내 쿠팡 링크가 없는 상품을 우선순위대로 보여 준다")
    parser.add_argument("--top", type=int, default=10, help="몇 개까지 볼지 (0 이면 전부, 기본 10)")
    parser.add_argument("--form", action="store_true", help="add_links.py 에 넣을 빈 양식으로 출력")
    parser.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        data = read_json(args.root, "data.json")
        links = read_json(args.root, "links.json").get("links") or {}
    except (OSError, ValueError, AttributeError) as err:
        print("data.json 이나 links.json 을 읽지 못했습니다: %s" % err, file=sys.stderr)
        print("python3 scripts/check_json.py 로 links.json 을 먼저 확인해 주세요.", file=sys.stderr)
        return 1
    try:
        history = read_json(args.root, "price_history.json").get("products") or {}
    except (OSError, ValueError, AttributeError):
        history = {}

    rows = rank(data, links, history, days_from_git(args.root))
    total = len(data.get("deals", []))
    shown = rows[:args.top] if args.top > 0 else rows

    prefix = "# " if args.form else ""
    print("%s%s 기준 상품 %d개 중 내 링크가 없는 상품 %d개" % (
        prefix, data.get("updated_label") or "?", total, len(rows)))
    if args.form:
        print("# 각 상품번호 뒤에 한 칸 띄고 내 파트너스 링크를 붙여 넣으세요. 비워 둔 줄은 건너뜁니다.")
    for index, row in enumerate(shown, 1):
        detail = "%s · %s 할인 · %d일째" % (row["price"], row["discount"] or "0%", row["days"])
        if args.form:
            print("\n# %d. %s (%s)\n# %s\n%s " % (
                index, row["title"], detail, row["url"], row["product_id"]))
        else:
            print("\n%2d. %s\n    %s\n    상품번호 %s   %s" % (
                index, row["title"], detail, row["product_id"], row["url"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
