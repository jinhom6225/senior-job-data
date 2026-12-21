"""XML parsers for the job API responses."""
import xml.etree.ElementTree as ET

from sjob.api import ApiError


def _root(xml: str) -> ET.Element:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ApiError(f"XML parse error: {exc}") from None
    code = root.findtext(".//resultCode")
    if code != "00":
        raise ApiError(f"API resultCode={code!r}")
    return root


def _items(root: ET.Element) -> list[dict[str, str]]:
    return [{child.tag: (child.text or "").strip() for child in item}
            for item in root.iterfind(".//items/item")]


def parse_list(xml: str) -> list[dict[str, str]]:
    return _items(_root(xml))


def parse_total_count(xml: str) -> int:
    text = _root(xml).findtext(".//totalCount") or "0"
    try:
        return int(text)
    except ValueError:
        raise ApiError(f"bad totalCount {text!r}") from None


def parse_detail(xml: str) -> dict[str, str] | None:
    items = _items(_root(xml))
    return items[0] if items else None
