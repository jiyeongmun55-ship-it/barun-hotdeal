#!/usr/bin/env python3
"""토스 쉐어링크 Open API 로 내 쉐어링크를 발급해 toss.json 에 넣는다.

내 PC 에서 실행하는 스크립트다. (GitHub Actions 에서는 IP 가 매번 바뀌어 쓸 수 없다)
상품 조회 API 는 쓰지 않는다. 상품 이름과 가격은 직접 적는다.

준비
  1. 쉐어링크 크리에이터 어드민(sharelink.toss.im) → 연동 → API 키 발급
     - Access Key, Secret Key, 회원 연동 ID(publisherId)를 확인한다.
     - 이 PC 의 공인 IP 를 허용 IP 로 등록한다.
  2. 저장소 맨 위에 .toss.env 파일을 만든다. (.gitignore 에 들어 있어 올라가지 않는다)
         TOSS_ACCESS_KEY=...
         TOSS_SECRET_KEY=...
         TOSS_PUBLISHER_ID=...

사용법
  python3 scripts/toss_link.py check
      키·IP 가 맞는지 확인한다. (토큰을 받아 보고 연결을 확인)
  python3 scripts/toss_link.py add --item-id 1234567890 --title "상품 이름" --price 12900 \\
      [--orig-price 19900] [--category 생활·주방] [--checked 2026-12-18]
      쉐어링크를 발급해 toss.json 에 추가한다. 같은 상품이 이미 있으면 내용을 고친다.
  python3 scripts/toss_link.py remove --item-id 1234567890
      toss.json 에서 그 상품을 뺀다.

  --item-id 는 토스쇼핑 상품 옵션 번호(tacaItemId)다. 상품 그룹 번호(tacaId)만 알면
  --group-id 를 쓴다. 그러면 대표 옵션으로 발급된다.

외부 라이브러리 없이 파이썬 3.8 이상에서 돈다.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".toss.env")
TOKEN_PATH = os.path.join(ROOT, ".toss_token.json")
TOSS_JSON = os.path.join(ROOT, "toss.json")

# 테스트할 때만 바꾼다. 실제로는 운영 주소 하나뿐이다.
API_BASE = os.environ.get("TOSS_API_BASE", "https://sharelink.toss.im/openapi")
TOKEN_URL = os.environ.get("TOSS_TOKEN_URL", "https://oauth2.cert.toss.im/token")
SCOPE = "sharelink:read sharelink:write"
KST = timezone(timedelta(hours=9))


class TossError(Exception):
    pass


# ------------------------------------------------------------------ 설정 ---

def load_env():
    """환경변수가 먼저, 없으면 .toss.env 에서 읽는다."""
    values = {}
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    conf = {}
    for key in ("TOSS_ACCESS_KEY", "TOSS_SECRET_KEY", "TOSS_PUBLISHER_ID"):
        conf[key] = os.environ.get(key) or values.get(key, "")
    missing = [key for key, value in conf.items() if not value]
    if missing:
        raise TossError(
            "키가 없습니다: %s\n"
            "저장소 맨 위에 .toss.env 파일을 만들고 위 이름으로 값을 적어 주세요." % ", ".join(missing)
        )
    return conf


# ------------------------------------------------------------------ HTTP ---

def _request(method, url, data=None, headers=None, timeout=20):
    headers = dict(headers or {})
    body = None
    if data is not None:
        if headers.get("Content-Type") == "application/x-www-form-urlencoded":
            body = urllib.parse.urlencode(data).encode("utf-8")
        else:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.status, _json(res.read())
        except urllib.error.HTTPError as err:
            if err.code == 429 and attempt < 3:
                wait = err.headers.get("Retry-After")
                time.sleep(float(wait) if wait and wait.replace(".", "", 1).isdigit() else 2 ** attempt)
                continue
            return err.code, _json(err.read())
        except urllib.error.URLError as err:
            raise TossError("토스 서버에 연결하지 못했습니다: %s" % err.reason)
    raise TossError("요청이 너무 많다고 거절됐습니다. 잠시 뒤 다시 실행해 주세요.")


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        return {"_raw": raw.decode("utf-8", "replace")[:300]}


def _explain(status, payload):
    error = payload.get("error") if isinstance(payload, dict) else None
    code = (error or {}).get("errorCode") or ""
    reason = (error or {}).get("reason") or ""
    hints = {
        "SHARELINK_OPENAPI_ACCESS_DENIED":
            "키가 틀렸거나 이 PC 의 IP 가 허용 IP 에 없습니다. 크리에이터 어드민에서 확인해 주세요.",
        "SHARELINK_OPENAPI_QUOTA_EXCEEDED":
            "오늘 발급 한도를 넘었습니다. 자정(한국시간)이 지나면 다시 됩니다.",
        "SHARELINK_MAINTENANCE_ISSUE_BLOCKED":
            "토스 점검 중이라 발급이 막혀 있습니다. 점검이 끝난 뒤 다시 실행해 주세요.",
        "SHARELINK_OPEN_API_INVALID_LANDING_TARGET":
            "상품 번호를 확인해 주세요.",
    }
    text = hints.get(code) or reason or "알 수 없는 오류"
    return "HTTP %s %s %s" % (status, code, text)


# ----------------------------------------------------------------- 토큰 ---

def get_token(conf, force=False):
    """받아 둔 토큰이 살아 있으면 재사용한다. (호출마다 새로 받지 말라는 문서 안내)"""
    if not force and os.path.exists(TOKEN_PATH):
        try:
            with open(TOKEN_PATH, encoding="utf-8") as handle:
                saved = json.load(handle)
            if (saved.get("client_id") == conf["TOSS_ACCESS_KEY"]
                    and saved.get("expires_at", 0) - 300 > time.time()):
                return saved["access_token"]
        except (OSError, ValueError, KeyError):
            pass

    status, payload = _request("POST", TOKEN_URL, data={
        "grant_type": "client_credentials",
        "client_id": conf["TOSS_ACCESS_KEY"],
        "client_secret": conf["TOSS_SECRET_KEY"],
        "scope": SCOPE,
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if status != 200 or not token:
        raise TossError("토큰을 받지 못했습니다 (HTTP %s). Access Key·Secret Key 를 확인해 주세요." % status)

    expires_in = int(payload.get("expires_in") or 3600)
    with open(TOKEN_PATH, "w", encoding="utf-8") as handle:
        json.dump({"client_id": conf["TOSS_ACCESS_KEY"], "access_token": token,
                   "expires_at": time.time() + expires_in}, handle)
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass
    return token


def call(conf, method, path, data=None):
    for attempt in range(2):
        token = get_token(conf, force=attempt > 0)
        status, payload = _request(method, API_BASE + path, data=data,
                                   headers={"Authorization": "Bearer " + token})
        if status == 401 and attempt == 0:
            continue  # 토큰이 만료됐으면 한 번만 새로 받아 다시 시도
        return status, payload
    return status, payload


# ------------------------------------------------------------- toss.json ---

def load_toss_json():
    with open(TOSS_JSON, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data.get("items"), list):
        data["items"] = []
    return data


def save_toss_json(data):
    tmp = TOSS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, TOSS_JSON)


def parse_price(text):
    digits = "".join(ch for ch in str(text) if ch.isdigit())
    if not digits or int(digits) <= 0:
        raise TossError("가격을 숫자로 적어 주세요: %r" % text)
    return int(digits)


# --------------------------------------------------------------- 명령 ---

def cmd_check(args):
    conf = load_env()
    get_token(conf, force=True)
    print("토큰 발급 성공 (Access Key·Secret Key 확인됨)")
    status, payload = call(conf, "GET", "/health")
    if status == 200 and payload.get("resultType") == "SUCCESS":
        print("연결 확인 성공. 쉐어링크를 발급할 준비가 됐습니다.")
        return 0
    print("연결 확인 실패: " + _explain(status, payload), file=sys.stderr)
    return 1


def issue_link(conf, item_id=None, group_id=None):
    body = {"publisherId": conf["TOSS_PUBLISHER_ID"], "landingType": "PRODUCT"}
    if item_id:
        body["tacaItemId"] = item_id
    else:
        body["tacaId"] = group_id
    status, payload = call(conf, "POST", "/links", data=body)
    if status != 200 or payload.get("resultType") != "SUCCESS":
        raise TossError("쉐어링크 발급 실패: " + _explain(status, payload))
    success = payload.get("success") or {}
    url = success.get("shortUrl") or ""
    if not url.startswith("https://"):
        raise TossError("발급 응답에 링크가 없습니다: %s" % json.dumps(payload, ensure_ascii=False)[:300])
    return url, success.get("tacaItemId") or item_id


def cmd_add(args):
    if not args.item_id and not args.group_id:
        raise TossError("--item-id 나 --group-id 중 하나는 꼭 적어 주세요.")
    price = parse_price(args.price)
    orig = parse_price(args.orig_price) if args.orig_price else None
    checked = args.checked or datetime.now(KST).strftime("%Y-%m-%d")

    data = load_toss_json()  # 발급 전에 파일이 읽히는지 먼저 확인
    conf = load_env()
    url, item_id = issue_link(conf, args.item_id, args.group_id)

    entry = {"title": args.title.strip(), "price": price}
    if orig and orig > price:
        entry["orig_price"] = orig
    if args.category:
        entry["category"] = args.category.strip()
    entry["link"] = url
    entry["checked"] = checked
    if item_id:
        entry["taca_item_id"] = int(item_id)

    items = data["items"]
    for index, item in enumerate(items):
        if item_id and str(item.get("taca_item_id")) == str(item_id):
            items[index] = entry
            save_toss_json(data)
            print("고쳤습니다: %s → %s" % (entry["title"], url))
            return 0
    items.append(entry)
    save_toss_json(data)
    print("추가했습니다: %s → %s" % (entry["title"], url))
    print("toss.json 을 커밋하고 푸시하면 몇 분 뒤 사이트 토스 탭에 나옵니다.")
    return 0


def cmd_remove(args):
    data = load_toss_json()
    before = len(data["items"])
    data["items"] = [item for item in data["items"]
                     if str(item.get("taca_item_id")) != str(args.item_id)]
    if len(data["items"]) == before:
        print("toss.json 에 그 상품 번호가 없습니다: %s" % args.item_id)
        return 1
    save_toss_json(data)
    print("뺐습니다: %s" % args.item_id)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="토스 쉐어링크를 발급해 toss.json 에 넣습니다.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="키·IP 확인")

    add = sub.add_parser("add", help="쉐어링크 발급 후 toss.json 에 추가")
    add.add_argument("--item-id", type=int, help="상품 옵션 번호 (tacaItemId)")
    add.add_argument("--group-id", type=int, help="상품 그룹 번호 (tacaId), 옵션 번호를 모를 때")
    add.add_argument("--title", required=True, help="상품 이름")
    add.add_argument("--price", required=True, help="지금 토스 가격")
    add.add_argument("--orig-price", help="정가 (할인율 계산용)")
    add.add_argument("--category", help="카테고리 (비우면 상품 이름으로 자동 분류)")
    add.add_argument("--checked", help="가격 확인한 날 YYYY-MM-DD (기본: 오늘)")

    remove = sub.add_parser("remove", help="toss.json 에서 상품 빼기")
    remove.add_argument("--item-id", type=int, required=True)

    args = parser.parse_args(argv)
    try:
        return {"check": cmd_check, "add": cmd_add, "remove": cmd_remove}[args.command](args)
    except TossError as err:
        print(str(err), file=sys.stderr)
        return 1
    except ValueError as err:
        print("toss.json 을 읽지 못했습니다. 쉼표·따옴표를 확인해 주세요: %s" % err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
