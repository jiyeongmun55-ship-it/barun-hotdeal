#!/usr/bin/env python3
"""check_json.py 의 toss.json 검사 시험(가격 미확인 상품의 price_text 규칙 포함).

사용법:  python3 -m unittest discover tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import check_json  # noqa: E402

LINK = "https://toss.shopping/_m/example"


def item(**extra):
    base = {"title": "상품 이름", "link": LINK}
    base.update(extra)
    return base


class TossItems(unittest.TestCase):
    def problems(self, data):
        problems = []
        check_json.check_toss_top(data, problems)
        shown = check_json.check_toss(data, problems)
        check_json.check_toss_pages(data, problems)
        return problems, shown

    def test_price_item_passes(self):
        problems, shown = self.problems({"items": [item(price=4900, checked="2026-12-28")]})
        self.assertEqual(problems, [])
        self.assertEqual(shown, 1)

    def test_price_text_item_passes(self):
        problems, shown = self.problems({"items": [item(
            price_text="가격은 토스쇼핑 화면에서 확인",
            info="⭐ 4.7 (리뷰 807개) · 판매자 예시몰",
            note="가격·배송은 토스쇼핑 화면에서 최종 확인",
            checked="2026-12-28",
        )]})
        self.assertEqual(problems, [])
        self.assertEqual(shown, 1)

    def test_missing_price_and_price_text_fails(self):
        problems, shown = self.problems({"items": [item()]})
        self.assertEqual(shown, 0)
        self.assertEqual(len(problems), 1)
        self.assertIn("price_text", problems[0])

    def test_price_text_with_orig_price_fails(self):
        problems, _ = self.problems({"items": [item(price_text="가격은 토스쇼핑 화면에서 확인", orig_price=9900)]})
        self.assertTrue(any("orig_price" in p for p in problems))

    def test_bad_fields(self):
        problems, _ = self.problems({"items": [
            item(price=1000, price_text=123),
            item(price=1000, info=["별점"]),
            item(price=1000, link="http://toss.shopping/_m/x"),
        ]})
        self.assertEqual(len(problems), 3)

    def test_disclosure_and_pages(self):
        problems, shown = self.problems({
            "disclosure": "이 포스팅은 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
            "items": [],
            "pages": [{"title": "토스쇼핑 둘러보기", "link": LINK}],
        })
        self.assertEqual(problems, [])
        self.assertEqual(shown, 0)

        problems, _ = self.problems({"disclosure": 123, "items": [], "pages": [{"title": "x", "link": "http://x"}]})
        self.assertEqual(len(problems), 2)


if __name__ == "__main__":
    unittest.main()
