import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { socketUrl, acceptedPrediction, appendRecord, appendWord, centerSquare, canClear } from '../static/session-core.js';

test('websocket follows HTTPS and includes a custom local port', () => {
    assert.equal(socketUrl({ protocol: 'https:', host: 'localhost:8443' }), 'wss://localhost:8443/live-signs');
    assert.equal(socketUrl({ protocol: 'http:', host: '127.0.0.1:8000' }), 'ws://127.0.0.1:8000/live-signs');
});

test('only complete, finite, sufficiently confident predictions enter the text', () => {
    for (const confidence of [undefined, '0.9', NaN, Infinity, 1.01, -0.1, 0.79]) assert.equal(acceptedPrediction({ detected_sign: { sign_ar: 'مرحبا' }, confidence }), null);
    assert.equal(acceptedPrediction({ status: 'idle' }), null);
    assert.equal(acceptedPrediction({ detected_sign: { sign_ar: '  ' }, confidence: .9 }), null);
    assert.deepEqual(acceptedPrediction({ detected_sign: { sign_ar: ' مرحبا ', sign_en: 'Hello' }, confidence: .9 }), { word: 'مرحبا', english: 'Hello', confidence: .9 });
});

test('appending keeps edits and permits intentional repeated words', () => {
    assert.equal(appendWord(' نص معدل ', 'مرحبا'), 'نص معدل مرحبا');
    assert.equal(appendWord('مرحبا', 'مرحبا'), 'مرحبا مرحبا');
});

test('session history is bounded and prior records are not mutated', () => {
    const before = Array.from({ length: 200 }, (_, i) => ({ word: String(i) }));
    const next = appendRecord(before, { word: 'جديد', confidence: .9 }, new Date('2026-11-03T18:00:00Z'));
    assert.equal(next.length, 200);
    assert.equal(before[0].word, '0');
    assert.equal(next[0].word, '1');
    assert.equal(next.at(-1).at, '2026-11-03T18:00:00.000Z');
});

test('inference crop is the centered square of any camera shape (review R3)', () => {
    assert.deepEqual(centerSquare(640, 480), [80, 0, 480]);
    assert.deepEqual(centerSquare(480, 640), [0, 80, 480]);
    assert.deepEqual(centerSquare(1280, 720), [280, 0, 720]);
    assert.deepEqual(centerSquare(0, 0), [0, 0, 0]);
});

test('the camera preview displays only that centered square (review R3)', async () => {
    const css = (await readFile(new URL('../static/styles.css', import.meta.url), 'utf8')).replace(/\s+/g, '');
    const rule = css.match(/(?:^|})video\{([^}]*)\}/)?.[1] ?? '';
    assert.match(rule, /aspect-ratio:1\/1/);
    assert.match(rule, /object-fit:cover/);
    assert.doesNotMatch(rule, /object-fit:contain/);
    const app = await readFile(new URL('../static/live-signs.js', import.meta.url), 'utf8');
    assert.match(app, /centerSquare\(video\.videoWidth, video\.videoHeight\)/);
});

test('Clear stays enabled for a hidden non-empty draft (review R5)', () => {
    assert.equal(canClear({ ar: 'نص خاص', en: '' }, '', []), true);
    assert.equal(canClear({ ar: '', en: 'hidden' }, '', []), true);
    assert.equal(canClear({ ar: '', en: '' }, 'typed', []), true);
    assert.equal(canClear({ ar: '', en: '' }, '', [{ word: 'x' }]), true);
    assert.equal(canClear({ ar: '  ', en: '' }, ' ', []), false);
});
