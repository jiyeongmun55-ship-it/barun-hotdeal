#!/usr/bin/env python3
"""links_needed.py · add_links.py 시험. 임시 폴더의 가짜 데이터만 쓴다.

사용법:  python3 -m unittest discover tests
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import add_links  # noqa: E402
import links_needed  # noqa: E402

A, B, C = "1000000001", "1000000002", "1000000003"
LINK_A = "https://link.coupang.com/a/testAAA"
LINK_B = "https://link.coupang.com/a/testBBB"


def deal(pid, discount):
    return {"product_id": pid, "title": "상품" + pid[-1], "price": "1,000원",
            "discount": "%s%%" % discount, "discount_num": discount}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        self.write("data.json", {"updated_at": "2026-12-22T09:00:00+09:00",
                                 "updated_label": "12월 22일 09:00",
                                 "deals": [deal(A, 10), deal(B, 50), deal(C, 30)]})
        self.write("price_history.json", {"products": {
            A: {"title": "상품1", "points": [["2026-12-20T09:00:00+09:00", 1000]]},
            B: {"title": "상품2", "points": [["2026-12-22T08:00:00+09:00", 1000]]}}})
        self.write("links.json", {"_사용법": "안내", "links": {}, "toss": {A: "https://toss.example/x"}})

    def write(self, name, data):
        with open(os.path.join(self.root, name), "w", encoding="utf-8") as handle:
            handle.write(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False))

    def raw(self):
        with open(os.path.join(self.root, "links.json"), encoding="utf-8") as handle:
            return handle.read()

    def call(self, module, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = module.main(["--root", self.root] + list(args))
        return code, out.getvalue() + err.getvalue()

    def add(self, text, *args):
        self.write("in.txt", text)
        return self.call(add_links, os.path.join(self.root, "in.txt"), *args)

    def rejected(self, text, reason, *args):
        before = self.raw()
        code, output = self.add(text, *args)
        self.assertEqual(code, 1, output)
        self.assertIn(reason, output)
        self.assertEqual(self.raw(), before)


class AddLinks(Base):
    def test_adds_and_keeps_everything_else(self):
        code, output = self.add("\ufeff# 메모\n\n%s %s\r\n%s\t%s\n%s \n" % (A, LINK_A, B, LINK_B, C))
        self.assertEqual(code, 0, output)
        data = json.loads(self.raw())
        self.assertEqual(data["links"], {A: LINK_A, B: LINK_B})
        self.assertEqual(data["toss"], {A: "https://toss.example/x"})
        self.assertEqual(data["_사용법"], "안내")
        self.assertIn("1줄은 건너뛰었습니다", output)

    def test_long_partner_link(self):
        link = "https://link.coupang.com/re/AFFSDP?lptag=AF0000000&pageKey=%s&itemId=1"
        self.rejected("%s %s" % (A, link % B), "다른 상품")
        self.rejected("%s https://link.coupang.com/re/AFFSDP?pageKey=%s" % (A, A), "lptag")
        self.assertEqual(self.add("%s %s" % (A, link % A))[0], 0)

    def test_bad_links_leave_file_untouched(self):
        for link, reason in (
            ("http://link.coupang.com/a/test", "https://"),
            ("https://www.coupang.com/vp/products/" + A, "수수료가 없습니다"),
            ("https://link.coupang.com.evil.example/a/test", "파트너스 링크"),
            ("https://link.coupang.com@evil.example/a/test", "파트너스 링크"),
            ("https://link.coupang.com/a/내링크", "예시 문구"),
            ("https://link.coupang.com/a/", "잘렸거나"),
            ("https://[bad/a/test", "잘못됐습니다"),
        ):
            with self.subTest(link=link):
                self.rejected("%s %s\n%s %s" % (B, LINK_B, A, link), reason)

    def test_bad_lines(self):
        self.rejected("%s %s" % (LINK_A, A), "모양이 아닙니다")
        self.rejected("9999999999 " + LINK_A, "나온 적 없는")
        self.rejected("%s %s %s" % (A, LINK_A, LINK_B), "하나만")
        self.rejected("%s %s\n%s %s" % (A, LINK_A, A, LINK_B), "서로 다른 링크")
        self.rejected("%s %s\n%s %s" % (A, LINK_A, B, LINK_A), "똑같습니다")
        self.rejected("# 비어 있음\n", "넣을 링크가 없습니다")

    def test_replace_needs_flag(self):
        self.add("%s %s" % (A, LINK_A))
        self.assertIn("바뀐 것이 없습니다", self.add("%s %s" % (A, LINK_A))[1])
        self.rejected("%s %s" % (A, LINK_B), "--replace")
        self.assertEqual(self.add("%s %s" % (A, LINK_B), "--replace")[0], 0)
        self.assertEqual(json.loads(self.raw())["links"], {A: LINK_B})
        self.rejected("%s %s" % (B, LINK_B), "이미 %s" % A)

    def test_dry_run(self):
        before = self.raw()
        self.assertEqual(self.add("%s %s" % (A, LINK_A), "--dry-run")[0], 0)
        self.assertEqual(self.raw(), before)

    def test_broken_links_json(self):
        for text in ('{"links": {', '{"links": {"1": "https://a", "1": "https://b"}}', '{"links": []}'):
            with self.subTest(text=text):
                self.write("links.json", text)
                self.rejected("%s %s" % (A, LINK_A), "links.json")


class LinksNeeded(Base):
    def ids(self):
        output = self.call(links_needed, "--form")[1]
        return [line.strip() for line in output.splitlines() if line and not line.startswith("#")]

    def test_order_without_git(self):
        self.assertEqual(self.ids(), [A, B, C])  # 3일째, 그다음 할인율 순

    def test_order_from_git_history(self):
        def git(*args):
            subprocess.run(("git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            "-c", "commit.gpgsign=false") + args, check=True, stdout=subprocess.DEVNULL)
        now = json.load(open(os.path.join(self.root, "data.json"), encoding="utf-8"))
        git("init", "-q")
        for stamp in ("2026-12-21T09:00:00+09:00", "2026-12-22T05:00:00+09:00"):  # 같은 목록 날짜
            self.write("data.json", {"updated_at": stamp, "deals": [deal(C, 30)]})
            git("add", "data.json")
            git("commit", "-qm", "x")
        self.write("data.json", now)
        self.assertEqual(links_needed.days_from_git(self.root).keys(), {C})
        rows = {row["product_id"]: row["days"] for row in links_needed.rank(
            now, {}, {}, links_needed.days_from_git(self.root))}
        self.assertEqual(rows, {A: 1, B: 1, C: 2})

    def test_hides_linked_products(self):
        self.add("%s %s" % (A, LINK_A))
        self.assertEqual(self.ids(), [B, C])

    def test_form_goes_back_into_add_links(self):
        form = self.call(links_needed, "--form")[1]
        code, output = self.add(form.replace(A + " \n", "%s %s\n" % (A, LINK_A)))
        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(self.raw())["links"], {A: LINK_A})


if __name__ == "__main__":
    unittest.main()
