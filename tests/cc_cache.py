"""A compile cache for the C harness tests (not a test module): the same harness with the same compiler, flags and
sources compiles once per machine, and later runs reuse the binary. The cache key hashes the compiler identity, every
argument and the text of every source (and every header sitting directly in an include directory), so a moved or
changed source recompiles. A failed compile is never cached. Set NX2A_TEST_CC_CACHE to move the cache, or to 0/off
to compile without it (`.cache/` is already git-ignored)."""
import hashlib
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _cache():
    where = os.environ.get('NX2A_TEST_CC_CACHE')
    if where is not None:
        return None if where.strip().lower() in ('', '0', 'off') else Path(where)
    return REPO / '.cache' / 'test-cc'


@lru_cache(maxsize=None)
def _version(cc):
    r = subprocess.run([cc, '-dumpversion'], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else 'unknown'


def _key(cc, flags, sources, post):
    h = hashlib.sha256()
    h.update(_version(cc).encode())
    h.update((shutil.which(cc) or cc).encode())
    for part in (*flags, *sources, *post):
        part = str(part)
        h.update(part.encode())
        p = Path(part)
        if p.is_file():
            h.update(p.read_bytes())
        elif p.is_dir():
            for f in sorted(p.rglob('*.h')):
                h.update(f.relative_to(p).as_posix().encode())
                h.update(f.read_bytes())
    return h.hexdigest()


def compile_cached(cc, flags, sources, out, post=()):
    """Compile `sources` as [cc, *flags, *sources, *post, '-o', out], through the cache. Returns the subprocess
    result; a cache hit comes back as a completed, successful process."""
    sources = (sources,) if isinstance(sources, (str, Path)) else tuple(str(s) for s in sources)
    flags, post = tuple(flags), tuple(post)
    out = Path(out)
    if os.name == 'nt' and not out.suffix:
        out = out.with_suffix('.exe')
    cache = _cache()
    if cache is None:
        return subprocess.run([cc, *flags, *sources, *post, '-o', str(out)], capture_output=True, text=True)
    binary = cache / _key(str(cc), flags, sources, post)
    if binary.is_file():
        shutil.copy2(binary, out)
        return subprocess.CompletedProcess([cc], 0, '', '')
    r = subprocess.run([cc, *flags, *sources, *post, '-o', str(out)], capture_output=True, text=True)
    if r.returncode == 0:
        cache.mkdir(parents=True, exist_ok=True)
        tmp = cache / f'.{os.getpid()}.tmp'
        shutil.copy2(out, tmp)
        os.replace(tmp, binary)
    return r
