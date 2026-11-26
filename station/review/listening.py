from station.contract import StationError, span


def require_listening_range(segments, window):
    start, stop = span(window, 'window')
    cursor = start
    for segment in segments:
        if segment.stop <= cursor:
            continue
        if segment.start > cursor:
            break
        cursor = min(segment.stop, stop)
        if cursor == stop:
            return start, stop
    raise StationError('unplayed_range', 'window is outside committed audio for this batch', 416)


def read_played_audio(segments, window):
    start, stop = require_listening_range(segments, window)
    pcm = []
    for segment in segments:
        left = max(start, segment.start)
        right = min(stop, segment.stop)
        if left < right:
            pcm.extend(frame.sample for frame in segment.frames[left - segment.start:right - segment.start])
    return {'range': [start, stop], 'pcm': pcm}
