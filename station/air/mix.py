from dataclasses import asdict, dataclass

from station.program.dispatch import DispatchSlice


@dataclass(frozen=True)
class Contribution:
    track: int
    occurrence_id: str
    version: int
    source_beat: int
    playable: int | None = None

    def to_dict(self):
        result = asdict(self)
        if self.playable is None:
            result.pop('playable')
        return result


@dataclass(frozen=True)
class MixFrame:
    beat: int
    sample: int
    contributions: tuple[Contribution, ...]
    channel_beat: int | None = None

    def to_dict(self):
        result = {'beat': self.beat}
        if self.channel_beat is not None:
            result['channel_beat'] = self.channel_beat
        result['sample'] = self.sample
        result['contributions'] = [item.to_dict() for item in self.contributions]
        return result

    @classmethod
    def from_record(cls, record):
        return cls(record['beat'], record['sample'],
                   tuple(Contribution(**item) for item in record['contributions']),
                   record.get('channel_beat'))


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
                                                     clip.version, clip.source_start + offset,
                                                     getattr(clip, 'playable', None)))
    return tuple(MixFrame(start + index, sample, tuple(contributions[index]))
                 for index, sample in enumerate(samples))
