// Read-only authenticated same-origin adapter. Never display a prior snapshot as current.
const record = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const failed = x => record(x) && ((Object.hasOwn(x,'error') && x.error !== null) ||
  x.ok === false || x.success === false ||
  (typeof x.status === 'string' && ['error','failed','unavailable'].includes(x.status.toLowerCase())));
export function connectRadarPanel(panel, {endpoint = '/api/radar/snapshot', fetcher = globalThis.fetch.bind(globalThis), timeoutMs = 12000} = {}) {
  if (!panel || panel.localName !== 'sjm-radar-panel') throw new TypeError('Radar panel required');
  const url = new URL(endpoint, window.location.origin);
  if (url.origin !== window.location.origin || url.username || url.password || url.hash) throw new Error('Invalid radar endpoint');
  let active = null, disposed = false;
  async function refresh() {
    if (disposed || active) return;
    const controller = new AbortController();
    active = controller;
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    panel.loading = true;
    let failure = 'No se pudo conectar para consultar Radar. No hay datos confirmados.';
    try {
      const res = await fetcher(url.href, {method:'GET', credentials:'same-origin', cache:'no-store', redirect:'error', headers:{Accept:'application/json'}, signal:controller.signal});
      if (!res.ok) {
        failure = 'Consulta Radar fallida (HTTP '+res.status+'). No hay datos confirmados.';
        throw new Error('http_failure');
      }
      failure = 'Respuesta Radar inválida. No hay datos confirmados.';
      if (!res.headers.get('content-type')?.includes('application/json')) throw new Error('invalid_type');
      const body = await res.json();
      if (failed(body)) {
        failure = 'El servidor Radar informó un error. No hay datos confirmados.';
        throw new Error('server_failure');
      }
      const s = record(body) && Object.hasOwn(body,'snapshot') ? body.snapshot : body;
      if (failed(s)) {
        failure = 'El servidor Radar informó un error. No hay datos confirmados.';
        throw new Error('snapshot_failure');
      }
      if (!record(s) || !Number.isFinite(Date.parse(s.snapshot_at)) || !Array.isArray(s.directory) || !Array.isArray(s.additional) || !record(s.counts) || !record(s.jobs) || !record(s.factory)) throw new Error('invalid_snapshot');
      if (controller.signal.aborted) throw new Error('timeout');
      if (!disposed) panel.snapshot = s;
    } catch {
      if (!disposed) panel.error = controller.signal.aborted ? 'Tiempo de consulta Radar agotado. No hay datos confirmados.' : failure;
    } finally { clearTimeout(timer); if (active === controller) active = null; }
  }
  panel.addEventListener('radar-refresh', refresh);
  return {refresh, disconnect() { disposed = true; panel.removeEventListener('radar-refresh', refresh); active?.abort(); panel.snapshot = null; }};
}
