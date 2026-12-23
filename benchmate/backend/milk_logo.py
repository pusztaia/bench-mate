"""Find a milk's logo with AI (Inventory -> Milk -> a carton's dialog, on request only).

The milk's name (nothing else) goes to Google Gemini with Google Search, which answers with the brand's official website.
That page is fetched the same way as the bean import (bean_import: public addresses only, pinned, redirects checked), the
pictures it points to as its logo are downloaded (under milk_store.LOGO_MAX_BYTES, checked by their first bytes, never by what the
server said) and handed back as candidates; the user picks one and it is stored by milk_store.save_logo. Nothing is stored here
and nothing reaches the GaggiMate. Standard library only."""
from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import bean_import
import gemini_client
import milk_store
from gemini_client import GeminiError

MAX_CANDIDATES = 4
MAX_TRIES = 8
CANDIDATE_MAX_BYTES = 1024 * 1024   # a product photo is large; the browser shrinks the one picked before it is saved (milk_store.LOGO_MAX_BYTES)
IMAGE_ACCEPT = 'image/svg+xml,image/png,image/jpeg,image/webp,image/*;q=0.8'

INSTRUCTION = """You find the official website of a milk or plant-milk brand for a home coffee app. You get JSON with the
brand's name as written on the carton. Use the web search. Answer with the address of the brand's own website (its home page,
https), never a shop, a wiki, a social network or a news article. If you are not sure which website is the brand's, or there is
none, answer with an empty string. Plain JSON, no markdown."""
SCHEMA = {'type': 'OBJECT', 'properties': {'website': {'type': 'STRING'}}, 'required': ['website']}


def parse_website(text):
    """The website of Gemini's answer as a public-looking http(s) address, or ''."""
    try:
        value = json.loads(text).get('website') or ''
    except (ValueError, AttributeError):
        raise ValueError('the answer was not the expected JSON') from None
    value = str(value).strip()
    parts = urlsplit(value if '://' in value else 'https://' + value) if value else None
    if not parts or parts.scheme not in ('http', 'https') or not parts.hostname or '.' not in parts.hostname or parts.username or parts.password:
        return ''
    return f'{parts.scheme}://{parts.netloc}/'


class _Pictures(HTMLParser):
    """The pictures a page offers, best first. A brand's home page (`product` False): the JSON-LD logo, an image called logo, the touch
    icon, the icon, og:image. A product page (`product` True): og:image / twitter:image / the JSON-LD product image, then the logos."""

    def __init__(self, product=False):
        super().__init__(convert_charrefs=True)
        self.product = product
        self.found = []        # (rank, url)
        self._ld = False
        self._ld_text = []

    def _add(self, rank, url):
        if url and not url.startswith('data:'):
            self.found.append((rank, url.strip()))

    def handle_starttag(self, tag, attrs):
        a = {k: (v or '') for k, v in attrs}
        if tag == 'script' and 'ld+json' in a.get('type', '').lower():
            self._ld, self._ld_text = True, []
        elif tag == 'img':
            marks = ' '.join(a.get(k, '') for k in ('src', 'alt', 'class', 'id', 'data-src')).lower()
            if 'logo' in marks:
                self._add(2 if self.product else 1, a.get('src') or a.get('data-src'))
        elif tag == 'link':
            rel = a.get('rel', '').lower()
            if 'apple-touch-icon' in rel:
                self._add(3 if self.product else 2, a.get('href'))
            elif 'icon' in rel:
                self._add(4 if self.product else 3, a.get('href'))
        elif tag == 'meta' and (a.get('property', '') or a.get('name', '')).lower() in ('og:image', 'og:image:secure_url', 'twitter:image'):
            self._add(0 if self.product else 4, a.get('content'))

    def handle_data(self, data):
        if self._ld:
            self._ld_text.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self._ld:
            self._ld = False
            try:
                node = json.loads(''.join(self._ld_text))
            except ValueError:
                return
            self._walk(node)

    def _walk(self, node):
        """The JSON-LD nodes (also inside @graph and lists): a logo, and the image of a Product."""
        if isinstance(node, list):
            for item in node:
                self._walk(item)
            return
        if not isinstance(node, dict):
            return
        kind = node.get('@type')
        kinds = [kind] if isinstance(kind, str) else [k for k in (kind or []) if isinstance(k, str)]
        for url in _urls(node.get('logo')):
            self._add(1 if self.product else 0, url)
        if 'Product' in kinds:
            for url in _urls(node.get('image')):
                self._add(0 if self.product else 5, url)
        self._walk(node.get('@graph'))


def _urls(value):
    """The addresses in a JSON-LD image value: a string, an ImageObject, or a list of them."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return _urls(value.get('url') or value.get('contentUrl'))
    if isinstance(value, list):
        return [u for v in value[:6] for u in _urls(v)]
    return []


def candidate_urls(html, base_url, product=False):
    """Up to MAX_TRIES absolute picture addresses of a page, best first, without repeats."""
    reader = _Pictures(product)
    try:
        reader.feed(html)
    except Exception:  # noqa: BLE001  (a broken page: what was read so far still counts)
        pass
    seen, out = set(), []
    for _, url in sorted(reader.found, key=lambda x: x[0]):
        full = urljoin(base_url, url)
        if urlsplit(full).scheme in ('http', 'https') and full not in seen:
            seen.add(full)
            out.append(full)
    return out[:MAX_TRIES]


def _picture(url):
    """One picture as a data URL, or None when it cannot be fetched or is not an acceptable picture."""
    try:
        _, body, _ = bean_import.fetch_resource(url, accept=IMAGE_ACCEPT, max_bytes=CANDIDATE_MAX_BYTES, timeout=8,
                                                type_ok=lambda ct: True, not_ok=lambda ct: '', too_big='picture too large')
        return milk_store.to_data_url(body, CANDIDATE_MAX_BYTES)
    except (bean_import.BeanImportError, ValueError):
        return None


def find(name, url=None):
    """{website, candidates: [{url, image (a data URL)}], message}. With `url` (the product page the user typed) that page is read and no AI is
    asked: its product picture first, then its logos. Without: the milk's name goes to Gemini, which names the brand's website (no AI set up:
    GeminiError 503, nothing sent), and the logo pictures of its home page come back."""
    name = milk_store._text(name, 60)
    url = milk_store._text(url, 300)
    if not name and not url:
        raise ValueError('give the milk a name first')
    if url and not milk_store._SITE_RE.match(url):
        raise ValueError('the website must start with http:// or https://')
    if url:
        website = url
    else:
        if not gemini_client.available():
            raise GeminiError(gemini_client.status()['reason'], 503)
        answer, _model, _web = gemini_client.generate(INSTRUCTION, json.dumps({'brand': name}, ensure_ascii=False), max_output_tokens=1024,
                                                      response_schema=SCHEMA, search=True, validate=parse_website)
        website = parse_website(answer)
        if not website:
            return {'website': '', 'candidates': [], 'message': f'Could not tell which website is the brand "{name}".'}
    try:
        final, html = bean_import.fetch_page(website)
    except bean_import.BeanImportError as e:
        return {'website': website, 'candidates': [], 'message': f'The website could not be read: {e}'}
    out = []
    for found in candidate_urls(html, final, product=bool(url)):
        image = _picture(found)
        if image and all(c['image'] != image for c in out):
            out.append({'url': found, 'image': image})
        if len(out) >= MAX_CANDIDATES:
            break
    return {'website': final, 'candidates': out, 'message': '' if out else 'The website offers no logo picture that can be used.'}
