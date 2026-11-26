from station.contract import MAX_BEATS, MAX_DB_INT, MIN_DB_INT, StationError, identifier, integer
from station.media.catalog import find_asset, store_version


def validate_pcm(pcm, beats):
    integer(beats, 'beats', 1, MAX_BEATS, 'invalid_pcm')
    if not isinstance(pcm, (list, tuple)) or len(pcm) != beats:
        raise StationError('invalid_pcm', 'PCM length must equal beats')
    return tuple(integer(value, 'pcm sample', MIN_DB_INT, MAX_DB_INT, 'invalid_pcm')
                 for value in pcm)


def ingest(db, asset, pcm, beats):
    asset = identifier(asset, 'asset')
    samples = validate_pcm(pcm, beats)
    existing = find_asset(db, asset)
    if existing is None:
        return store_version(db, asset, samples)
    if existing.pcm != samples:
        raise StationError('asset_conflict', 'asset already holds different PCM', 409)
    return existing
