from dataclasses import dataclass

from station.air.ledger import PlayedSegment
from station.air.mix import MixFrame


@dataclass(frozen=True)
class AirReport:
    playable: int
    batch: str
    frames: tuple[MixFrame, ...]

    def to_dict(self):
        return {'playable': self.playable, 'batch': self.batch,
                'frames': [frame.to_dict() for frame in self.frames]}


def build_air_report(playable, batch, segments: tuple[PlayedSegment, ...]):
    return AirReport(playable, batch, tuple(frame for segment in segments for frame in segment.frames))
