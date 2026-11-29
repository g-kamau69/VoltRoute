"""Fetch OSM snapshots and replay staged data. No station deletions."""
import argparse
import json
import math
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.database import engine
from app.models.energy_station import EnergyStation, InfrastructureSyncRun
from app.models.infrastructure_raw_record import InfrastructureRawRecord

BBOX = '-1.50,36.55,-1.10,37.10'
QUERY = f'''[out:json][timeout:60];
(nwr["amenity"="charging_station"]({BBOX});
nwr["charging_station:battery_swapping"~"^(yes|only)$"]({BBOX});
nwr["amenity"~"^(battery_swap|battery_swapping)$"]({BBOX});
nwr["vending"~"(^|;)battery_swap(;|$)"]({BBOX}););
out center;'''
ENDPOINTS = ('https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter')
LIMIT = 20_000_000
LOCK = 81715001


def log(message):
    print(f'[Infrastructure] {message}', flush=True)


def fetch():
    failures = []
    for attempt in range(2):
        for endpoint in ENDPOINTS:
            log(f'Connecting to {endpoint}')
            request = Request(endpoint, data=urlencode({'data': QUERY}).encode(), headers={
                'User-Agent': os.getenv('VOLTROUTE_OSM_USER_AGENT', 'VoltRoute academic explorer/1.0'),
                'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'}, method='POST')
            try:
                with urlopen(request, timeout=90) as response:
                    raw = response.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    raise ValueError('Response too large')
                payload = json.loads(raw)
                if not isinstance(payload, dict) or payload.get('remark') or not isinstance(payload.get('elements'), list):
                    raise ValueError('Invalid or incomplete response')
                return endpoint, payload
            except HTTPError as exc:
                if exc.code not in (408, 500, 502, 503, 504):
                    raise RuntimeError(f'HTTP {exc.code}; stopping discovery (respect rate limits)') from exc
                failures.append(f'{endpoint}: HTTP {exc.code}')
            except (URLError, OSError, ValueError) as exc:
                failures.append(f'{endpoint}: {exc}')
            log(failures[-1])
            time.sleep(5)
        if attempt == 0:
            time.sleep(30)
    raise RuntimeError('All endpoints failed: ' + '; '.join(failures))


def normalize(element, seen_at):
    if not isinstance(element, dict):
        return None
    tags = element.get('tags')
    if not isinstance(tags, dict):
        return None
    amenity = tags.get('amenity')
    swap_tag = tags.get('charging_station:battery_swapping')
    swap = swap_tag in ('yes', 'only') or amenity in ('battery_swap', 'battery_swapping') or 'battery_swap' in str(tags.get('vending', '')).split(';')
    charging = amenity == 'charging_station' and swap_tag != 'only'
    if not (swap or charging):
        return None
    kind = 'both' if swap and charging else 'swap' if swap else 'charging'
    typ, ident = element.get('type'), element.get('id')
    if typ not in ('node', 'way', 'relation') or type(ident) is not int or ident <= 0:
        return None
    coords = element if typ == 'node' else element.get('center')
    if not isinstance(coords, dict):
        return None
    lat, lon = coords.get('lat'), coords.get('lon')
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (lat, lon)):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    def label(key):
        value = tags.get(key)
        return value.strip() or None if isinstance(value, str) else None
    provider = label('operator') or label('brand')
    return dict(osm_type=typ, osm_id=str(ident), name=label('name') or provider or 'Unnamed mapped station',
                provider=provider, station_type=kind, latitude=lat, longitude=lon,
                opening_hours=label('opening_hours'), access=label('access'), last_seen_at=seen_at, present_in_source=True)


def synchronize(replay=None):
    # Session-level lock survives the staging commit; release in finally.
    with engine.connect() as connection:
        if not connection.scalar(text('SELECT pg_try_advisory_lock(:id)'), {'id': LOCK}):
            log('Another synchronization is running'); return
        connection.commit()
        try:
            with Session(bind=connection) as db:
                if replay is None:
                    endpoint, payload = fetch()
                    snapshot = InfrastructureRawRecord(source='osm', endpoint=endpoint, region=BBOX,
                        fetched_at=datetime.now(timezone.utc), license='ODbL-1.0',
                        attribution='© OpenStreetMap contributors', payload=payload)
                    db.add(snapshot)
                    db.flush()
                    snapshot_id = snapshot.id
                    db.commit()
                else:
                    snapshot_id = replay
                snapshot = db.get(InfrastructureRawRecord, snapshot_id)
                if snapshot is None or snapshot.source != 'osm':
                    raise ValueError('OSM snapshot not found')
                log(f'Processing staged snapshot {snapshot_id}')
                records = {}
                rejected = 0
                for element in snapshot.payload['elements']:
                    row = normalize(element, snapshot.fetched_at)
                    if row is None:
                        rejected += 1
                    else:
                        records[(row['osm_type'], row['osm_id'])] = row
                log(f'{len(records)} unique candidates; {rejected} rejected')
                applied = 0
                for row in records.values():
                    stmt = insert(EnergyStation).values(**row)
                    # Older snapshots cannot overwrite newer observations.
                    result = db.execute(stmt.on_conflict_do_update(index_elements=['osm_type','osm_id'], set_=row,
                        where=EnergyStation.last_seen_at <= row['last_seen_at']))
                    applied += result.rowcount
                # Preserve absent records: disappearance is not proof of closure.
                if replay is None and records:
                    db.add(InfrastructureSyncRun(completed_at=datetime.now(timezone.utc), station_count=len(records)))
                db.commit()
                log(f'Applied {applied} records; previous locations retained. Snapshot ID: {snapshot_id}')
        finally:
            connection.rollback()
            connection.execute(text('SELECT pg_advisory_unlock(:id)'), {'id': LOCK})
            connection.commit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--replay', type=int, help='Reprocess a stored OSM snapshot without a network request')
    args = parser.parse_args()
    try:
        synchronize(args.replay)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:
        log(f'Failed: {exc}')
        raise SystemExit(1)
