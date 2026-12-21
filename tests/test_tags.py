import unittest

from helpers import ROOT  # noqa: F401
from sjob.tags import TAG_ORDER, tags_for


class TagsTest(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(tags_for("구내식당 주방보조,홀,세척원 모집"), ["조리/주방"])
        self.assertEqual(tags_for("아파트 외곽미화원 모집"), ["미화/청소"])
        self.assertEqual(tags_for("물류센터 상하차"), ["기타"])

    def test_other_tags(self):
        self.assertEqual(tags_for("[충북/음성] 정문 경비원 모집"), ["경비/관리"])
        self.assertEqual(tags_for("요양보호사 모집"), ["요양/돌봄"])
        self.assertEqual(tags_for("통학버스 운전기사"), ["운전/배송"])
        self.assertEqual(tags_for("안내데스크 사무보조"), ["사무/안내"])

    def test_multiple_tags_follow_order(self):
        self.assertEqual(tags_for("아파트 경비 및 미화원"), ["경비/관리", "미화/청소"])

    def test_live_run_tag_fixes(self):
        self.assertEqual(tags_for("아파트 설비기사 모집"), ["기타"])
        self.assertEqual(tags_for("함께 일할 택시기사를 모집합니다."), ["운전/배송"])
        self.assertEqual(tags_for("5톤 하이카트럭 운전기사모집"), ["운전/배송"])
        self.assertEqual(tags_for("보안대원 모집(대학교/격일제)"), ["경비/관리"])
        self.assertEqual(tags_for("성남현대아파트 관리소장 구인"), ["경비/관리"])

    def test_bus_and_freight_drivers(self):
        self.assertEqual(tags_for("시내버스기사 모집"), ["운전/배송"])
        self.assertEqual(tags_for("화물기사 구함"), ["운전/배송"])

    def test_order_constant(self):
        self.assertEqual(TAG_ORDER, ["경비/관리", "미화/청소", "요양/돌봄", "조리/주방", "운전/배송", "사무/안내"])


if __name__ == "__main__":
    unittest.main()
