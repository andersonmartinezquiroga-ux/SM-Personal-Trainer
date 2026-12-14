#!/bin/bash
set -euo pipefail
export PATH="$(pg_config --bindir):$PATH" PGHOST="$(mktemp -d)"
unset PGPORT PGDATABASE PGSERVICE PGUSER PGPASSWORD
initdb -D "$PGHOST/db" --auth-local=peer --auth-host=reject --no-locale -E UTF8 >/dev/null
start(){ pg_ctl -D "$PGHOST/db" -o "-k $PGHOST -h ''" -l "$PGHOST/db.log" -w start; }
start
trap 'pg_ctl -D "$PGHOST/db" -m fast stop' EXIT
createdb sjm058_lab
sql(){ psql -XqAt -v ON_ERROR_STOP=1 sjm058_lab "$@"; }
sql <<'SQL'
CREATE SCHEMA lab058;
CREATE UNLOGGED SEQUENCE lab058.transport_id;
CREATE TABLE lab058.receipts(request_id bigint PRIMARY KEY);
CREATE TABLE lab058.pending(id bigint);
INSERT INTO lab058.receipts VALUES (1),(24),(200009);
SELECT setval('lab058.transport_id',200009);
CHECKPOINT;
SQL
pg_ctl -D "$PGHOST/db" -m immediate -w stop
start
test "$(sql -c 'select last_value from lab058.transport_id')" = 1
sql -c 'insert into lab058.pending values (1)'
if sql -f epoch_floor058.sql 2>"$PGHOST/blocked"; then exit 1; fi
grep -q 'not an empty isolated transport' "$PGHOST/blocked"
# Replace synthetic pending fixture with completed state, preserving history.
sql -c 'alter table lab058.pending rename to confirmed; create table lab058.pending(id bigint)'
sql -f epoch_floor058.sql
sql -f epoch_floor058.sql
test "$(sql -c "select nextval('lab058.transport_id')")" = 200010
sql -f epoch_floor058.sql
test "$(sql -c "select nextval('lab058.transport_id')")" = 200011
test "$(sql -c 'select count(*) from lab058.receipts')" = 3
echo 'PASS PostgreSQL crash 200009 -> 1, pending blocked, 200010 then 200011, history preserved'
