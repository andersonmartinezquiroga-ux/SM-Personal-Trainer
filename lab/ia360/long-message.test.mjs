import test from 'node:test';
import assert from 'node:assert/strict';
import {chunkMessage, reassembleMessage} from './long-message.mjs';
test('preserves long text exactly', () => { const s = 'abc\n'.repeat(5000); const c = chunkMessage(s); assert.equal(reassembleMessage(c), s); assert.ok(c.length > 1); });
test('preserves emoji', () => { const s = '🧠'.repeat(5010); const c = chunkMessage(s); assert.equal(reassembleMessage(c), s); assert.ok(c.every(x => Array.from(x).length <= 4000)); });
test('handles empty message', () => assert.deepEqual(chunkMessage(''), []));
test('rejects bad limits', () => assert.throws(() => chunkMessage('a', 0), RangeError));
test('rejects nontext', () => assert.throws(() => chunkMessage(null), TypeError));
