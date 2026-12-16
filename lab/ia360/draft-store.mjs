/** Browser draft persistence; does not store credentials or attachments. */
export function makeDraftStore(storage, namespace = 'sjm-ia360-draft-v1') {
  if (!storage || typeof storage.getItem !== 'function' || typeof storage.setItem !== 'function') throw new TypeError('storage required');
  const key = id => namespace + ':' + encodeURIComponent(String(id));
  return {
    save(id, text) {
      if (typeof text !== 'string') throw new TypeError('draft must be text');
      const value = JSON.stringify({version:1,text,updatedAt:new Date().toISOString()});
      try { storage.setItem(key(id),value); return true; } catch { return false; }
    },
    load(id) {
      try {
        const raw=storage.getItem(key(id));
        if (!raw) return '';
        const parsed=JSON.parse(raw);
        return parsed?.version===1 && typeof parsed.text==='string' ? parsed.text : '';
      } catch { return ''; }
    },
    clear(id) { try { storage.removeItem(key(id)); return true; } catch { return false; } }
  };
}
