from dataclasses import dataclass

from station.air.ledger import list_played_spans
from station.schedule.lineup import LineupEntry


@dataclass(frozen=True)
class Coverage:
    covered: tuple[tuple[int, int], ...]
    missing: tuple[tuple[int, int], ...]


def _within(window, spans):
    merged = []
    start, stop = window
    for left, right in sorted(spans):
        left = max(left, start)
        right = min(right, stop)
        if left >= right:
            continue
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return tuple(merged)


def _missing(window, covered):
    cursor, stop = window
    for left, right in covered:
        if cursor < left:
            yield cursor, left
        cursor = right
    if cursor < stop:
        yield cursor, stop


def missing_ranges(window, spans):
    return tuple(_missing(window, _within(window, spans)))


def build_coverage(db, entry: LineupEntry):
    window = (entry.start, entry.stop)
    channel_spans = [(entry.start + start, entry.start + stop)
                     for start, stop in list_played_spans(db, entry.playable)]
    covered = _within(window, channel_spans)
    return Coverage(covered, tuple(_missing(window, covered)))
