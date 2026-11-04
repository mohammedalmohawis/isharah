// Isharah page controller: camera → WebSocket → recognized words → bilingual text → speech.
// Pure, testable helpers live in session-core.js; all visible text comes from i18n.js.
import {
    socketUrl,
    acceptedPrediction,
    appendRecord,
    appendBilingualDrafts,
    wordForLanguage,
    voiceMatchesLanguage,
    centerSquare,
    canClear,
    isExpectedSpeechInterruption,
    speechErrorKey,
    MAX_SPEECH_CHARACTERS,
} from './session-core.js';
import { translate } from './i18n.js';

const FRAMES_PER_SECOND = 15;
const START_TIMEOUT_MS = 12000;
const DEFAULT_VOICES = { ar: 'Majed', en: 'Samantha' };

export class IsharahApp {
    constructor() {
        this.elements = Object.fromEntries(Array.from(document.querySelectorAll('[id]'), el => [el.id, el]));
        this.isPreview = window.location.protocol === 'file:';

        // Camera and recognition socket.
        this.stream = null;
        this.socket = null;
        this.running = false;
        this.starting = false;
        this.sending = false;
        this.timer = null;
        // Every start/stop increments this number. Callbacks remember the number they were
        // created with and ignore themselves if it changed, so a late event from an old
        // camera session can never affect the current one.
        this.generation = 0;

        // One language drives the interface, the visible text and the speech voice.
        // Each language keeps its own draft so switching never loses typed text.
        this.language = 'ar';
        this.drafts = { ar: '', en: '' };
        this.records = [];
        this.lastPrediction = null;
        this.messageKey = 'checking';
        this.messageError = false;

        // Speech. `macVoices` is undefined while the server is asked which Mac voices exist.
        this.macVoices = this.isPreview ? { ar: [], en: [] } : undefined;
        this.voices = [];
        this.voicePreferences = { ar: '', en: '' };
        this.voiceMessageKey = null;
        this.voiceMessageError = false;
        // Like `generation`, but for speech: a newer request, Clear or a language change
        // increments it, and callbacks from older requests are ignored.
        this.speechRequest = 0;
        this.audio = null;
        this.utterance = null;
        this.speechDownload = null; // AbortController of the pending /api/speech request

        this.vocabulary = [];
        this.vocabularyState = 'loading';

        this.bindEvents();
        this.setLanguage('ar');
        this.checkReadiness();
        this.loadMacVoices();
        this.loadVocabulary();
    }

    bindEvents() {
        const el = this.elements;
        el['btn-start'].onclick = () => this.start();
        el['btn-stop'].onclick = () => this.stop();
        el['btn-speak'].onclick = () => this.speak(el['sentence-output'].value);
        el['btn-export'].onclick = () => this.exportText();
        el['btn-clear'].onclick = () => this.clear();
        el['sentence-output'].oninput = () => {
            this.drafts = { ...this.drafts, [this.language]: el['sentence-output'].value };
            this.updateTextControls();
        };
        el['ui-language'].onchange = () => this.setLanguage(el['ui-language'].value);
        el['voice-select'].onchange = () => {
            this.voicePreferences[this.language] = el['voice-select'].value;
            this.updateVoiceMessage();
        };
        el['word-search'].oninput = () => this.renderVocabulary();
        window.addEventListener('pagehide', () => this.stop());
        if ('speechSynthesis' in window) {
            // Browsers load their voice list asynchronously and announce it with this event.
            window.speechSynthesis.addEventListener('voiceschanged', () => this.loadVoices());
        }
    }

    t(key, values) {
        return translate(this.language, key, values);
    }

    // ----- Language -------------------------------------------------------------------

    setLanguage(language) {
        const text = this.elements['sentence-output'];
        // Save what is on screen into the current language's draft before switching.
        this.drafts = { ...this.drafts, [this.language]: text.value };
        this.voicePreferences[this.language] = this.elements['voice-select'].value;
        this.stopSpeech();
        this.language = language === 'en' ? 'en' : 'ar';
        this.voiceMessageKey = null;
        text.value = this.drafts[this.language];
        text.lang = this.language;
        text.dir = this.language === 'ar' ? 'rtl' : 'ltr';
        this.renderInterface();
    }

    renderInterface() {
        document.documentElement.lang = this.language;
        document.documentElement.dir = this.language === 'ar' ? 'rtl' : 'ltr';
        document.title = this.t('pageTitle');
        document.querySelectorAll('[data-i18n]').forEach(element => {
            element.textContent = this.t(element.dataset.i18n);
        });
        for (const attribute of ['placeholder', 'aria-label', 'content']) {
            document.querySelectorAll(`[data-i18n-${attribute}]`).forEach(element => {
                element.setAttribute(attribute, this.t(element.getAttribute(`data-i18n-${attribute}`)));
            });
        }
        this.elements['ui-language'].value = this.language;
        this.elements['connection-status'].textContent = this.t(this.running ? 'connected' : 'cameraOff');
        this.message(this.messageKey, this.messageError);
        this.renderPrediction();
        this.renderHistory();
        this.renderVocabulary();
        this.loadVoices();
    }

    message(key, error = false) {
        // Messages are stored as translation keys so a language change re-renders them.
        this.messageKey = key;
        this.messageError = error;
        this.elements['system-message'].textContent = this.t(key);
        this.elements['system-message'].classList.toggle('error', error);
    }

    // ----- Server readiness and camera ------------------------------------------------

    async checkReadiness() {
        if (this.isPreview) {
            this.message('previewOnly', true);
            return;
        }
        try {
            const response = await fetch('/api/health', { cache: 'no-store' });
            if (!response.ok) throw new Error('readiness request failed');
            const health = await response.json();
            this.elements['btn-start'].disabled = !health.ready;
            if (!health.ready) {
                this.message(health.missing_assets?.length ? 'missingModel' : 'runtimeFailed', true);
                return;
            }
            this.message('ready');
        } catch {
            this.message('serverUnavailable', true);
        }
    }

    async start() {
        if (this.running || this.starting) return;
        this.starting = true;
        const generation = ++this.generation;
        this.elements['btn-start'].disabled = true;
        this.elements['btn-stop'].disabled = false;
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
                audio: false,
            });
            if (generation !== this.generation) {
                stream.getTracks().forEach(track => track.stop());
                return;
            }
            this.stream = stream;
            const video = this.elements.webcam;
            video.srcObject = stream;
            await video.play();
            if (generation !== this.generation) return;
            this.elements['camera-placeholder'].hidden = true;
            this.elements['live-indicator'].hidden = false;
            this.socket = new WebSocket(socketUrl(window.location));
            const socket = this.socket;
            socket.onopen = () => {
                if (generation !== this.generation) {
                    socket.close();
                    return;
                }
                this.running = true;
                this.starting = false;
                this.elements['connection-status'].textContent = this.t('connected');
                this.message('signing');
                this.timer = window.setInterval(() => this.sendFrame(), 1000 / FRAMES_PER_SECOND);
            };
            socket.onmessage = event => {
                if (generation !== this.generation) return;
                try {
                    this.handleMessage(JSON.parse(event.data));
                } catch {
                    this.message('invalidResponse', true);
                }
            };
            socket.onclose = () => {
                if (generation !== this.generation) return;
                this.stop();
                this.message('disconnected', true);
            };
            socket.onerror = () => {
                if (generation !== this.generation) return;
                this.stop();
                this.message('socketError', true);
            };
            window.setTimeout(() => {
                if (generation === this.generation && this.starting) {
                    this.stop();
                    this.message('timeout', true);
                }
            }, START_TIMEOUT_MS);
        } catch (error) {
            if (generation !== this.generation) return;
            this.stop();
            const denied = error?.name === 'NotAllowedError';
            this.message(denied ? 'cameraDenied' : 'cameraError', true);
        }
    }

    stop() {
        ++this.generation;
        this.running = false;
        this.starting = false;
        this.sending = false;
        window.clearInterval(this.timer);
        this.timer = null;
        const socket = this.socket;
        this.socket = null;
        if (socket) {
            socket.onclose = null;
            socket.onerror = null;
            socket.close();
        }
        this.stream?.getTracks().forEach(track => track.stop());
        this.stream = null;
        this.elements.webcam.srcObject = null;
        this.elements['camera-placeholder'].hidden = false;
        this.elements['live-indicator'].hidden = true;
        this.elements['btn-start'].disabled = false;
        this.elements['btn-stop'].disabled = true;
        this.elements['connection-status'].textContent = this.t('cameraOff');
        this.message('stopped');
    }

    sendFrame() {
        const socket = this.socket;
        const video = this.elements.webcam;
        const socketBusy = socket?.readyState !== WebSocket.OPEN || socket.bufferedAmount > 131072;
        if (!this.running || this.sending || socketBusy || video.readyState < 2) return;
        const canvas = this.elements['process-canvas'];
        canvas.width = canvas.height = 320;
        // The preview shows this same centered square (styles.css: square video, object-fit: cover).
        const [sourceX, sourceY, size] = centerSquare(video.videoWidth, video.videoHeight);
        if (!size) return;
        canvas.getContext('2d', { alpha: false }).drawImage(video, sourceX, sourceY, size, size, 0, 0, 320, 320);
        const generation = this.generation;
        this.sending = true;
        canvas.toBlob(blob => {
            if (generation !== this.generation) return;
            this.sending = false;
            if (blob && this.running && socket.readyState === WebSocket.OPEN) {
                // First byte 0 = "do not send landmarks back"; the rest is the JPEG frame.
                socket.send(new Blob([new Uint8Array([0]), blob]));
            }
        }, 'image/jpeg', 0.75);
    }

    // ----- Recognized words and text ------------------------------------------------

    handleMessage(data) {
        if (data.error) {
            this.stop();
            this.message(data.code === 'session_setup_failed' ? 'sessionSetupFailed' : 'modelUnavailable', true);
            return;
        }
        if (data.status === 'idle') {
            this.lastPrediction = null;
            this.renderPrediction();
            return;
        }
        const prediction = acceptedPrediction(data);
        if (!prediction) return;
        this.lastPrediction = prediction;
        this.records = appendRecord(this.records, prediction);
        // Every recognized sign is added to both drafts (Arabic word and English label),
        // so switching language later shows the same words in the other language.
        const onScreen = { ...this.drafts, [this.language]: this.elements['sentence-output'].value };
        this.drafts = appendBilingualDrafts(onScreen, prediction);
        this.elements['sentence-output'].value = this.drafts[this.language];
        this.renderPrediction();
        this.renderHistory();
        this.updateTextControls();
        const spokenWord = wordForLanguage(prediction, this.language);
        if (!spokenWord) this.message('englishUnavailable', true);
        if (spokenWord && this.elements['auto-speak'].checked) this.speak(spokenWord);
    }

    renderPrediction() {
        const main = this.elements['prediction-text-main'];
        const secondary = this.elements['prediction-text-secondary'];
        main.lang = secondary.lang = this.language;
        main.dir = secondary.dir = this.language === 'ar' ? 'rtl' : 'ltr';
        if (!this.lastPrediction) {
            main.textContent = this.t('awaiting');
            secondary.textContent = this.t('nextWord');
            this.elements['confidence-val'].textContent = '—';
            this.elements['confidence-bar'].style.width = '0%';
            return;
        }
        // Only the active language is shown; the other language is not mixed in.
        main.textContent = wordForLanguage(this.lastPrediction, this.language) || '—';
        secondary.textContent = this.t('lastRecognized');
        const percent = `${Math.round(this.lastPrediction.confidence * 100)}%`;
        this.elements['confidence-val'].textContent = percent;
        this.elements['confidence-bar'].style.width = percent;
    }

    renderHistory() {
        const list = this.elements['history-list'];
        list.replaceChildren();
        for (const record of [...this.records].reverse()) {
            const li = document.createElement('li');
            const word = document.createElement('span');
            word.textContent = wordForLanguage(record, this.language) || '—';
            word.lang = this.language;
            word.dir = this.language === 'ar' ? 'rtl' : 'ltr';
            const time = document.createElement('time');
            time.dateTime = record.at;
            time.textContent = new Date(record.at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
            li.append(word, time);
            list.append(li);
        }
        if (!this.records.length) {
            const li = document.createElement('li');
            li.className = 'empty-state';
            li.textContent = this.t('historyEmpty');
            list.append(li);
        }
        this.elements['word-count'].textContent = this.t('wordCount', { count: this.records.length });
    }

    updateTextControls() {
        const hasText = Boolean(this.elements['sentence-output'].value.trim());
        this.elements['btn-speak'].disabled = !hasText || !this.voices.length;
        this.elements['btn-export'].disabled = !hasText;
        // Clear also counts the hidden language's draft (review R5).
        this.elements['btn-clear'].disabled = !canClear(this.drafts, this.elements['sentence-output'].value, this.records);
    }

    clear() {
        this.records = [];
        this.drafts = { ar: '', en: '' };
        this.elements['sentence-output'].value = '';
        this.stopSpeech();
        this.voiceMessageKey = null;
        this.lastPrediction = null;
        this.renderPrediction();
        this.renderHistory();
        this.updateTextControls();
        this.updateVoiceMessage();
    }

    exportText() {
        const blob = new Blob(['﻿', this.elements['sentence-output'].value], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `isharah-${this.language}-${new Date().toISOString().slice(0, 10)}.txt`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    // ----- Voices and speech ----------------------------------------------------------
    // When the app runs from its local server, speech uses the Mac's own voices through
    // POST /api/speech (Chrome cannot use the Arabic Mac voice itself; see src/api/speech.py).
    // The offline preview, or a computer without Mac voices, uses the browser's voices.

    async loadMacVoices() {
        if (this.isPreview) return;
        try {
            const response = await fetch('/api/voices', { cache: 'no-store' });
            if (!response.ok) throw new Error('voice list request failed');
            this.macVoices = await response.json();
        } catch {
            this.macVoices = { ar: [], en: [] };
        }
        this.loadVoices();
    }

    availableVoices(language) {
        if (this.macVoices === undefined) return [];
        const macNames = this.macVoices[language] ?? [];
        if (macNames.length) {
            return macNames.map(name => ({ id: `mac:${name}`, name, source: 'mac' }));
        }
        const browserVoices = 'speechSynthesis' in window ? window.speechSynthesis.getVoices() : [];
        return browserVoices
            .filter(voice => voiceMatchesLanguage(voice, language))
            .sort((a, b) => Number(b.localService) - Number(a.localService))
            .map(voice => ({ id: `browser:${voice.voiceURI}`, name: voice.name, source: 'browser', local: voice.localService, browserVoice: voice }));
    }

    loadVoices() {
        const select = this.elements['voice-select'];
        const preferred = this.voicePreferences[this.language];
        this.voices = this.availableVoices(this.language);
        select.replaceChildren();
        if (this.macVoices === undefined) {
            select.add(new Option(this.t('loadingVoices'), ''));
        } else if (!this.voices.length) {
            select.add(new Option(this.t(this.language === 'en' ? 'noEnglishVoice' : 'noArabicVoice'), ''));
        } else {
            for (const voice of this.voices) {
                const kind = voice.source === 'mac' ? 'macVoice' : voice.local ? 'localVoice' : 'browserVoice';
                select.add(new Option(`${voice.name} · ${this.t(kind)}`, voice.id));
            }
            const fallback = this.voices.find(voice => voice.name === DEFAULT_VOICES[this.language]) ?? this.voices[0];
            select.value = this.voices.some(voice => voice.id === preferred) ? preferred : fallback.id;
        }
        this.voicePreferences[this.language] = select.value;
        this.updateVoiceMessage();
        this.updateTextControls();
    }

    selectedVoice() {
        return this.voices.find(voice => voice.id === this.elements['voice-select'].value);
    }

    setVoiceMessage(key, error = false) {
        this.voiceMessageKey = key;
        this.voiceMessageError = error;
        this.updateVoiceMessage();
    }

    updateVoiceMessage() {
        const element = this.elements['voice-message'];
        let key = this.voiceMessageKey;
        if (!key) {
            const voice = this.selectedVoice();
            if (this.macVoices === undefined) key = 'loadingVoices';
            else if (!voice) key = 'missingVoice';
            else if (voice.source === 'mac') key = 'macVoiceNote';
            else key = voice.local ? 'localVoiceNote' : 'browserVoiceNote';
        }
        element.textContent = this.t(key);
        element.classList.toggle('error', Boolean(this.voiceMessageKey) && this.voiceMessageError);
    }

    async speak(text) {
        const voice = this.selectedVoice();
        if (!voice || !text.trim()) return;
        this.stopSpeech();
        if (text.length > MAX_SPEECH_CHARACTERS) {
            this.setVoiceMessage('speechTooLong', true); // the draft itself is kept
            return;
        }
        const request = this.speechRequest;
        this.setVoiceMessage('speaking');
        try {
            if (voice.source === 'mac') await this.playMacSpeech(text, voice, request);
            else this.playBrowserSpeech(text, voice, request);
        } catch (error) {
            this.failSpeech(request, speechErrorKey(error));
        }
    }

    async playMacSpeech(text, voice, request) {
        this.speechDownload = new AbortController();
        const response = await fetch('/api/speech', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text, voice: voice.name }),
            signal: this.speechDownload.signal,
        });
        if (!response.ok) {
            throw Object.assign(new Error(`speech request failed: ${response.status}`), { status: response.status });
        }
        const audioData = await response.blob();
        if (request !== this.speechRequest) return; // superseded while the audio was prepared
        const audio = new Audio(URL.createObjectURL(audioData));
        this.audio = audio;
        audio.onended = () => this.finishSpeech(request);
        audio.onerror = () => this.failSpeech(request, 'speechError');
        await audio.play(); // rejects with NotAllowedError if the browser blocks playback
    }

    playBrowserSpeech(text, voice, request) {
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.voice = voice.browserVoice;
        utterance.lang = voice.browserVoice.lang;
        utterance.rate = 0.9;
        utterance.onend = () => this.finishSpeech(request);
        utterance.onerror = event => {
            // A cancel/interruption is not a failure: end quietly. Stale requests are ignored
            // inside finishSpeech/failSpeech.
            if (isExpectedSpeechInterruption(event.error)) this.finishSpeech(request);
            else this.failSpeech(request, speechErrorKey(event.error));
        };
        // Keep a reference: Chrome can drop an unreferenced utterance before it finishes.
        this.utterance = utterance;
        window.speechSynthesis.speak(utterance);
    }

    finishSpeech(request) {
        if (request !== this.speechRequest) return;
        this.releaseAudio();
        this.utterance = null;
        this.voiceMessageKey = null;
        this.updateVoiceMessage();
    }

    failSpeech(request, key) {
        if (request !== this.speechRequest) return;
        this.releaseAudio();
        this.utterance = null;
        this.setVoiceMessage(key, true);
    }

    stopSpeech() {
        this.speechRequest += 1; // makes callbacks of the stopped request stale
        this.speechDownload?.abort();
        this.speechDownload = null;
        this.releaseAudio();
        this.utterance = null;
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    }

    releaseAudio() {
        if (!this.audio) return;
        this.audio.onended = null;
        this.audio.onerror = null;
        this.audio.pause();
        URL.revokeObjectURL(this.audio.src);
        this.audio = null;
    }

    // ----- Vocabulary -----------------------------------------------------------------

    async loadVocabulary() {
        try {
            let data = window.ISHARAH_PREVIEW_DATA;
            if (!data) {
                const response = await fetch('/api/vocabulary');
                if (!response.ok) throw new Error(`vocabulary request failed: ${response.status}`);
                data = await response.json();
            }
            this.vocabulary = data.words;
            this.vocabularyState = 'ready';
        } catch {
            this.vocabularyState = 'failed';
        }
        this.renderVocabulary();
    }

    renderVocabulary() {
        const count = this.elements['vocabulary-count'];
        const list = this.elements['vocabulary-list'];
        list.replaceChildren();
        if (this.vocabularyState !== 'ready') {
            count.textContent = this.t(this.vocabularyState === 'loading' ? 'vocabularyLoading' : 'vocabularyUnavailable');
            if (this.vocabularyState === 'failed') list.textContent = this.t('vocabularyFailed');
            return;
        }
        count.textContent = `(${this.vocabulary.length})`;
        // Search and show only the active language's labels.
        const search = this.elements['word-search'].value.trim().toLocaleLowerCase();
        const matches = this.vocabulary.filter(word => word[this.language].toLocaleLowerCase().includes(search));
        for (const word of matches) {
            const card = document.createElement('div');
            card.className = 'word-card';
            card.lang = this.language;
            card.dir = this.language === 'ar' ? 'rtl' : 'ltr';
            card.textContent = word[this.language];
            list.append(card);
        }
        if (!matches.length) list.textContent = this.t('noMatches');
    }
}

window.addEventListener('DOMContentLoaded', () => {
    window.isharah = new IsharahApp();
});
