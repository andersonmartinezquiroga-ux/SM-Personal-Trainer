/** Split long Unicode messages without losing characters or splitting surrogate pairs. */
export function chunkMessage(input, maxCodePoints = 4000) {
  if (typeof input !== 'string') throw new TypeError('message must be text');
  if (!Number.isSafeInteger(maxCodePoints) || maxCodePoints < 1) throw new RangeError('invalid chunk size');
  const points = Array.from(input);
  const chunks = [];
  for (let i = 0; i < points.length; i += maxCodePoints) chunks.push(points.slice(i, i + maxCodePoints).join(''));
  return chunks;
}
export function reassembleMessage(chunks) {
  if (!Array.isArray(chunks) || chunks.some(x => typeof x !== 'string')) throw new TypeError('invalid chunks');
  return chunks.join('');
}
