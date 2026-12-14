"""Offline source transform. No connection or DDL. Require review on source drift."""
from hashlib import md5

SPEC = {
    'radar42_tick': ('4665f692da8194b3cd81ea14927e49e3','dispatched_at',1),
    'radar19_cloud_tick': ('eb4f7b4bf404ed3317b8c910cddc4635','queued_at',2)
}


def predicate(field):
    if field not in ('dispatched_at','queued_at'):
        raise ValueError('field')
    return (f'n.id=f.request_id AND f.{field} >= pg_postmaster_start_time() '
            f'AND n.created >= f.{field} AND n.created <= clock_timestamp()')


def candidate(name, source):
    digest, field, count = SPEC[name]
    if md5(source.encode()).hexdigest() != digest:
        raise ValueError('changed function')
    marker='net._http_response n '
    if source.count(marker)!=count:
        raise ValueError('unexpected receipt count')
    for prefix in ('where','on'):
        old=marker+prefix+' n.id=f.request_id'
        source=source.replace(old,marker+prefix+' ('+predicate(field)+')')
    if source.count(predicate(field))!=count:
        raise ValueError('unrecognized SQL')
    return source
