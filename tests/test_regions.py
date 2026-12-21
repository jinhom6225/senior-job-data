import unittest

from helpers import ROOT
from sjob.regions import Region, RegionTable

t = RegionTable.load(ROOT / "data" / "regions_v1.json")


class NormalizeTest(unittest.TestCase):
    def test_normalize_api_value(self):
        self.assertEqual(t.normalize("서울 서초구"), Region("서울", "서초구"))
        self.assertEqual(t.normalize("경기 고양시 덕양구"), Region("경기", "고양시 덕양구"))
        self.assertIsNone(t.normalize(""))
        self.assertIsNone(t.normalize("   "))

    def test_normalize_sido_alias_and_sejong(self):
        self.assertEqual(t.normalize("경기도 화성시 동탄구"), Region("경기", "화성시 동탄구"))
        self.assertEqual(t.normalize("세종"), Region("세종", "세종시"))
        self.assertEqual(t.normalize("인천 서해구"), Region("인천", "서해구"))

    def test_normalize_unknown_is_none(self):
        self.assertIsNone(t.normalize("서울 없는구"))
        self.assertIsNone(t.normalize("서울"))

    def test_every_observed_value_maps(self):
        lines = (ROOT / "tools" / "observed_workplcnm_2026-12-21.tsv").read_text(encoding="utf-8").splitlines()
        for line in lines:
            if line.startswith("#") or not line.strip():
                continue
            value = line.split("\t")[0]
            self.assertIsNotNone(t.normalize(value), value)


class TitleTest(unittest.TestCase):
    def test_title_short_city_name(self):
        self.assertEqual(t.from_title("김포 양촌 금빛마을 아파트 외곽미화원 모집"), Region("경기", "김포시"))
        self.assertEqual(t.from_title("아파트 미화원 모집 - 옹진군 연평면"), Region("인천", "옹진군"))

    def test_title_two_regions_is_none(self):
        self.assertIsNone(t.from_title("김포·천안 아파트 미화원"))

    def test_title_ambiguous_gu_needs_sido(self):
        self.assertIsNone(t.from_title("중구 상가 경비원"))
        self.assertEqual(t.from_title("서울 중구 상가 경비원"), Region("서울", "중구"))

    def test_title_no_region(self):
        self.assertIsNone(t.from_title("[잠원대우 아이빌] 경비원 구인"))
        self.assertIsNone(t.from_title(""))

    def test_title_city_plus_gu_narrows(self):
        self.assertEqual(t.from_title("[부천 오정구 원종동 공사현장] 경비원"), Region("경기", "부천시 오정구"))

    def test_title_city_with_several_gu_is_none(self):
        self.assertIsNone(t.from_title("고양 아파트 경비원"))

    def test_title_boundary_rejects_place_names(self):
        for title in ["하남금호타운 경비원", "신안실크밸리 미화원", "서천동 아파트 경비",
                      "양평동 상가 미화", "시흥1동 주민센터 청소", "학교 영양사 모집"]:
            self.assertIsNone(t.from_title(title), title)

    def test_title_boundary_accepts_separated_names(self):
        self.assertEqual(t.from_title("[김포] 아파트 경비원"), Region("경기", "김포시"))
        self.assertEqual(t.from_title("김포 양촌 금빛마을 아파트 외곽미화원 모집"), Region("경기", "김포시"))

    def test_title_gwangju_needs_gyeonggi(self):
        self.assertIsNone(t.from_title("광주 아파트 경비원"))
        self.assertEqual(t.from_title("경기 광주 아파트 경비원"), Region("경기", "광주시"))


if __name__ == "__main__":
    unittest.main()
