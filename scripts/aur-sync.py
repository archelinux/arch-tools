#!/usr/bin/env python3
"""Keep AUR in step with this repository and the archelinux distro recipes.

  scripts/aur-sync.py --distro ../archelinux           # report and test-build
  scripts/aur-sync.py --distro ../archelinux --push    # also publish to AUR

Recipes under aur/ are published as written. Recipes under distro/ are
regenerated from the distro's pkgs/ directory, with sources pinned to a commit.
A package is built and pushed only when its version differs from AUR.
Needs git, docker and, for --push, an SSH key registered with AUR
(configure it for aur.archlinux.org in ~/.ssh/config, or set GIT_SSH_COMMAND).
"""
import argparse, os, pathlib, posixpath, re, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DISTRO = ['arche-agent-desktop', 'arche-agentic-core', 'arche-base', 'arche-cuda',
          'arche-swayfx', 'arche-tui-stack', 'arche-zsh']
# These need their real dependencies to compile; the others only need these tools.
NEEDS_DEPS = {'arche-agent-desktop'}
TOOLS = 'git zsh libmtp zoxide direnv'
RAW = 'https://raw.githubusercontent.com/archelinux/archelinux'
MAINTAINER = '# Maintainer: archelinux maintainers (https://github.com/archelinux/archelinux/issues)'

def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, **kw).stdout

def replace_once(text, old, new):
    if text.count(old) != 1:
        sys.exit(f'distro recipe changed, update aur-sync.py: expected once: {old!r}')
    return text.replace(old, new)

def generate(distro, ref, pkg):
    def git(*a): return run('git', '-C', distro, *a)
    commit = git('rev-parse', ref).strip()
    modes = {}
    for line in git('ls-tree', '-r', commit).splitlines():
        meta, path = line.split('\t', 1)
        modes[path] = meta.split()[0]

    def resolve(path):  # raw.githubusercontent.com does not follow symlinks
        while modes.get(path) == '120000':
            target = git('show', f'{commit}:{path}')
            path = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
        if path not in modes:
            sys.exit(f'{pkg}: missing source {path}')
        return path

    text = git('show', f'{commit}:pkgs/{pkg}/PKGBUILD')
    text = re.sub(r'^# Maintainer:.*$', MAINTAINER, text, count=1, flags=re.M)
    if pkg == 'arche-tui-stack':  # arche-waybar-github is its own AUR package
        text = replace_once(text, ' arche-waybar-github)\n', ')\n')
        text = re.sub(r'^package_arche-waybar-github\(\) \{.*?^\}\n', '', text, flags=re.M | re.S)
        sources = re.search(r'^source=\((.*)\)$', text, re.M)
        sums = re.search(r'^sha256sums=\((.*)\)$', text, re.M)
        pairs = list(zip(re.findall(r"'([^']*)'", sources[1]), re.findall(r"'([^']*)'", sums[1])))
        pairs = [p for p in pairs if not p[0].startswith('arche-waybar-github::')]
        text = text.replace(sources[0], 'source=(%s)' % ' '.join(f"'{s}'" for s, _ in pairs))
        text = text.replace(sums[0], 'sha256sums=(%s)' % ' '.join(f"'{h}'" for _, h in pairs))
    if pkg == 'arche-base':
        text = replace_once(text, "conflicts=('paccache-hook')", "conflicts=('paccache-hook' 'arche-rollback')")

    def pin(match):
        items = []
        for quote, name in re.findall(r"""(['"])(.*?)\1""", match[1]):
            if '://' in name:
                items.append(quote + name + quote)
            else:
                items.append(f"'{name}::{RAW}/{commit}/{resolve(f'pkgs/{pkg}/{name}')}'")
        return 'source=(%s)' % '\n        '.join(items)
    return re.sub(r'^source=\((.*?)\)$', pin, text, flags=re.M | re.S)

def version(srcinfo):
    found = dict(re.findall(r'^\t(epoch|pkgver|pkgrel) = (.*)$', srcinfo, re.M))
    return f"{found.get('epoch', '0')}:{found.get('pkgver')}-{found.get('pkgrel')}"

def recipe_version(pkgbuild):
    found = dict(re.findall(r'^(epoch|pkgver|pkgrel)=[\'"]?([^\'"\s]+)', pkgbuild, re.M))
    return f"{found.get('epoch', '0')}:{found['pkgver']}-{found['pkgrel']}"

def build(workdir, pkg):
    """Build in a clean Arch container and return the generated .SRCINFO."""
    flags = '-s' if pkg in NEEDS_DEPS else '-d'
    script = f'''set -e
printf 'Server = %s/$repo/os/$arch\\n' https://mirrors.kernel.org/archlinux https://geo.mirror.pkgbuild.com https://fastly.mirror.pkgbuild.com https://mirror.rackspace.com/archlinux > /etc/pacman.d/mirrorlist
sed -i 's/^\\[options\\]/[options]\\nDisableDownloadTimeout/' /etc/pacman.conf
for try in 1 2 3 4; do pacman -Syu --noconfirm --needed {TOOLS} >&2 && break; done
useradd -m b; echo 'b ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/b
cp -r /recipe /tmp/r; rm -rf /tmp/r/.git; chown -R b /tmp/r; cd /tmp/r
for try in 1 2 3; do su b -c 'makepkg -f {flags} --noconfirm' >&2 && break; [ $try = 3 ] && exit 1; done
su b -c 'makepkg --printsrcinfo'
'''
    return run('docker', 'run', '--rm', '-v', f'{workdir}:/recipe:ro',
               'archlinux:base-devel', 'bash', '-c', script)

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--distro', required=True, help='checkout of archelinux/archelinux')
    parser.add_argument('--ref', default='origin/main', help='distro revision to publish')
    parser.add_argument('--push', action='store_true', help='publish changed packages to AUR')
    parser.add_argument('packages', nargs='*', help='limit to these packages')
    args = parser.parse_args()
    run('git', '-C', args.distro, 'fetch', '-q', 'origin')
    names = sorted(DISTRO + [p.name for p in (ROOT / 'aur').iterdir() if p.is_dir()])
    unknown = set(args.packages) - set(names)
    if unknown:
        sys.exit(f'unknown packages: {", ".join(sorted(unknown))}')
    failed = []
    for pkg in args.packages or names:
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp) / pkg
            try:
                run('git', 'clone', '-q', f'ssh://aur@aur.archlinux.org/{pkg}.git', str(repo))
                if pkg in DISTRO:
                    recipe = generate(args.distro, args.ref, pkg)
                else:
                    recipe = (ROOT / 'aur' / pkg / 'PKGBUILD').read_text()
                info = repo / '.SRCINFO'
                published = version(info.read_text()) if info.exists() else None
                wanted = recipe_version(recipe)
                if published == wanted:
                    print(f'current   {pkg} {wanted}', flush=True)
                    continue
                print(f'outdated  {pkg} AUR={published} source={wanted}; building', flush=True)
                (repo / 'PKGBUILD').write_text(recipe)
                srcinfo = build(repo, pkg)
                info.write_text(srcinfo)
                if pkg in DISTRO:
                    out = ROOT / 'distro' / pkg
                    out.mkdir(parents=True, exist_ok=True)
                    shutil.copy(repo / 'PKGBUILD', out)
                    shutil.copy(info, out)
                if args.push:
                    run('git', '-C', str(repo), 'add', 'PKGBUILD', '.SRCINFO')
                    run('git', '-C', str(repo), 'commit', '-qm', f'Update to {wanted.removeprefix("0:")}')
                    run('git', '-C', str(repo), 'push', '-q', 'origin', 'HEAD:master')
                    print(f'pushed    {pkg}', flush=True)
                else:
                    print(f'built     {pkg} (dry run, use --push to publish)', flush=True)
            except subprocess.CalledProcessError as error:
                print(f'FAILED    {pkg}: {" ".join(map(str, error.cmd[:4]))}', flush=True)
                failed.append(pkg)
    if failed:
        sys.exit(f'failed: {", ".join(failed)}')

if __name__ == '__main__':
    main()
