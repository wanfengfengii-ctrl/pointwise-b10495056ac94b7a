from dataclasses import asdict, dataclass

from station.program.dispatch import DispatchSlice


@dataclass(frozen=True)
class Contribution:
    track: int
    occurrence_id: str
    version: int
    source_beat: int


@dataclass(frozen=True)
class MixFrame:
    beat: int
    sample: int
    contributions: tuple[Contribution, ...]

    def to_dict(self):
        return {'beat': self.beat, 'sample': self.sample,
                'contributions': [asdict(item) for item in self.contributions]}

    @classmethod
    def from_record(cls, record):
        return cls(record['beat'], record['sample'],
                   tuple(Contribution(**item) for item in record['contributions']))


def mix_frames(slices: tuple[DispatchSlice, ...], start, stop):
    samples = [0] * (stop - start)
    contributions = [[] for _ in samples]
    for clip in sorted(slices, key=lambda item: item.track):
        if clip.gain == 0:
            continue
        for beat in range(max(start, clip.start), min(stop, clip.stop)):
            offset = beat - clip.start
            index = beat - start
            samples[index] += clip.pcm[offset] * clip.gain
            contributions[index].append(Contribution(clip.track, clip.occurrence_id,
                                                     clip.version, clip.source_start + offset))
    return tuple(MixFrame(start + index, sample, tuple(contributions[index]))
                 for index, sample in enumerate(samples))
