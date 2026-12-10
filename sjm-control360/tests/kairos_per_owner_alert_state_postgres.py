#!/usr/bin/env python3
"""Isolated PostgreSQL 17 acceptance tests for KAIRÓS per-owner alert reads."""
from __future__ import annotations
import hashlib, json, pathlib, threading, traceback, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import psycopg
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
CANDIDATE = ROOT / "sjm-control360/sql/candidates/20261210_kairos_per_owner_alert_state.sql"
ROLLBACK = ROOT / "sjm-control360/sql/rollback/20261210_kairos_per_owner_alert_state_rollback.sql"
REPORT = ROOT / "sjm-control360/evidence/kairos-per-owner-alert-state.json"
DB, ROLE = "sjm_kairos_owner_alert_preflight", "authenticated"
USERS = {
    "a": uuid.UUID("11111111-1111-4111-8111-111111111111"),
    "b": uuid.UUID("22222222-2222-4222-8222-222222222222"),
    "bad": uuid.UUID("33333333-3333-4333-8333-333333333333"),
}
SESSIONS = {
    "a": uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
    "b": uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
    "bad": uuid.UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc"),
}
checks, failure = [], None
admin = conn = None
database_created = role_created = database_dropped = False

def check(name, passed, detail=None):
    checks.append({"name": name, "passed": bool(passed), "detail": detail})
    if not passed:
        raise AssertionError(f"{name}: {detail}")

def event(result, event_id):
    return next((x for x in result if x["id"] == event_id), None)

def call_as(user_key, viewed=None, session_override=None):
    with psycopg.connect(dbname=DB, autocommit=True, row_factory=dict_row) as c:
        with c.transaction():
            c.execute("SET LOCAL ROLE authenticated")
            uid = str(USERS[user_key])
            sid = str(session_override or SESSIONS[user_key])
            c.execute("SELECT pg_catalog.set_config('request.jwt.claim.sub',%s,true)", (uid,))
            c.execute("SELECT pg_catalog.set_config('request.jwt.claims',%s,true)",
                      (json.dumps({"sub":uid,"session_id":sid}),))
            return c.execute(
                "SELECT public.sjm_kairos_ui_alert_v1(%s) AS result", (viewed,)
            ).fetchone()["result"]

def fixture(c):
    c.execute("CREATE SCHEMA auth AUTHORIZATION postgres")
    c.execute("CREATE SCHEMA sjm_ops AUTHORIZATION postgres")
    c.execute("CREATE SCHEMA extensions AUTHORIZATION postgres")
    c.execute("CREATE EXTENSION pgcrypto WITH SCHEMA extensions")
    c.execute("CREATE TABLE auth.users(id uuid PRIMARY KEY,email text NOT NULL,email_confirmed_at timestamptz)")
    c.execute("CREATE TABLE auth.sessions(id uuid PRIMARY KEY,user_id uuid NOT NULL REFERENCES auth.users(id),not_after timestamptz)")
    c.execute("""
      CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE SET search_path TO ''
      AS $$ SELECT NULLIF(pg_catalog.current_setting('request.jwt.claim.sub',true),'')::uuid $$
    """)
    c.execute("""
      CREATE FUNCTION auth.jwt() RETURNS jsonb LANGUAGE sql STABLE SET search_path TO ''
      AS $$ SELECT COALESCE(NULLIF(pg_catalog.current_setting('request.jwt.claims',true),'')::jsonb,'{}'::jsonb) $$
    """)
    c.execute("GRANT USAGE ON SCHEMA auth TO authenticated")
    c.execute("GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated")
    c.execute("GRANT EXECUTE ON FUNCTION auth.jwt() TO authenticated")
    c.execute("CREATE TABLE sjm_ops.kairos_mentor_allowed_v1(email_sha256 text PRIMARY KEY CHECK(pg_catalog.length(email_sha256)=64))")
    c.execute("""
      CREATE TABLE sjm_ops.c360_news_reviewed_message_v1(
        gmail_id text PRIMARY KEY,event_key text NOT NULL,classification text NOT NULL,
        reviewed_at timestamptz NOT NULL DEFAULT pg_catalog.now(),evidence_note text NOT NULL,
        alert_state text NOT NULL DEFAULT 'not_required',kairos_empresa text,
        kairos_resultado text,kairos_accion text,kairos_fecha timestamptz,kairos_vence timestamptz,
        CHECK(alert_state IN ('not_required','pending','reported','owner_seen','resolved','expired')),
        CHECK(classification IN ('irrelevant','non_material','material','priority','duplicate'))
      )
    """)
    c.execute("""
      CREATE TABLE sjm_ops.kairos_ui_seen_v1(
        titular uuid NOT NULL,evento text NOT NULL,fecha timestamptz DEFAULT pg_catalog.now(),
        PRIMARY KEY(titular,evento)
      )
    """)
    c.execute("ALTER TABLE sjm_ops.c360_news_reviewed_message_v1 ENABLE ROW LEVEL SECURITY")
    c.execute("ALTER TABLE sjm_ops.kairos_ui_seen_v1 ENABLE ROW LEVEL SECURITY")
    c.execute("""
      CREATE FUNCTION public.sjm_c360_mobile_read_v1() RETURNS jsonb
      LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $$
      DECLARE u uuid:=auth.uid(); sid text:=auth.jwt()->>'session_id';
      BEGIN
        IF u IS NULL OR sid IS NULL
          OR NOT EXISTS(SELECT 1 FROM auth.sessions s WHERE s.user_id=u AND s.id::text=sid
                         AND (s.not_after IS NULL OR s.not_after>pg_catalog.now()))
          OR NOT EXISTS(SELECT 1 FROM auth.users x JOIN sjm_ops.kairos_mentor_allowed_v1 a
             ON a.email_sha256=pg_catalog.encode(extensions.digest(pg_catalog.lower(pg_catalog.btrim(x.email)),'sha256'),'hex')
             WHERE x.id=u AND x.email_confirmed_at IS NOT NULL)
        THEN RAISE EXCEPTION 'Cuenta o sesion no autorizada' USING ERRCODE='28000'; END IF;
        RETURN pg_catalog.jsonb_build_object('ok',true);
      END $$;
    """)
    c.execute("REVOKE ALL ON FUNCTION public.sjm_c360_mobile_read_v1() FROM PUBLIC")
    c.execute("GRANT EXECUTE ON FUNCTION public.sjm_c360_mobile_read_v1() TO authenticated")
    # Exact pre-fix live function body: used only as a synthetic migration baseline.
    c.execute("""
      CREATE FUNCTION public.sjm_kairos_ui_alert_v1(visto text DEFAULT NULL::text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
      AS $function$
      declare u uuid:=auth.uid(); res jsonb;
      begin
      perform public.sjm_c360_mobile_read_v1();
      if u is null then raise exception 'Sesión requerida'; end if;
      if visto is not null then
      perform 1 from sjm_ops.c360_news_reviewed_message_v1 where gmail_id=visto and classification='priority' and alert_state in ('pending','reported','owner_seen') and (alert_state='owner_seen' or kairos_vence is null or kairos_vence>clock_timestamp()) for update;
      if not found then raise exception 'Evento no disponible';end if;
      insert into sjm_ops.kairos_ui_seen_v1(titular,evento) values(u,visto) on conflict do nothing;
      update sjm_ops.c360_news_reviewed_message_v1 set alert_state='owner_seen' where gmail_id=visto and alert_state in ('pending','reported');
      end if;
      select coalesce(jsonb_agg(jsonb_build_object('id',gmail_id,'vence',kairos_vence,'urgente',(event_key like 'urgente:%' or (kairos_vence is not null and kairos_vence between now() and now()+interval '48 hours')),'empresa',coalesce(kairos_empresa,'Correo prioritario'),'resultado',coalesce(kairos_resultado,'Revisar mensaje verificado'),'accion',coalesce(kairos_accion,'Abrir correo original'),'url','https://mail.google.com/mail/u/0/#all/'||gmail_id,'fecha',coalesce(kairos_fecha,reviewed_at),'visto',seen,'vigente',not seen and (kairos_vence is null or kairos_vence>now())) order by seen,kairos_vence nulls last,reviewed_at desc),'[]'::jsonb) into res from (select n.*,alert_state='owner_seen' or exists(select 1 from sjm_ops.kairos_ui_seen_v1 s where s.titular=u and s.evento=n.gmail_id) seen from sjm_ops.c360_news_reviewed_message_v1 n where classification='priority' and alert_state in ('pending','reported','owner_seen') and gmail_id ~ '^[a-fA-F0-9]+$' and (kairos_vence is null or kairos_vence>now() or gmail_id=visto)) q;
      return res;end $function$
    """)
    c.execute("REVOKE ALL ON FUNCTION public.sjm_kairos_ui_alert_v1(text) FROM PUBLIC")
    c.execute("GRANT EXECUTE ON FUNCTION public.sjm_kairos_ui_alert_v1(text) TO authenticated")

    now = datetime.now(timezone.utc)
    emails = {"a":"owner-a@example.invalid","b":"owner-b@example.invalid","bad":"owner-c@example.invalid"}
    for key,email in emails.items():
        c.execute("INSERT INTO auth.users VALUES(%s,%s,%s)",(USERS[key],email,now))
        c.execute("INSERT INTO auth.sessions VALUES(%s,%s,%s)",(SESSIONS[key],USERS[key],now+timedelta(days=1)))
        if key != "bad":
            digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
            c.execute("INSERT INTO sjm_ops.kairos_mentor_allowed_v1 VALUES(%s)",(digest,))

    rows = [
      ("aabbcc001","normal:pending","priority","pending",now+timedelta(days=1)),
      ("aabbcc002","normal:legacy","priority","owner_seen",now+timedelta(days=1)),
      ("aabbcc003","normal:expired","priority","pending",now-timedelta(hours=1)),
      ("aabbcc004","normal:concurrent","priority","reported",now+timedelta(days=1)),
      ("aabbcc005","normal:irrelevant","irrelevant","pending",now+timedelta(days=1)),
    ]
    for gid,key,classification,state,expires in rows:
        c.execute("""
          INSERT INTO sjm_ops.c360_news_reviewed_message_v1
            (gmail_id,event_key,classification,evidence_note,alert_state,kairos_empresa,kairos_vence)
          VALUES(%s,%s,%s,'synthetic fixture',%s,'Synthetic company',%s)
        """,(gid,key,classification,state,expires))
    c.execute("INSERT INTO sjm_ops.kairos_ui_seen_v1(titular,evento) VALUES(%s,'aabbcc003')",(USERS["a"],))

try:
    check("candidate migration file exists",CANDIDATE.is_file(),str(CANDIDATE))
    sql = CANDIDATE.read_text(encoding="utf-8")
    check("single-owner rollback artifact exists",ROLLBACK.is_file(),str(ROLLBACK))
    rollback_sql = ROLLBACK.read_text(encoding="utf-8")
    admin = psycopg.connect(dbname="postgres",autocommit=True,row_factory=dict_row)
    role_exists = admin.execute("SELECT EXISTS(SELECT 1 FROM pg_catalog.pg_roles WHERE rolname=%s)",(ROLE,)).fetchone()["exists"]
    check("ephemeral authenticated role is not pre-existing",not role_exists,role_exists)
    admin.execute(f"CREATE ROLE {ROLE} NOLOGIN")
    role_created = True
    admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {DB} TEMPLATE template0")
    database_created = True
    conn = psycopg.connect(dbname=DB,autocommit=True,row_factory=dict_row)
    fixture(conn)
    major = conn.execute("SELECT current_setting('server_version_num')::int/10000 AS major").fetchone()["major"]
    check("disposable database is PostgreSQL 17",major==17,major)
    conn.execute(sql,prepare=False)

    meta = conn.execute("""
      SELECT p.proowner::regrole::text AS owner,p.prosecdef,p.proconfig,p.proacl::text AS acl,p.prosrc
      FROM pg_catalog.pg_proc p WHERE p.oid='public.sjm_kairos_ui_alert_v1(text)'::regprocedure
    """).fetchone()
    grants = conn.execute("""
      SELECT pg_catalog.has_function_privilege('authenticated','public.sjm_kairos_ui_alert_v1(text)','EXECUTE') AS auth_exec,
             EXISTS(SELECT 1 FROM pg_catalog.pg_proc p CROSS JOIN LATERAL pg_catalog.aclexplode(
               COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))) a
               WHERE p.oid='public.sjm_kairos_ui_alert_v1(text)'::regprocedure AND a.grantee=0) AS public_exec
    """).fetchone()
    check("migration preserves owner, SECURITY DEFINER, locked search_path and RPC ACL",
          meta["owner"]=="postgres" and meta["prosecdef"] is True
          and 'search_path=""' in (meta["proconfig"] or [])
          and grants["auth_exec"] is True and grants["public_exec"] is False,
          {"owner":meta["owner"],"security_definer":meta["prosecdef"],"config":meta["proconfig"],"acl":meta["acl"],"grants":grants})
    check("new function never updates shared message alert_state",
          "update sjm_ops.c360_news_reviewed_message_v1" not in meta["prosrc"].lower(),meta["prosrc"])

    table_state = conn.execute("""
      SELECT count(*) FILTER(WHERE a.grantee<>c.relowner) AS non_owner_grants,
             bool_and(c.relrowsecurity) AS rls_enabled
      FROM pg_catalog.pg_class c CROSS JOIN LATERAL pg_catalog.aclexplode(
        COALESCE(c.relacl,pg_catalog.acldefault('r',c.relowner))) a
      WHERE c.oid IN ('sjm_ops.c360_news_reviewed_message_v1'::regclass,'sjm_ops.kairos_ui_seen_v1'::regclass)
    """).fetchone()
    check("private alert tables retain RLS and owner-only grants",
          table_state["non_owner_grants"]==0 and table_state["rls_enabled"] is True,table_state)

    a0,b0=call_as("a"),call_as("b")
    check("both authorized owners initially see the same alert as unread",
          event(a0,"aabbcc001")["visto"] is False and event(b0,"aabbcc001")["visto"] is False)
    check("legacy global owner_seen is not inherited as a read receipt",
          event(a0,"aabbcc002")["visto"] is False and event(b0,"aabbcc002")["visto"] is False)
    check("expired unseen alert is excluded",
          event(a0,"aabbcc003") is None and event(b0,"aabbcc003") is None)

    a1=call_as("a","aabbcc001")
    b1=call_as("b")
    shared=conn.execute("SELECT alert_state FROM sjm_ops.c360_news_reviewed_message_v1 WHERE gmail_id='aabbcc001'").fetchone()["alert_state"]
    check("owner A acknowledgement marks only A as seen; shared state remains pending",
          event(a1,"aabbcc001")["visto"] is True and event(b1,"aabbcc001")["visto"] is False and shared=="pending",
          {"A":event(a1,"aabbcc001"),"B":event(b1,"aabbcc001"),"shared_state":shared})
    b2=call_as("b","aabbcc001")
    a_repeat=call_as("a","aabbcc001")
    pairs=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_ui_seen_v1 WHERE evento='aabbcc001'").fetchone()["n"]
    check("owner B can acknowledge independently and repeated A acknowledgement is idempotent",
          event(b2,"aabbcc001")["visto"] is True and event(a_repeat,"aabbcc001")["visto"] is True and pairs==2,
          {"pair_rows":pairs})

    legacy_a=call_as("a","aabbcc002")
    legacy_b=call_as("b")
    legacy_state=conn.execute("SELECT alert_state FROM sjm_ops.c360_news_reviewed_message_v1 WHERE gmail_id='aabbcc002'").fetchone()["alert_state"]
    check("legacy owner_seen row becomes seen only for the acknowledging owner",
          event(legacy_a,"aabbcc002")["visto"] is True and event(legacy_b,"aabbcc002")["visto"] is False and legacy_state=="owner_seen")
    legacy_b_mark=call_as("b","aabbcc002")
    check("second owner can independently acknowledge legacy owner_seen row",
          event(legacy_b_mark,"aabbcc002")["visto"] is True)

    expired_a=call_as("a","aabbcc003")
    expired_item=event(expired_a,"aabbcc003")
    check("same owner can reopen own expired receipt but it remains not current",
          expired_item is not None and expired_item["visto"] is True and expired_item["vigente"] is False,expired_item)
    expired_b_denied=False
    try:
        call_as("b","aabbcc003")
    except psycopg.Error as exc:
        expired_b_denied="Evento no disponible" in str(exc)
    check("another owner cannot borrow a receipt to bypass expiry",expired_b_denied)

    barrier=threading.Barrier(2)
    def concurrent_ack(key):
        barrier.wait(timeout=10)
        return event(call_as(key,"aabbcc004"),"aabbcc004")["visto"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        concurrent=[pool.submit(concurrent_ack,"a"),pool.submit(concurrent_ack,"b")]
        concurrent_results=[f.result(timeout=30) for f in concurrent]
    concurrent_rows=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_ui_seen_v1 WHERE evento='aabbcc004'").fetchone()["n"]
    check("two owners acknowledging concurrently retain two independent receipts",
          all(concurrent_results) and concurrent_rows==2,{"results":concurrent_results,"rows":concurrent_rows})

    bad_denied=False
    try:
        call_as("bad")
    except psycopg.Error as exc:
        bad_denied="Cuenta o sesion no autorizada" in str(exc)
    check("authenticated but unallowlisted account is rejected",bad_denied)
    stale_denied=False
    try:
        call_as("a",session_override=uuid.uuid4())
    except psycopg.Error as exc:
        stale_denied="Cuenta o sesion no autorizada" in str(exc)
    check("mismatched or stale session is rejected",stale_denied)

    final_states=conn.execute("""
      SELECT gmail_id,alert_state FROM sjm_ops.c360_news_reviewed_message_v1
      WHERE gmail_id IN ('aabbcc001','aabbcc002','aabbcc004') ORDER BY gmail_id
    """).fetchall()
    check("all shared workflow states remain unchanged",
          final_states==[
            {"gmail_id":"aabbcc001","alert_state":"pending"},
            {"gmail_id":"aabbcc002","alert_state":"owner_seen"},
            {"gmail_id":"aabbcc004","alert_state":"reported"},
          ],final_states)

    receipts_before_rollback=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_ui_seen_v1").fetchone()["n"]
    multi_owner_rollback_blocked=False
    try:
        conn.execute(rollback_sql,prepare=False)
    except psycopg.Error as exc:
        multi_owner_rollback_blocked="exactly one authorized KAIRÓS owner" in str(exc)
        conn.execute("ROLLBACK")
    check("rollback fails closed while more than one owner is allowlisted",multi_owner_rollback_blocked)

    # Return the disposable fixture to a single authorized owner, then exercise
    # the exact rollback artifact. The per-owner receipt table must remain intact.
    email_b="owner-b@example.invalid"
    hash_b=hashlib.sha256(email_b.strip().lower().encode()).hexdigest()
    conn.execute("DELETE FROM sjm_ops.kairos_mentor_allowed_v1 WHERE email_sha256=%s",(hash_b,))
    conn.execute(rollback_sql,prepare=False)
    restored=conn.execute("""
      SELECT p.proowner::regrole::text AS owner,p.prosecdef,p.proconfig,p.proacl::text AS acl,
             p.prosrc,pg_catalog.obj_description(p.oid,'pg_proc') AS comment
      FROM pg_catalog.pg_proc p
      WHERE p.oid='public.sjm_kairos_ui_alert_v1(text)'::regprocedure
    """).fetchone()
    receipts_after_rollback=conn.execute("SELECT count(*) AS n FROM sjm_ops.kairos_ui_seen_v1").fetchone()["n"]
    check("single-owner rollback restores the captured original function and preserves receipts",
          restored["owner"]=="postgres" and restored["prosecdef"] is True
          and 'search_path=""' in (restored["proconfig"] or [])
          and "update sjm_ops.c360_news_reviewed_message_v1 set alert_state=" in restored["prosrc"].lower()
          and "alert_state='owner_seen' or exists" in restored["prosrc"].lower()
          and restored["comment"] is None
          and receipts_after_rollback==receipts_before_rollback,
          {"owner":restored["owner"],"security_definer":restored["prosecdef"],
           "config":restored["proconfig"],"acl":restored["acl"],
           "comment":restored["comment"],"receipts_before":receipts_before_rollback,
           "receipts_after":receipts_after_rollback})

except Exception as exc:
    failure={"type":type(exc).__name__,"message":str(exc),"traceback":traceback.format_exc()}
finally:
    if conn is not None:
        try: conn.close()
        except Exception: pass
    if admin is not None:
        try:
            if database_created:
                admin.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
                database_dropped=True
            if role_created:
                admin.execute(f"DROP ROLE IF EXISTS {ROLE}")
        except Exception as exc:
            failure=failure or {"type":type(exc).__name__,"message":str(exc),"cleanup_traceback":traceback.format_exc()}
        try: admin.close()
        except Exception: pass
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    report={
      "status":"passed" if failure is None and all(x["passed"] for x in checks) else "failed",
      "candidate_path":str(CANDIDATE.relative_to(ROOT)),
      "candidate_sha256":hashlib.sha256(CANDIDATE.read_bytes()).hexdigest() if CANDIDATE.exists() else None,
      "rollback_path":str(ROLLBACK.relative_to(ROOT)),
      "rollback_sha256":hashlib.sha256(ROLLBACK.read_bytes()).hexdigest() if ROLLBACK.exists() else None,
      "postgres_major":17,"assertions":checks,
      "passed":sum(x["passed"] for x in checks),"failed":sum(not x["passed"] for x in checks),
      "failure":failure,"ephemeral_database_dropped":database_dropped,"production_changed":False,
    }
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,ensure_ascii=False))
if failure is not None or any(not x["passed"] for x in checks):
    raise SystemExit(1)
