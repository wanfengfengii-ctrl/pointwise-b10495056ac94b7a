import json
from dataclasses import dataclass


@dataclass(frozen=True)
class AssetVersion:
    asset: str
    version: int
    beats: int
    pcm: tuple[int, ...]
    retired: bool

    def to_dict(self):
        return {'asset': self.asset, 'version': self.version,
                'beats': self.beats, 'retired': self.retired}


def init_catalog(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS asset_versions (
            version INTEGER PRIMARY KEY,
            asset TEXT NOT NULL UNIQUE,
            beats INTEGER NOT NULL CHECK (beats > 0),
            pcm TEXT NOT NULL,
            retired INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0, 1))
        )
    ''')


def _asset_version(row):
    if row is None:
        return None
    return AssetVersion(row['asset'], row['version'], row['beats'],
                        tuple(json.loads(row['pcm'])), bool(row['retired']))


def find_asset(db, asset):
    row = db.execute('SELECT * FROM asset_versions WHERE asset = ?', (asset,)).fetchone()
    return _asset_version(row)


def find_version(db, version):
    row = db.execute('SELECT * FROM asset_versions WHERE version = ?', (version,)).fetchone()
    return _asset_version(row)


def store_version(db, asset, pcm):
    cursor = db.execute(
        'INSERT INTO asset_versions (asset, beats, pcm) VALUES (?, ?, ?)',
        (asset, len(pcm), json.dumps(pcm)))
    return AssetVersion(asset, cursor.lastrowid, len(pcm), pcm, False)


def set_retired(db, version):
    db.execute('UPDATE asset_versions SET retired = 1 WHERE version = ?', (version,))
    return find_version(db, version)
