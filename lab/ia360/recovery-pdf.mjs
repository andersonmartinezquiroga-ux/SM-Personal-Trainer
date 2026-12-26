export function pendingQuestion(messages) {
 if (!Array.isArray(messages)) throw new TypeError('messages');
 for (let i = messages.length - 1; i >= 0; i--) {
  const message = messages[i];
  if (message?.role === 'assistant') return null;
  if (message?.role === 'user' && typeof message.content === 'string' && message.content.trim()) return message.content;
 }
 return null;
}
export function safePdfCleanup(doc) {
 if (!doc) return false;
 if (typeof doc.destroy === 'function') { doc.destroy(); return true; }
 if (typeof doc.cleanup === 'function') { doc.cleanup(); return true; }
 return false;
}
