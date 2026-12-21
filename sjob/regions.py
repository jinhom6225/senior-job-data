"""Region table: API value -> Region, and region inference from a posting title."""
import json
import pathlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    sido: str
    sigungu: str


def _is_hangul_or_digit(ch: str) -> bool:
    return "\uac00" <= ch <= "\ud7a3" or ch.isdigit()


def _is_short(alias: str) -> bool:
    """Short alias = a 시/군 name without its suffix (김포); 시/군/구 names are full."""
    return alias[-1] not in "시군구"


class RegionTable:
    def __init__(self, data: dict):
        self._sido_aliases: dict[str, str] = data["sidoAliases"]
        self._regions = [Region(r["sido"], r["sigungu"]) for r in data["regions"]]
        self._by_key = {(r.sido, r.sigungu): r for r in self._regions}
        self._ambiguous = set(data["ambiguous"])
        by_alias: dict[str, set[Region]] = {}
        for raw, region in zip(data["regions"], self._regions):
            for alias in raw["aliases"]:
                by_alias.setdefault(alias, set()).add(region)
        # longest alias first so a longer match consumes the text of a shorter one
        self._aliases = sorted(by_alias.items(), key=lambda kv: (-len(kv[0]), kv[0]))
        names: dict[str, set[str]] = {}
        for name, short in self._sido_aliases.items():
            names.setdefault(short, {short}).add(name)
        self._sido_names = names

    @classmethod
    def load(cls, path) -> "RegionTable":
        return cls(json.loads(pathlib.Path(path).read_text(encoding="utf-8")))

    def normalize(self, work_plc_nm: str) -> Region | None:
        words = (work_plc_nm or "").split()
        if not words:
            return None
        sido = self._sido_aliases.get(words[0], words[0])
        rest = " ".join(words[1:])
        in_sido = [r for r in self._regions if r.sido == sido]
        if not rest:
            return in_sido[0] if len(in_sido) == 1 else None
        return self._by_key.get((sido, rest))

    def from_title(self, title: str) -> Region | None:
        """Return the one region the title names, or None (none, several, or unclear)."""
        title = title or ""
        taken = [False] * len(title)
        candidates: set[Region] | None = None
        for alias, regions in self._aliases:
            for start in self._find(title, alias, taken):
                usable = self._usable(regions, alias, title)
                for i in range(start, start + len(alias)):
                    taken[i] = True
                if not usable:
                    continue
                candidates = usable if candidates is None else candidates & usable
                if not candidates:
                    return None
        if candidates and len(candidates) == 1:
            return next(iter(candidates))
        return None

    def _usable(self, regions: set[Region], alias: str, title: str) -> set[Region]:
        if alias not in self._ambiguous:
            return set(regions)
        return {r for r in regions if any(n in title for n in self._sido_names.get(r.sido, {r.sido}))}

    @staticmethod
    def _find(title: str, alias: str, taken: list[bool]) -> list[int]:
        hits = []
        n = len(alias)
        pos = title.find(alias)
        while pos != -1:
            end = pos + n
            free = not any(taken[pos:end])
            after_ok = end >= len(title) or not _is_hangul_or_digit(title[end])
            before_ok = (not _is_short(alias)) or pos == 0 or not _is_hangul_or_digit(title[pos - 1])
            if free and after_ok and before_ok:
                hits.append(pos)
            pos = title.find(alias, pos + 1)
        return hits
