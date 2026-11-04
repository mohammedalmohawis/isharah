// A deliberately small stand-in for the browser, just enough to run IsharahApp in Node.
// Elements come from the real static/index.html (every tag with an id or data-i18n*).
// Network, camera, audio and speech are fakes the test controls. This proves page logic,
// not real browser rendering, camera access or audible speech.
import { readFileSync } from 'node:fs';

class FakeElement {
    constructor(tag, attributes = {}) {
        this.tagName = tag.toUpperCase();
        this.attributes = { ...attributes };
        this.id = attributes.id;
        this.dataset = {};
        for (const [name, value] of Object.entries(attributes)) {
            if (name.startsWith('data-')) {
                this.dataset[name.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = value;
            }
        }
        this.textContent = '';
        if (tag !== 'select') this.value = '';
        this.disabled = 'disabled' in attributes;
        this.hidden = 'hidden' in attributes;
        this.checked = false;
        this.children = [];
        this.style = {};
        this.lang = '';
        this.dir = '';
        const classes = new Set();
        this.classList = {
            toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
            contains: name => classes.has(name),
        };
    }

    setAttribute(name, value) { this.attributes[name] = String(value); }
    getAttribute(name) { return this.attributes[name] ?? null; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; this.textContent = ''; }
    click() { this.onclick?.(); }
}

// <select> like the browser's: with nothing chosen, the first option is selected; choosing a
// value that is not one of the options selects nothing (value ''); removing options resets it.
class FakeSelect extends FakeElement {
    constructor(tag, attributes) {
        super(tag, attributes);
        this.options = [];
        this.chosen = undefined;
    }

    get value() {
        if (this.chosen === undefined) return this.options[0]?.value ?? '';
        return this.options.some(option => option.value === this.chosen) ? this.chosen : '';
    }

    set value(value) { this.chosen = value; }
    add(option) { this.options.push(option); }
    replaceChildren() { this.options = []; this.chosen = undefined; }
    get selectedText() { return this.options.find(option => option.value === this.value)?.text ?? ''; }
}

function parseElements(html) {
    const elements = [];
    for (const [, tag, rawAttributes] of html.matchAll(/<(\w+)([^>]*)>/g)) {
        const attributes = {};
        for (const [, name, value] of rawAttributes.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) attributes[name] = value ?? '';
        if (!('id' in attributes) && !Object.keys(attributes).some(name => name.startsWith('data-i18n'))) continue;
        elements.push(tag === 'select' ? new FakeSelect(tag, attributes) : new FakeElement(tag, attributes));
    }
    // The page's own language <select> lists its two options in HTML.
    const languageSelect = elements.find(element => element.id === 'ui-language');
    languageSelect.add({ text: 'العربية', value: 'ar' });
    languageSelect.add({ text: 'English', value: 'en' });
    return elements;
}

export function jsonResponse(body, status = 200) {
    return { ok: status < 400, status, json: async () => body, blob: async () => new Blob([JSON.stringify(body)]) };
}

// Installs fresh globals and returns handles the test can inspect or change.
export function installFakeBrowser({ routes = {}, browserVoices = [] } = {}) {
    const html = readFileSync(new URL('../static/index.html', import.meta.url), 'utf8');
    const elements = parseElements(html);
    const byId = Object.fromEntries(elements.filter(element => element.id).map(element => [element.id, element]));
    const fake = { byId, spoken: [], audios: [], requests: [], cameraError: null, playError: null, routes: {
        '/api/health': () => jsonResponse({ ready: true, missing_assets: [] }),
        '/api/voices': () => jsonResponse({ ar: ['Majed'], en: ['Samantha', 'Daniel'] }),
        '/api/vocabulary': () => jsonResponse({ words: [{ ar: 'مستشفى', en: 'hospital' }, { ar: 'بيت', en: 'house' }] }),
        '/api/speech': () => ({ ok: true, status: 200, blob: async () => new Blob(['RIFF']) }),
        ...routes,
    } };

    globalThis.document = {
        documentElement: { lang: 'ar', dir: 'rtl' },
        title: '',
        createElement: tag => new FakeElement(tag),
        createTextNode: text => ({ textContent: text }),
        querySelectorAll(selector) {
            const attribute = selector.match(/^\[([\w-]+)\]$/)[1];
            return elements.filter(element => attribute in element.attributes);
        },
    };
    globalThis.window = {
        location: { protocol: 'http:', host: '127.0.0.1:8000' },
        addEventListener() {},
        setTimeout,
        setInterval,
        clearInterval,
        speechSynthesis: {
            getVoices: () => browserVoices,
            speak: utterance => fake.spoken.push(utterance),
            cancel() {},
            addEventListener() {},
        },
    };
    globalThis.Option = class { constructor(text, value) { this.text = text; this.value = value; } };
    globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    globalThis.Audio = class {
        constructor(src) { this.src = src; this.paused = false; fake.audios.push(this); }
        play() { return fake.playError ? Promise.reject(fake.playError) : Promise.resolve(); }
        pause() { this.paused = true; }
    };
    globalThis.WebSocket = class { static OPEN = 1; };
    globalThis.fetch = async (path, options = {}) => {
        fake.requests.push({ path, options });
        return fake.routes[path]();
    };
    Object.defineProperty(globalThis, 'navigator', {
        configurable: true,
        value: { mediaDevices: { getUserMedia: async () => { throw fake.cameraError ?? new Error('no camera in tests'); } } },
    });
    return fake;
}

// Lets pending promises (fetch, json, play) settle.
export async function settle() {
    for (let i = 0; i < 5; i += 1) await new Promise(resolve => setTimeout(resolve, 0));
}
