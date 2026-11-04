"""Verify local model assets; download missing ones only from an explicitly chosen source.

No remote source is configured by default. The historical filename is retained for the
launcher; an owner may set ISHARAH_ASSET_BASE_URL to an authorized HTTPS asset directory.
"""
import os
import ssl
import sys
import tempfile
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from core.assets import ASSETS, ROOT, verified_asset

MAX_ASSET_BYTES = 32 * 1024 * 1024


def asset_base_url(value):
    """Accept an HTTPS directory, without embedding credentials or query-string tokens."""
    parts = urlsplit(value)
    if (parts.scheme != 'https' or not parts.hostname or parts.username is not None
            or parts.password is not None or '?' in value or '#' in value
            or any(character.isspace() for character in value) or '\\' in value):
        raise ValueError('Use an HTTPS asset directory without credentials, query or fragment.')
    parts.port  # Validate a supplied port before making directories or sending requests.
    return value.rstrip('/') + '/'


class HTTPSRedirectsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        if urlsplit(new_url).scheme != 'https':
            raise ValueError('Asset download redirected outside HTTPS.')
        return super().redirect_request(request, response, code, message, headers, new_url)


def tls_context():
    # python.org macOS builds ship without a CA bundle until a global post-install step runs.
    # Use certifi from the project environment instead of changing the system installation.
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def main(root=ROOT, base_url=None):
    root = Path(root)
    pending = []
    for name, digest in ASSETS:
        if verified_asset(root / name, digest):
            print(f'OK {name}')
        else:
            pending.append((name, digest))
    if not pending:
        return 0  # Existing verified assets never require a network connection.

    source = os.environ.get('ISHARAH_ASSET_BASE_URL', '') if base_url is None else base_url
    if not source:
        print('Model assets are missing or invalid. No download source is configured.', file=sys.stderr)
        for name, _ in pending:
            print(f'  {name}', file=sys.stderr)
        print('Copy these files from your authorized model bundle into the paths above, or set '
              'ISHARAH_ASSET_BASE_URL to an authorized HTTPS asset directory, then rerun setup.',
              file=sys.stderr)
        return 1
    try:
        source = asset_base_url(source)
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=tls_context()), HTTPSRedirectsOnly()
        )
    except Exception as error:
        # Do not echo a URL or exception text: it might contain private source details.
        print(f'Invalid asset source or TLS setup ({type(error).__name__}). '
              'Use HTTPS without credentials, query or fragment.', file=sys.stderr)
        return 1

    for name, digest in pending:
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        url = source + name
        print(f'Downloading {name}…', flush=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
                temporary = Path(output.name)
                request = urllib.request.Request(url, headers={'User-Agent': 'Isharah-Private-Setup/1.0'})
                with opener.open(request, timeout=90) as response:
                    total = 0
                    while chunk := response.read(1024 * 1024):
                        total += len(chunk)
                        if total > MAX_ASSET_BYTES:
                            raise ValueError('Unexpected asset size; download stopped.')
                        output.write(chunk)
            if not verified_asset(temporary, digest):
                raise ValueError('Asset hash mismatch. Existing files were not replaced.')
            os.chmod(temporary, 0o644)
            os.replace(temporary, destination)
            print(f'Verified {name}')
        except Exception as error:
            print(f'Download failed for {name} ({type(error).__name__}). '
                  'Existing files were not replaced.', file=sys.stderr)
            return 1
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
