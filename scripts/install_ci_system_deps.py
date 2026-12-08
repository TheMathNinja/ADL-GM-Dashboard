"""Install missing CI system packages using Ubuntu's signed indexes."""

import concurrent.futures
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

PACKAGES = [
    'r-base', 'r-base-dev', 'libcurl4-openssl-dev', 'libfontconfig1-dev',
    'libfreetype-dev', 'libfribidi-dev', 'libharfbuzz-dev', 'libjpeg-dev',
    'libpng-dev', 'libssl-dev', 'libtiff5-dev', 'libxml2-dev', 'libuv1-dev',
    'libnode-dev', 'pkg-config',
]
ARCHIVE = 'https://archive.ubuntu.com/ubuntu'
SECURITY = 'https://security.ubuntu.com/ubuntu'
FALLBACK = 'https://mirrors.edge.kernel.org/ubuntu'
AZURE = 'https://azure.archive.ubuntu.com/ubuntu'
INDEX_TIMEOUT = 45


def missing_packages():
    result = subprocess.run(
        ['dpkg-query', '-W', '-f=${Package}\t${db:Status-Status}\n', *PACKAGES],
        capture_output=True, text=True,
    )
    installed = {
        line.split('\t', 1)[0] for line in result.stdout.splitlines()
        if line.endswith('\tinstalled')
    }
    return [package for package in PACKAGES if package not in installed]


def parse_plan(text):
    entries = []
    for line in text.splitlines():
        if not line.startswith("'"):
            continue
        fields = shlex.split(line)
        if len(fields) < 3:
            raise ValueError('Incomplete APT download plan')
        url, name, size = fields[:3]
        if not url.startswith('https://') or Path(name).name != name or not name.endswith('.deb') or int(size) <= 0:
            raise ValueError('Unsafe APT download target: ' + repr(fields[:3]))
        entries.append((url, name, int(size)))
    return entries


def download_urls(url):
    parsed = urlsplit(url)
    if parsed.hostname not in {urlsplit(base).hostname for base in (ARCHIVE, SECURITY, FALLBACK, AZURE)} or not parsed.path.startswith('/ubuntu/pool/'):
        raise ValueError('Unexpected Ubuntu package URL: ' + url)
    suffix = parsed.path.removeprefix('/ubuntu')
    bases = (url.removesuffix(suffix), ARCHIVE, AZURE, FALLBACK)
    return list(dict.fromkeys(base + suffix for base in bases))


def apt_indexes(source):
    apt = [
        'sudo', 'apt-get', '-o', f'Dir::Etc::sourcelist={source}',
        '-o', 'Dir::Etc::sourceparts=-', '-o', 'Acquire::Retries=0',
        '-o', 'Acquire::https::Timeout=10', '-o', 'Acquire::Languages=none',
        '-o', 'DPkg::Lock::Timeout=15',
    ]
    for archive, security in ((ARCHIVE, SECURITY), (FALLBACK, FALLBACK)):
        source.write_text(
            f'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] {archive} noble main restricted universe multiverse\n'
            f'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] {archive} noble-updates main restricted universe multiverse\n'
            f'deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] {security} noble-security main restricted universe multiverse\n',
            encoding='ascii',
        )
        try:
            subprocess.run(
                [*apt, '-o', 'APT::Update::Error-Mode=any', 'update', '-qq'],
                check=True, timeout=INDEX_TIMEOUT,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print(f'Ubuntu index refresh failed via {archive}', flush=True)
        else:
            return apt
    raise RuntimeError('Could not refresh signed Ubuntu indexes from either mirror')


def fetch_package(entry, staging):
    url, name, size = entry
    target = staging / name
    transfer_budget = min(90, max(20, (size + 299_999) // 300_000))
    for address in download_urls(url):
        result = subprocess.run([
            'curl', '--fail', '--location', '--silent', '--show-error',
            '--connect-timeout', '8', '--max-time', str(transfer_budget),
            '--speed-limit', '32768', '--speed-time', '8',
            '--output', str(target), address,
        ])
        if result.returncode == 0 and target.stat().st_size == size:
            subprocess.run([
                'sudo', 'install', '-m', '644', str(target),
                f'/var/cache/apt/archives/{name}',
            ], check=True)
            return
    raise RuntimeError(f'No mirror provided a complete download for {name}')


def main():
    if sys.platform != 'linux':
        raise RuntimeError('This installer is only for the Ubuntu CI runner')
    missing = missing_packages()
    if not missing:
        print('Required system packages are already installed. Skipping APT.', flush=True)
        return
    print('Installing missing system packages: ' + ', '.join(missing), flush=True)
    with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as temp:
        staging = Path(temp)
        # The APT sandbox must be able to read the temporary source list.
        staging.chmod(0o755)
        apt = apt_indexes(staging / 'ubuntu.list')
        install = ['--yes', '--no-install-recommends', 'install', *missing]
        plan = subprocess.run(
            [*apt, '--print-uris', '--download-only', *install],
            check=True, capture_output=True, text=True,
        ).stdout
        entries = parse_plan(plan)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda entry: fetch_package(entry, staging), entries))
        print(f'Downloaded {len(entries)} packages. Installing from local archives.', flush=True)
        subprocess.run([*apt, '--no-download', *install], check=True)
    remaining = missing_packages()
    if remaining:
        raise RuntimeError('System packages still missing: ' + ', '.join(remaining))


if __name__ == '__main__':
    main()
