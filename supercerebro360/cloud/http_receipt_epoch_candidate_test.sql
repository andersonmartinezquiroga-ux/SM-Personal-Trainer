-- Candidate fail-closed receipt gate; read-only regression, not a production migration.
-- A request number alone is not an identity. Direct public GETs have no echoed nonce:
-- require matching dispatch epoch and response time; controlled executors also need exact correlation.
with fixtures(name,expected,request_matches,dispatched,response_created,dispatch_epoch,current_epoch,needs_correlation,correlation_matches,http_ok) as (values
 ('valid_controlled',true,true,10,11,1,1,true,true,true),
 ('valid_public_read',true,true,10,11,1,1,false,null,true),
 ('same_timestamp',true,true,10,10,1,1,true,true,true),
 ('wrong_id',false,false,10,11,1,1,true,true,true),
 ('older_response',false,true,10,9,1,1,true,true,true),
 ('restart_even_with_later_response',false,true,10,11,1,2,true,true,true),
 ('restart_public_read',false,true,10,11,1,2,false,null,true),
 ('missing_dispatch_epoch',false,true,10,11,null,1,true,true,true),
 ('missing_current_epoch',false,true,10,11,1,null,true,true,true),
 ('wrong_correlation',false,true,10,11,1,1,true,false,true),
 ('missing_correlation',false,true,10,11,1,1,true,null,true),
 ('missing_response',false,true,10,null,1,1,true,true,true),
 ('missing_dispatch_time',false,true,null,11,1,1,true,true,true),
 ('failed_http',false,true,10,11,1,1,true,true,false),
 ('unknown_http',false,true,10,11,1,1,true,true,null),
 ('unknown_identity',false,null,10,11,1,1,false,null,true),
 ('unknown_correlation_requirement',false,true,10,11,1,1,null,true,true)
), decisions as (
 select name,expected,coalesce(request_matches and dispatched is not null and response_created>=dispatched
 and dispatch_epoch is not null and current_epoch=dispatch_epoch
 and (case when needs_correlation is false then true when needs_correlation is true then correlation_matches else false end)
 and http_ok,false) as accepted from fixtures
)
select count(*) as cases,count(*) filter(where accepted=expected) as passed,
 coalesce(jsonb_agg(name) filter(where accepted<>expected),'[]'::jsonb) as failures from decisions;
