import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { translate, translations } from '../static/i18n.js';
import { appendBilingualDrafts, wordForLanguage, voiceMatchesLanguage } from '../static/session-core.js';

test('all visible and accessible HTML strings are defined in both languages', async () => {
    assert.deepEqual(Object.keys(translations.ar).sort(), Object.keys(translations.en).sort());
    const html = await readFile(new URL('../static/index.html', import.meta.url), 'utf8');
    const keys = [...html.matchAll(/data-i18n(?:-(?:placeholder|aria-label|content))?="([^"]+)"/g)].map(match => match[1]);
    assert.ok(keys.length > 45);
    for (const key of keys) {
        assert.ok(translate('ar', key).length, key);
        assert.ok(translate('en', key).length, key);
    }
});

test('localized counters preserve zero and dynamic messages translate', () => {
    assert.equal(translate('en', 'wordCount', { count: 0 }), 'Words: 0');
    assert.equal(translate('ar', 'wordCount', { count: 2 }), 'الكلمات: 2');
    assert.match(translate('en', 'previewOnly'), /Interface preview only/);
    assert.throws(() => translate('en', 'unknown-key'), /Unknown translation key/);
});

test('an Arabic sign can produce Arabic text or its English gloss', () => {
    const prediction = { word: 'مستشفى', english: 'hospital', confidence: .95 };
    assert.equal(wordForLanguage(prediction, 'ar'), 'مستشفى');
    assert.equal(wordForLanguage(prediction, 'en'), 'hospital');
    assert.equal(wordForLanguage({ word: 'مستشفى' }, 'en'), '');
    assert.equal(wordForLanguage({ word: '0', english: '0' }, 'en'), '0');
});

test('drafts retain independent manual edits without mixing languages', () => {
    const drafts = { ar: 'نص معدل', en: 'My edited text' };
    const updated = appendBilingualDrafts(drafts, { word: 'مستشفى', english: 'hospital' });
    assert.deepEqual(updated, { ar: 'نص معدل مستشفى', en: 'My edited text hospital' });
    assert.deepEqual(drafts, { ar: 'نص معدل', en: 'My edited text' });
    const missing = appendBilingualDrafts(updated, { word: 'جديد', english: '' });
    assert.equal(missing.en, updated.en);
    assert.equal(missing.ar, 'نص معدل مستشفى جديد');
});

test('voices strictly match the selected output language', () => {
    for (const lang of ['en', 'en-US', 'en-GB', 'en_AU']) assert.ok(voiceMatchesLanguage({ lang }, 'en'));
    for (const lang of ['ar-SA', 'ar', 'es-ES', 'eng', 'enochian']) assert.equal(voiceMatchesLanguage({ lang }, 'en'), false);
    assert.ok(voiceMatchesLanguage({ lang: 'ar-SA' }, 'ar'));
    assert.equal(voiceMatchesLanguage({ lang: 'en-US' }, 'ar'), false);
});
