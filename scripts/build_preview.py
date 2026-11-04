"""Build a standalone, offline UI preview from the real frontend source."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT/'static/index.html').read_text()
css = (ROOT/'static/styles.css').read_text()
core = (ROOT/'static/session-core.js').read_text().replace('export ', '')
i18n = (ROOT/'static/i18n.js').read_text().replace('export ', '')
# Inline everything into one classic script: drop module imports (single- or multi-line) and exports.
app = re.sub(r'^import .*?;\n', '', (ROOT/'static/live-signs.js').read_text(), flags=re.MULTILINE | re.DOTALL)
app = app.replace('export class ', 'class ')
svg = (ROOT/'static/mark.svg').read_text().strip()
labels = json.loads((ROOT/'data/KARSL-502_Labels.json').read_text())
words = [{'ar': str(a), 'en': str(b)} for a, b in zip(labels['AR_WORDS'], labels['EN_WORDS'], strict=True)]
html = html.replace('<link rel="stylesheet" href="/static/styles.css">', '<style>'+css+'</style>')
html = html.replace('<script type="module" src="/static/live-signs.js"></script>', '<script>window.ISHARAH_PREVIEW_DATA = '+json.dumps({'words':words},ensure_ascii=False).replace('</', '<\\/')+';\n'+core+'\n'+i18n+'\n'+app+'</script>')
html = html.replace('<img src="/static/mark.svg" width="44" height="44" alt="">', '<span style="width:44px;height:44px;display:block">'+svg+'</span>')
html = html.replace('<link rel="icon" href="/static/mark.svg" type="image/svg+xml">', '')
html = html.replace('href="/"', 'href="#"')
(ROOT/'Preview-Isharah.html').write_text(html)
print('Built Preview-Isharah.html (UI only; recognition disabled).')
