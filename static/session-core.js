export const MAX_HISTORY = 200;
// Must match MAX_TEXT_LENGTH in src/api/speech.py.
export const MAX_SPEECH_CHARACTERS = 1000;

export function socketUrl(location) {
    return `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/live-signs`;
}

export function acceptedPrediction(message) {
    const word = message?.detected_sign?.sign_ar;
    const confidence = message?.confidence;
    if (typeof word !== 'string' || !word.trim() || !Number.isFinite(confidence)) return null;
    if (confidence < 0.8 || confidence > 1) return null;
    return { word: word.trim(), english: String(message.detected_sign.sign_en || ''), confidence };
}

export function appendRecord(records, prediction, now = new Date()) {
    return [...records, { ...prediction, at: now.toISOString() }].slice(-MAX_HISTORY);
}

export function appendWord(text, word) {
    return `${text.trim()} ${word}`.trim();
}

export function wordForLanguage(prediction, language) {
    return String((language === 'en' ? prediction?.english : prediction?.word) ?? '').trim();
}

export function appendBilingualDrafts(drafts, prediction) {
    return Object.fromEntries(['ar', 'en'].map(language => {
        const word = wordForLanguage(prediction, language);
        return [language, word ? appendWord(drafts[language] || '', word) : (drafts[language] || '')];
    }));
}

export function voiceMatchesLanguage(voice, language) {
    return (language === 'en' ? /^en(?:-|_|$)/i : /^ar(?:-|_|$)/i).test(voice.lang);
}

// The exact centered square sent for inference: [sourceX, sourceY, side].
export function centerSquare(width, height) {
    const side = Math.min(width, height);
    return [(width - side) / 2, (height - side) / 2, side];
}

// Clear stays available while any draft (including the hidden language) or history has data.
export function canClear(drafts, activeText, records) {
    return Boolean(String(activeText ?? '').trim()) || Object.values(drafts).some(text => String(text ?? '').trim()) || records.length > 0;
}

// Browsers report these when speech is stopped on purpose (a newer request, Clear, or a
// language change). They are not failures and must not replace the current message.
export function isExpectedSpeechInterruption(errorCode) {
    return errorCode === 'canceled' || errorCode === 'interrupted';
}

// Translation key for a failed speech attempt. `error` is an Error (audio/fetch path, may
// carry an HTTP `status`) or a SpeechSynthesis error code string (browser-voice path).
export function speechErrorKey(error) {
    const name = typeof error === 'string' ? error : error?.name;
    if (name === 'NotAllowedError' || name === 'not-allowed') return 'speechBlocked';
    if (error?.status === 429) return 'speechBusy';
    return 'speechError';
}
