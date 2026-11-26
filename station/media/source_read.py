from station.contract import StationError, key, span
from station.media.catalog import find_version


def validate_source_range(asset, source):
    return span(source, 'source', limit=asset.beats, code='invalid_source_range')


def read_source(db, version, source):
    version = key(version, 'version')
    asset = find_version(db, version)
    if asset is None:
        raise StationError('unknown_version', 'asset version does not exist', 404)
    start, stop = validate_source_range(asset, source)
    return asset.pcm[start:stop]
