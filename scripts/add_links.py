#!/usr/bin/env python3
"""'상품번호 링크' 여러 줄을 받아 links.json 의 links 에 넣는다.

한 줄이라도 잘못되면 어디가 틀렸는지 알려 주고 links.json 은 건드리지 않는다.
링크를 열어 보지 않는다. (내 링크를 직접 열면 클릭 집계가 틀어진다)
짧은 링크는 주소만 보고 누구의 링크인지, 어떤 상품인지 알 수 없다. 내 파트너스 계정에서
만든 링크인지, 상품과 짝이 맞는지는 넣는 사람이 확인해야 한다.

사용법
  python3 scripts/add_links.py 내링크.txt
  python3 scripts/add_links.py                 붙여 넣고 Ctrl+D (윈도우는 Ctrl+Z 뒤 Enter)
  python3 scripts/add_links.py --dry-run 내링크.txt    검사만 하고 저장하지 않는다
  python3 scripts/add_links.py --replace 내링크.txt    이미 있는 링크를 새 링크로 바꾼다

입력 모양 (# 으로 시작하는 줄과 링크를 비워 둔 줄은 건너뛴다)
  1234567890 https://link.coupang.com/a/...

외부 라이브러리 없이 파이썬 3.8 이상에서 돈다.
"""

import argparse
import json
import os
import re
import sys
import urllib.parse

import check_json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCT_ID = re.compile(r"[0-9]{5,}")
SHORT_PATH = re.compile(r"/a/[A-Za-z0-9_-]+")


class LinksError(Exception):
    pass


def link_problem(pid, link):
    """파트너스 링크로 쓸 수 없으면 이유를, 괜찮으면 빈 문자열을 돌려준다."""
    try:
        url = urllib.parse.urlsplit(link)
        host = url.netloc.lower()
    except ValueError:
        return "링크 주소가 잘못됐습니다"
    if url.scheme.lower() != "https":
        return "링크가 https:// 로 시작하지 않습니다"
    if host in ("www.coupang.com", "m.coupang.com", "coupang.com"):
        return "일반 쿠팡 주소라 수수료가 없습니다. 파트너스에서 만든 링크를 넣어 주세요"
    if host != "link.coupang.com":
        return "쿠팡 파트너스 링크(https://link.coupang.com/...)가 아닙니다"
    if SHORT_PATH.fullmatch(url.path):
        return ""
    if url.path.startswith("/re/"):
        query = urllib.parse.parse_qs(url.query)
        if not query.get("lptag", [""])[0].startswith("AF"):
            return "링크에 파트너스 아이디(lptag=AF...)가 없습니다"
        page = query.get("pageKey", [""])[0]
        if page and page != pid:
            return "다른 상품(%s)의 링크입니다" % page
        return ""
    return "링크가 잘렸거나 예시 문구가 그대로 남아 있습니다"


def parse_lines(text, known):
    """(상품번호 → 링크, 비워 둔 상품번호 목록, 문제 목록)"""
    entries, blank, problems, used = {}, [], [], {}
    for number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        pid = parts[0]
        where = "%d번째 줄" % number
        if not PRODUCT_ID.fullmatch(pid):
            problems.append("%s: '상품번호 링크' 모양이 아닙니다: %s" % (where, line[:60]))
            continue
        where += "(%s)" % pid
        if known is not None and pid not in known:
            problems.append("%s: 사이트에 나온 적 없는 상품번호입니다. 번호를 확인해 주세요." % where)
            continue
        if len(parts) == 1:
            blank.append(pid)
            continue
        if len(parts) > 2:
            problems.append("%s: 한 줄에는 상품번호와 링크 하나만 적어 주세요." % where)
            continue
        link = parts[1]
        reason = link_problem(pid, link)
        if reason:
            problems.append("%s: %s." % (where, reason))
            continue
        if entries.get(pid, link) != link:
            problems.append("%s: 같은 상품에 서로 다른 링크가 두 번 적혀 있습니다." % where)
            continue
        if used.get(link, pid) != pid:
            problems.append("%s: %s 상품과 링크가 똑같습니다. 잘못 붙여 넣지 않았는지 확인해 주세요."
                            % (where, used[link]))
            continue
        entries[pid] = link
        used[link] = pid
    return entries, blank, problems


def merge(links, entries, replace):
    """(추가된 번호, 바뀐 번호, 그대로인 번호, 문제 목록). 문제가 없을 때만 결과를 쓴다."""
    added, changed, same, problems = [], [], [], []
    owner = {link: pid for pid, link in links.items() if pid not in entries}
    for pid, link in entries.items():
        if link in owner:
            problems.append("%s: 이미 %s 상품에 들어 있는 링크입니다." % (pid, owner[link]))
        elif not links.get(pid):
            added.append(pid)
        elif links[pid] == link:
            same.append(pid)
        elif replace:
            changed.append(pid)
        else:
            problems.append("%s: 이미 다른 링크가 있습니다. 바꾸려면 --replace 를 붙여 주세요." % pid)
    return added, changed, same, problems


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('"%s" 이(가) 두 번 적혀 있습니다' % key)
        result[key] = value
    return result


def load_links_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle, object_pairs_hook=_no_duplicates)
    except (OSError, ValueError) as err:
        raise LinksError("links.json 을 읽지 못했습니다: %s\n"
                         "python3 scripts/check_json.py 로 먼저 확인해 주세요." % err)
    problems = []
    check_json.check_links(data, problems)
    if problems:
        raise LinksError("지금 links.json 에 고칠 곳이 있습니다:\n - " + "\n - ".join(problems))
    data.setdefault("links", {})
    return data


def load_known(root):
    """사이트에 나온 적 있는 상품번호 → 상품명. 두 파일을 다 못 읽으면 None(확인 생략)."""
    known = {}
    read = False
    for name in ("price_history.json", "data.json"):
        try:
            with open(os.path.join(root, name), encoding="utf-8") as handle:
                data = json.load(handle)
            if name == "data.json":
                known.update((str(d["product_id"]), d.get("title", "")) for d in data["deals"])
            else:
                known.update((pid, p.get("title", "")) for pid, p in data["products"].items())
            read = True
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    return known if read else None


def save(path, data):
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temp, path)


def run(args):
    path = os.path.join(args.root, "links.json")
    data = load_links_json(path)
    known = load_known(args.root)
    if args.file == "-":
        if sys.stdin.isatty():
            print("'상품번호 링크' 를 한 줄에 하나씩 붙여 넣고 Ctrl+D 를 누르세요.")
        text = sys.stdin.read()
    else:
        try:
            with open(args.file, encoding="utf-8") as handle:
                text = handle.read()
        except (OSError, UnicodeDecodeError) as err:
            raise LinksError("입력 파일을 읽지 못했습니다: %s" % err)

    entries, blank, problems = parse_lines(text, known)
    added, changed, same, conflicts = merge(data["links"], entries, args.replace)
    problems += conflicts
    if problems:
        raise LinksError("고칠 곳이 %d군데 있어 아무것도 저장하지 않았습니다:\n - %s"
                         % (len(problems), "\n - ".join(problems)))
    if not entries:
        raise LinksError("넣을 링크가 없습니다. '상품번호 링크' 를 한 줄에 하나씩 적어 주세요.")

    data["links"].update(entries)
    check_json.check_links(data, problems)
    if problems:
        raise LinksError("저장할 내용이 검사를 통과하지 못했습니다:\n - " + "\n - ".join(problems))

    for label, pids in (("추가", added), ("변경", changed), ("그대로", same)):
        for pid in pids:
            print("%s: %s %s" % (label, pid, (known or {}).get(pid, "")))
    if blank:
        print("링크를 비워 둔 %d줄은 건너뛰었습니다." % len(blank))
    if args.dry_run:
        print("검사만 했습니다. 저장하지 않았습니다.")
    elif added or changed:
        save(path, data)
        print("links.json 에 저장했습니다 (내 링크 모두 %d개). 커밋하고 푸시하면 몇 분 뒤 사이트에 반영됩니다."
              % sum(1 for pid in data["links"] if not pid.startswith("_")))
    else:
        print("이미 다 들어 있어 바뀐 것이 없습니다.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="'상품번호 링크' 여러 줄을 links.json 에 넣는다")
    parser.add_argument("file", nargs="?", default="-", help="입력 파일 (없으면 붙여 넣기)")
    parser.add_argument("--replace", action="store_true", help="이미 있는 링크를 새 링크로 바꾼다")
    parser.add_argument("--dry-run", action="store_true", help="검사만 하고 저장하지 않는다")
    parser.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        return run(args)
    except LinksError as err:
        print(err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
