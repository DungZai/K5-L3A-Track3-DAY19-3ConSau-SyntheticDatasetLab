"""Download a pinned Windows CPU runtime and official Qwen GGUF (no pip/API key)."""
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / '.local'
RELEASE = 'b12939'
REPO = 'Qwen/Qwen2.5-0.5B-Instruct-GGUF'
MODEL = 'qwen2.5-0.5b-instruct-q4_k_m.gguf'


def fetch_json(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def download(url, target):
    partial = target.with_suffix(target.suffix + '.part')
    print(f'Downloading {target.name}', flush=True)
    urllib.request.urlretrieve(url, partial)
    partial.replace(target)


def main():
    LOCAL.mkdir(exist_ok=True)
    release = fetch_json(f'https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{RELEASE}')
    asset = next(a for a in release['assets'] if a['name'].endswith('bin-win-cpu-x64.zip'))
    archive = LOCAL / asset['name']
    if not archive.exists():
        download(asset['browser_download_url'], archive)
    runtime = LOCAL / 'llama'
    runtime.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for item in bundle.infolist():
            if not (runtime / item.filename).resolve().is_relative_to(runtime.resolve()):
                raise ValueError('Unsafe archive path')
        bundle.extractall(runtime)
    metadata = fetch_json(f'https://huggingface.co/api/models/{REPO}?blobs=true')
    revision = metadata['sha']
    expected = next(f['lfs']['sha256'] for f in metadata['siblings'] if f['rfilename'] == MODEL)
    model = LOCAL / MODEL
    if not model.exists():
        download(f'https://huggingface.co/{REPO}/resolve/{revision}/{MODEL}', model)
    actual = hashlib.file_digest(model.open('rb'), 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('GGUF SHA256 mismatch; remove the corrupt model and retry')
    provenance = dict(repo=REPO, revision=revision, model=MODEL, sha256=actual,
                      runtime_release=RELEASE, runtime_url=asset['browser_download_url'],
                      runtime_sha256=hashlib.file_digest(archive.open('rb'), 'sha256').hexdigest())
    (LOCAL / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(provenance, indent=2))
    print('Server executable:', next(runtime.rglob('llama-server.exe')))


if __name__ == '__main__':
    main()
