// Connect the existing Radar Mundial panel to an authenticated, same-origin read endpoint.
// Host must mount only after its existing authentication succeeds.
// No DB keys in browser; no mission dispatch or writes.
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
    panel.error = '';
    try {
      const res = await fetcher(url.href, {method:'GET', credentials:'same-origin', cache:'no-store', redirect:'error', headers:{Accept:'application/json'}, signal:controller.signal});
      if (!res.ok) throw new Error('HTTP '+res.status);
      if (!res.headers.get('content-type')?.includes('application/json')) throw new Error('Invalid response');
      const body = await res.json();
      const s = body.snapshot ?? body;
      if (!s || !Number.isFinite(Date.parse(s.snapshot_at)) || !Array.isArray(s.directory) || !Array.isArray(s.additional) || !s.counts || !s.jobs || !s.factory) throw new Error('Invalid snapshot');
      if (!disposed && !controller.signal.aborted) panel.snapshot = s;
    } catch (err) {
      if (!disposed) {
        panel.snapshot = null;
        panel.error = controller.signal.aborted ? 'Tiempo de consulta agotado. Intente actualizar.' : 'No se pudo obtener el estado autorizado. No se muestran datos sin confirmar.';
      }
    } finally { clearTimeout(timer); if (active === controller) active = null; }
  }
  panel.addEventListener('radar-refresh', refresh);
  return {refresh, disconnect() { disposed = true; panel.removeEventListener('radar-refresh', refresh); active?.abort(); panel.snapshot = null; }};
}
