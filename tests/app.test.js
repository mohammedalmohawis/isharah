// Page-controller regressions for UAT-02: one language selector, English-only messages,
// speech lifecycle and vocabulary failures. Runs the real IsharahApp against tests/fake-dom.js
// (mocked network/camera/audio). Real browser rendering and audible speech are checked separately.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installFakeBrowser, jsonResponse, settle } from './fake-dom.js';
import { translate } from '../static/i18n.js';

installFakeBrowser(); // live-signs.js registers a DOMContentLoaded listener when imported
const { IsharahApp } = await import('../static/live-signs.js');

async function openApp(options) {
    const fake = installFakeBrowser(options);
    const app = new IsharahApp();
    await settle();
    return { app, fake, el: fake.byId };
}

function chooseLanguage(el, language) {
    el['ui-language'].value = language;
    el['ui-language'].onchange();
}

function typeText(el, text) {
    el['sentence-output'].value = text;
    el['sentence-output'].oninput();
}

const en = key => translate('en', key);

function assertWholePageIsEnglish(app) {
    assert.equal(document.documentElement.lang, 'en');
    assert.equal(document.documentElement.dir, 'ltr');
    for (const element of document.querySelectorAll('[data-i18n]')) {
        assert.equal(element.textContent, en(element.dataset.i18n), element.dataset.i18n);
    }
    for (const attribute of ['placeholder', 'aria-label', 'content']) {
        for (const element of document.querySelectorAll(`[data-i18n-${attribute}]`)) {
            assert.equal(element.getAttribute(attribute), en(element.getAttribute(`data-i18n-${attribute}`)));
        }
    }
    assert.equal(app.elements['system-message'].textContent, en(app.messageKey));
}

test('one selector switches interface, text and voice together; drafts survive', async () => {
    const { app, el } = await openApp();
    assert.equal(el['output-language'], undefined, 'the separate output selector is gone');
    assert.equal(el['voice-select'].selectedText, 'Majed · صوت الجهاز');
    typeText(el, 'نص عربي');

    chooseLanguage(el, 'en');
    assertWholePageIsEnglish(app);
    assert.equal(el['sentence-output'].value, '');
    assert.equal(el['sentence-output'].dir, 'ltr');
    assert.equal(el['voice-select'].selectedText, 'Samantha · this Mac');
    typeText(el, 'typed English');

    chooseLanguage(el, 'ar');
    assert.equal(document.documentElement.dir, 'rtl');
    assert.equal(el['sentence-output'].value, 'نص عربي');
    assert.equal(el['voice-select'].selectedText, 'Majed · صوت الجهاز');
    chooseLanguage(el, 'en');
    assert.equal(el['sentence-output'].value, 'typed English');
});

test('English mode shows only English labels for a recognized Arabic sign', async () => {
    const { app, el } = await openApp();
    chooseLanguage(el, 'en');
    app.handleMessage({ detected_sign: { sign_ar: 'مستشفى', sign_en: 'hospital' }, confidence: 0.93 });
    assert.equal(el['prediction-text-main'].textContent, 'hospital');
    assert.equal(el['prediction-text-secondary'].textContent, en('lastRecognized'));
    assert.equal(el['history-list'].children[0].children[0].textContent, 'hospital');
    assert.equal(el['sentence-output'].value, 'hospital');
    assert.deepEqual(el['vocabulary-list'].children.map(card => card.textContent), ['hospital', 'house']);
});

test('English messages remain English after Clear, Stop and camera denial', async () => {
    const { app, el, fake } = await openApp();
    chooseLanguage(el, 'en');
    app.handleMessage({ detected_sign: { sign_ar: 'بيت', sign_en: 'house' }, confidence: 0.9 });

    el['btn-clear'].click();
    assertWholePageIsEnglish(app);
    assert.equal(el['history-list'].children[0].textContent, en('historyEmpty'));
    assert.equal(el['word-count'].textContent, 'Words: 0');
    assert.equal(el['prediction-text-main'].textContent, en('awaiting'));
    assert.equal(el['voice-message'].textContent, en('macVoiceNote'));

    app.stop();
    assert.equal(el['system-message'].textContent, en('stopped'));
    assert.equal(el['connection-status'].textContent, en('cameraOff'));

    fake.cameraError = Object.assign(new Error('denied'), { name: 'NotAllowedError' });
    await app.start();
    assert.equal(el['system-message'].textContent, en('cameraDenied'));
    assert.ok(el['system-message'].classList.contains('error'));
    fake.cameraError = new Error('no device');
    await app.start();
    assert.equal(el['system-message'].textContent, en('cameraError'));
});

test('missing voice is explained in the active language and disables Listen', async () => {
    const { el } = await openApp({ routes: { '/api/voices': () => jsonResponse({ ar: [], en: [] }) } });
    chooseLanguage(el, 'en');
    typeText(el, 'hello');
    assert.equal(el['voice-select'].selectedText, en('noEnglishVoice'));
    assert.equal(el['voice-message'].textContent, en('missingVoice'));
    assert.equal(el['btn-speak'].disabled, true);
});

test('Arabic speech uses the Mac voice through the local server, not a browser voice', async () => {
    const { el, fake } = await openApp({ browserVoices: [{ name: 'Majed', lang: 'ar-001', voiceURI: 'Majed', localService: true }] });
    typeText(el, 'مرحبا');
    el['btn-speak'].click();
    await settle();
    const request = fake.requests.find(r => r.path === '/api/speech');
    assert.deepEqual(JSON.parse(request.options.body), { text: 'مرحبا', voice: 'Majed' });
    assert.equal(fake.spoken.length, 0, 'browser speechSynthesis was not used');
    assert.equal(fake.audios.length, 1);
    assert.equal(el['voice-message'].textContent, translate('ar', 'speaking'));
    fake.audios[0].onended();
    assert.equal(el['voice-message'].textContent, translate('ar', 'macVoiceNote'));
});

test('synthesis failure and blocked playback show actionable localized errors', async () => {
    const { el, fake } = await openApp({ routes: { '/api/speech': () => jsonResponse({ detail: 'synthesis_failed' }, 500) } });
    chooseLanguage(el, 'en');
    typeText(el, 'hello');
    el['btn-speak'].click();
    await settle();
    assert.equal(el['voice-message'].textContent, en('speechError'));
    assert.ok(el['voice-message'].classList.contains('error'));

    fake.routes['/api/speech'] = () => ({ ok: true, status: 200, blob: async () => new Blob(['RIFF']) });
    fake.playError = Object.assign(new Error('blocked'), { name: 'NotAllowedError' });
    el['btn-speak'].click();
    await settle();
    assert.equal(el['voice-message'].textContent, en('speechBlocked'));
});

test('callbacks from superseded or cancelled speech never overwrite the current state', async () => {
    const { el, fake } = await openApp();
    typeText(el, 'أولى');
    el['btn-speak'].click();
    await settle();
    const first = fake.audios[0];
    const firstOnError = first.onerror;
    typeText(el, 'ثانية');
    el['btn-speak'].click();
    // The superseded request's download is aborted so the server can stop early.
    assert.equal(fake.requests.filter(r => r.path === '/api/speech')[0].options.signal.aborted, true);
    await settle();
    assert.equal(first.paused, true, 'the first audio was stopped');
    firstOnError(); // a late error event from the replaced audio
    assert.equal(el['voice-message'].textContent, translate('ar', 'speaking'));
    assert.equal(el['voice-message'].classList.contains('error'), false);

    el['btn-clear'].click(); // Clear also stops speech
    assert.equal(fake.audios[1].paused, true);
});

test('browser-voice fallback ignores expected interruptions but reports real errors', async () => {
    const browserVoices = [{ name: 'Samantha', lang: 'en-US', voiceURI: 'Samantha', localService: true }];
    const { el, fake } = await openApp({ browserVoices, routes: { '/api/voices': () => jsonResponse({ ar: [], en: [] }) } });
    chooseLanguage(el, 'en');
    typeText(el, 'hello');
    el['btn-speak'].click();
    await settle();
    const utterance = fake.spoken[0];
    assert.equal(utterance.voice, browserVoices[0]);
    utterance.onerror({ error: 'interrupted' }); // ends quietly, no error and no stuck "Speaking…"
    assert.equal(el['voice-message'].textContent, en('localVoiceNote'));
    assert.equal(el['voice-message'].classList.contains('error'), false);

    el['btn-speak'].click();
    fake.spoken[1].onerror({ error: 'not-allowed' });
    assert.equal(el['voice-message'].textContent, en('speechBlocked'));
    el['btn-speak'].click();
    fake.spoken[2].onerror({ error: 'synthesis-failed' });
    assert.equal(el['voice-message'].textContent, en('speechError'));
});

test('text over the speech limit is explained, not sent, and kept', async () => {
    const { el, fake } = await openApp();
    chooseLanguage(el, 'en');
    const longText = 'a'.repeat(1001);
    typeText(el, longText);
    el['btn-speak'].click();
    await settle();
    assert.equal(el['voice-message'].textContent, en('speechTooLong'));
    assert.equal(fake.requests.some(r => r.path === '/api/speech'), false);
    assert.equal(el['sentence-output'].value, longText);
});

test('a busy speech worker (HTTP 429) asks the user to wait', async () => {
    const { el } = await openApp({ routes: { '/api/speech': () => jsonResponse({ detail: 'speech_busy' }, 429) } });
    chooseLanguage(el, 'en');
    typeText(el, 'hello');
    el['btn-speak'].click();
    await settle();
    assert.equal(el['voice-message'].textContent, en('speechBusy'));
});

test('vocabulary HTTP failure is an error and re-renders in the chosen language', async () => {
    const { el } = await openApp({ routes: { '/api/vocabulary': () => jsonResponse({}, 500) } });
    assert.equal(el['vocabulary-count'].textContent, translate('ar', 'vocabularyUnavailable'));
    assert.equal(el['vocabulary-list'].textContent, translate('ar', 'vocabularyFailed'));
    chooseLanguage(el, 'en');
    assert.equal(el['vocabulary-count'].textContent, en('vocabularyUnavailable'));
    assert.equal(el['vocabulary-list'].textContent, en('vocabularyFailed'));
});
