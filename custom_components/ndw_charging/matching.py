"""Pure Python parsing and conservative station reconciliation."""
from datetime import datetime, timezone
from math import radians, sin, cos, asin, sqrt, isfinite
import re
from uuid import uuid4


def timestamp(value):
    try:
        d = datetime.fromtimestamp(float(value), timezone.utc) if isinstance(value, (int, float)) else datetime.fromisoformat(value.replace('Z', '+00:00'))
        return d.astimezone(timezone.utc).isoformat() if d.tzinfo else None
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        return None


def normalize(address):
    s = ' '.join(address.casefold().split())
    m = re.fullmatch(r'(\d+\w?) (.+)', s)
    return f'{m[2]} {m[1]}' if m else s


def distance(a, b):
    x, y = map(radians, a); u, v = map(radians, b)
    h = sin((v-y)/2)**2 + cos(y)*cos(v)*sin((u-x)/2)**2
    return 12742000 * asin(sqrt(min(1, h)))


def parse(payload):
    if not isinstance(payload, dict) or payload.get('type') != 'FeatureCollection' or not isinstance(payload.get('features'), list):
        raise ValueError('Invalid NDW FeatureCollection')
    result = {}
    for f in payload['features']:
        try:
            p = f['properties']; x, y = f['geometry']['coordinates'][:2]; x, y = float(x), float(y)
            if not (isfinite(x) and isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90):
                continue
            ident = f['id']; address = p['address']
            if not isinstance(ident,str) or not ident or not isinstance(address,str) or not address.strip():
                continue
            groups = p.get('availabilities') or []
            valid = isinstance(groups,list) and bool(groups) and all(isinstance(g,dict) and type(g.get('available')) is int and type(g.get('total')) is int and 0 <= g['available'] <= g['total'] for g in groups)
            total = sum(g['total'] for g in groups) if valid else None
            available = sum(g['available'] for g in groups) if valid else None
            if not total: available = None
            result[ident] = dict(ndw_id=ident,address=address,coordinates=[x,y],operator=p.get('operator_name'),cpo_id=p.get('cpo_id'),last_updated=timestamp(p.get('last_updated')),available=available,total=total,availabilities=groups)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
    if payload['features'] and not result:
        raise ValueError('No valid NDW objects in nonempty response')
    return result


def new_station(f):
    return dict(uid=uuid4().hex,name=normalize(f['address']).title(),address=f['address'],coordinates=f['coordinates'],ndw_id=f['ndw_id'],previous_ndw_ids=[],selected=False,excluded=False)


def reconcile(records, features, automatic=False):
    """Never merge ambiguous matches; reserve known IDs across all records."""
    live = {}; used = set(); reserved = {r['ndw_id'] for r in records.values()}
    for uid,r in records.items():
        candidates = [f for f in features.values() if normalize(f['address']) == normalize(r['address']) and distance(f['coordinates'],r['coordinates']) <= 10 and (f['ndw_id'] == r['ndw_id'] or f['ndw_id'] not in reserved)]
        current = features.get(r['ndw_id'])
        if current and distance(current['coordinates'],r['coordinates']) <= 10:
            choice = current
            # Only replace an existing ID on exact location, different operator and newer timestamp.
            alternatives = [f for f in candidates if f['coordinates'] == current['coordinates'] and f['cpo_id'] != current['cpo_id'] and f['last_updated'] and f['available'] is not None and f['last_updated'] > (current['last_updated'] or '')]
            if len(alternatives)==1: choice=alternatives[0]
        else:
            exact = [f for f in candidates if f['coordinates']==r['coordinates']]
            pool = exact or candidates
            choice = pool[0] if len(pool)==1 else None
        if choice and choice['ndw_id'] not in used:
            ident=choice['ndw_id']
            # A candidate must not also match a different stored station.
            if ident != r['ndw_id'] and any(other != uid and normalize(o['address'])==normalize(choice['address']) and distance(o['coordinates'],choice['coordinates'])<=10 for other,o in records.items()):
                continue
            if ident != r['ndw_id']:
                r['previous_ndw_ids']=list(dict.fromkeys(r['previous_ndw_ids']+[r['ndw_id']]))
                r['ndw_id']=ident
            live[uid]=choice; used.add(ident)
            # Ignore exact co-located alternate operator records, not same-operator duplicates.
            used.update(f['ndw_id'] for f in candidates if f['coordinates']==choice['coordinates'] and f['cpo_id']!=choice['cpo_id'])
    for ident,f in sorted(features.items(), key=lambda item: (item[1]["available"] is not None, item[1]["last_updated"] or ""), reverse=True):
        if ident in used or ident in reserved: continue
        # Do not create a duplicate when a stored station is an ambiguous possible match.
        if any(normalize(r['address'])==normalize(f['address']) and distance(r['coordinates'],f['coordinates'])<=10 and r['uid'] not in live for r in records.values()): continue
        r=new_station(f); r['selected']=automatic; records[r['uid']]=r; live[r['uid']]=f; used.add(ident)
        used.update(g['ndw_id'] for g in features.values() if g['coordinates']==f['coordinates'] and normalize(g['address'])==normalize(f['address']) and g['cpo_id']!=f['cpo_id'])
    return live
