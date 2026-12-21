// Preview-only presenter for the existing authenticated Radar analysis result.
const hex = /^[a-f0-9]{64}$/;
const safeCount = n => Number.isSafeInteger(n) && n >= 0;
async function digest(value, subtle) {
  return Array.from(new Uint8Array(await subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(value)))), n => n.toString(16).padStart(2, "0")).join("");
}
export async function radarAnalysisCard(payload, expectedSnapshot, subtle = globalThis.crypto?.subtle) {
  const r = payload?.receipt;
  if (payload?.state !== "complete" || !r || r.schema !== "sjm-radar-analysis-v1" ||
      !hex.test(expectedSnapshot ?? "") || r.snapshot_sha256 !== expectedSnapshot ||
      !hex.test(payload.analysis_sha256 ?? "") || !subtle || r.scope !== "aggregate_only" ||
      r.individual_receipts_verified !== false || r.externalSubmission !== false ||
      r.kairos?.dispatchAuthorized !== false ||
      JSON.stringify(r.kairos?.closed) !== '["radar-analyze","radar-check"]' ||
      r.report?.method !== "local_csv_decimal" || r.report.external_verification !== false ||
      !safeCount(r.opportunities_total) || !safeCount(r.historical_records) ||
      typeof r.captured_at !== "string" || !Number.isFinite(Date.parse(r.captured_at)) ||
      await digest(r, subtle) !== payload.analysis_sha256) {
    throw new Error("RADAR_ANALYSIS_UNVERIFIED");
  }
  return Object.freeze({opportunities:r.opportunities_total, historical:r.historical_records,
    capturedAt:r.captured_at, analysisId:payload.analysis_sha256,
    label:"Análisis de la copia por Kairós y Súpercerebro",
    limitation:"Solo lectura. No es una búsqueda nueva ni confirma acuses individuales."});
}
