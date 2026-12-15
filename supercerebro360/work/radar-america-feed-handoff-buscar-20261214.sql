CREATE OR REPLACE FUNCTION sjm_ops.radar_mundial_america_feed_handoff_v1()
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
DECLARE s record; b record; o bigint; w text; cycle_ref text; cycle_time text; result jsonb:='{}'::jsonb;
BEGIN
 IF NOT pg_catalog.pg_try_advisory_xact_lock(9063601498) THEN RETURN '{"status":"busy"}'; END IF;
 IF coalesce((SELECT pausa FROM sjm_ops.mando18_modo ORDER BY id DESC LIMIT 1),false) THEN RETURN '{"status":"paused"}'; END IF;
 FOR b IN SELECT * FROM (VALUES
 ('weloglobal',2,'https://api.lever.co/v0/postings/weloglobal?mode=json','matched_colombia_spanish','existing_excluded','coincidencias preliminares Colombia/español','ya existentes excluidas'),
 ('greenhouse-agency',2,'https://boards-api.greenhouse.io/v1/boards/agency/jobs?content=true','matched_location_title','excluded_profile_language','coincidencias preliminares por ubicación/título','exclusiones por señal de perfil/idioma'),
 ('rws',1,'https://api.lever.co/v0/postings/rws?mode=json','matched_colombia_spanish','existing_excluded','coincidencias preliminares Colombia/español','ya existentes excluidas')
 ) AS inputs(board,radar,source,match_key,excluded_key,match_label,excluded_label)
 LOOP
   BEGIN
   SELECT t.order_id INTO o FROM sjm_ops.radar_mundial_relevo_lote_v1('america') t WHERE t.radar_id=b.radar AND t.tarea IN ('buscar','siga') ORDER BY (t.tarea='buscar') DESC,t.last_at NULLS FIRST,t.order_id LIMIT 1;
   IF o IS NULL THEN w:='no_available_america_order';
   ELSE
    SELECT requested_at,last_result INTO s FROM sjm_ops.lever_discovery_cursor_v1
    WHERE board=b.board AND request_id IS NULL AND requested_at BETWEEN now()-interval '24 hours' AND now()
     AND last_result->>'status'='processed' AND last_result->>'submissions'='0'
     AND last_result->>'public_postings' ~ '^[0-9]{1,8}$'
     AND last_result->>b.match_key ~ '^[0-9]{1,8}$'
     AND last_result->>b.excluded_key ~ '^[0-9]{1,8}$' AND last_result->>'new_cases' ~ '^[0-9]{1,8}$';
    IF FOUND THEN
      cycle_time:=pg_catalog.to_char(s.requested_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS');
      cycle_ref:=b.source||'#radar-ciclo='||pg_catalog.to_char(s.requested_at AT TIME ZONE 'UTC','YYYYMMDD"T"HH24MISS.US"Z"');
      IF EXISTS(SELECT 1 FROM sjm_ops.mando18_avances a WHERE a.orden=o AND
       (a.referencia=cycle_ref OR (a.referencia=b.source AND strpos(a.detalle,cycle_time)>0))) THEN
        w:='already_recorded';
      ELSE
      w:=sjm_ops.mando18_record_advance_v1(o,'america',cycle_ref,pg_catalog.format(
       'Radar Mundial nube: lote oficial %s solicitado %s UTC; %s anuncios leídos, %s %s, %s %s y %s casos nuevos para revisión. No acredita oportunidad individual, elegibilidad ni envío. Se conserva la cadencia del proveedor.',
       b.board,cycle_time,s.last_result->>'public_postings',s.last_result->>b.match_key,b.match_label,s.last_result->>b.excluded_key,b.excluded_label,s.last_result->>'new_cases'));
      END IF;
    ELSE w:='no_processed_feed'; END IF;
   END IF;
   result:=result||jsonb_build_object(b.board,jsonb_build_object('status',w,'order_id',o));
   EXCEPTION WHEN data_exception OR integrity_constraint_violation THEN
     result:=result||jsonb_build_object(b.board,jsonb_build_object('status','invalid_feed_evidence','error_class',SQLSTATE));
   END;
 END LOOP;
 RETURN result||'{"external_submission":false}'::jsonb;
END $function$
;
