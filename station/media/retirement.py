from station.contract import StationError, identifier, key
from station.media.catalog import find_asset, find_version, set_retired


def retire_asset(db, asset):
    asset = identifier(asset, 'asset')
    current = find_asset(db, asset)
    if current is None:
        raise StationError('unknown_asset', 'asset does not exist', 404)
    return set_retired(db, current.version)


def require_active_version(db, version):
    version = key(version, 'version')
    current = find_version(db, version)
    if current is None:
        raise StationError('unknown_version', 'asset version does not exist', 404)
    if current.retired:
        raise StationError('asset_retired', 'asset version is retired for new placements', 409)
    return current
