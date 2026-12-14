"""Dedicated disposable PostgreSQL database only, local peer identity."""
import secrets
import tempfile
import psycopg
from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
from vault058 import Vault
from epoch058 import predicate

if not __debug__: raise RuntimeError('assertions required')
key=secrets.token_bytes(32)
vault=Vault(key)
def connect():
    return psycopg.connect('dbname=sjm058_lab host='+__import__('os').environ['PGHOST']+' connect_timeout=5')

with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
    src=SQLCipherPrivateChatMemory(one,key)
    src.remember('b'*32,'lab question','lab answer',consent=True)
    blob=vault.export(src,consent=True)
    with connect() as db:
        db.execute('CREATE TABLE vault058(owner_id text,snapshot_id text,sealed bytea NOT NULL,PRIMARY KEY(owner_id,snapshot_id))')
        digest=vault.archive(db.cursor(),blob,consent=True)
    with connect() as db:
        assert vault.archive(db.cursor(),blob,consent=True)==digest
        assert db.execute('SELECT count(*) FROM vault058').fetchone()==(1,)
        sealed=vault.retrieve(db.cursor(),digest,consent=True)
        dst=SQLCipherPrivateChatMemory(two,key)
        assert vault.restore(dst,sealed,consent=True)==1
        assert dst.read('b'*32)==src.read('b'*32)
        print('PASS SQLCipher PostgreSQL reconnect dedup restore')
        for field in ['queued_at','dispatched_at']:
            sql=f"""WITH f AS (SELECT 4 AS request_id,pg_postmaster_start_time()+%s*interval '1 millisecond' AS {field}),
            n AS (SELECT %s::integer AS id, pg_postmaster_start_time()+%s*interval '1 millisecond' AS created)
            SELECT EXISTS(SELECT FROM f JOIN n ON {predicate(field)})"""
            for a,b,c,expected in [(1,4,2,True),(-1,4,2,False),(2,4,1,False),(1,5,2,False),(1,4,None,False),(1,4,999999999,False)]:
                assert db.execute(sql,(a,b,c)).fetchone()==(expected,)
        print('PASS PostgreSQL epoch cases=12')
