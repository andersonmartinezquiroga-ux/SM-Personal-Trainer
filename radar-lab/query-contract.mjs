// Authenticated Radar read-only request/response contract for IA 360, Supercerebro and Kairos.
// Adapter must verify the server session and enforce owner scope before executing any query.
// Never trust ownerId supplied by a browser as proof of authorization.
export const RADAR_QUERY_VERSION = 1;
const operations = new Set(["opportunities.list","cases.list","receipts.list","summary.read"]);
export function authorizeRadarQuery(request, session) {
  if (!session || session.authenticated !== true || typeof session.subject !== "string" || !session.subject) {
    return {ok:false,code:"UNAUTHENTICATED",httpStatus:401};
  }
  if (!request || request.version !== 1 || !operations.has(request.operation)) {
    return {ok:false,code:"INVALID_QUERY",httpStatus:400};
  }
  if (request.ownerId !== session.subject) {
    return {ok:false,code:"FORBIDDEN",httpStatus:403};
  }
  if (request.limit !== undefined && (!Number.isInteger(request.limit) || request.limit < 1 || request.limit > 100)) {
    return {ok:false,code:"INVALID_LIMIT",httpStatus:400};
  }
  return {ok:true,scope:{ownerId:session.subject,operation:request.operation,limit:request.limit ?? 25}};
}
export function normalizeRadarReadResult(result, scope) {
  if (!result || !Array.isArray(result.rows) || !result.rows.every(row => row && row.ownerId === scope.ownerId)) {
    return {ok:false,code:"SOURCE_SCOPE_MISMATCH",httpStatus:502};
  }
  return {ok:true,source:"authenticated-database",operation:scope.operation,rows:result.rows,
    retrievedAt:result.retrievedAt ?? null, total: Number.isInteger(result.total) ? result.total : null};
}
export function radarServiceFailure(status) {
  return status === 401 ? {code:"UNAUTHENTICATED",retry:false} :
    status === 503 ? {code:"SOURCE_UNAVAILABLE",retry:true} :
    {code:"SOURCE_ERROR",retry:false};
}
