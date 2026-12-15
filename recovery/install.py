"""Install or remove the current user's standalone Bash hook."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
DEST = Path.home() / '.local/share/herdr-tools/recovery'
RC = (Path.home() / '.bashrc').resolve()
FILES = ('recovery.py', 'recovery.bash')
BLOCK = b'''
# >>> herdr-tools recovery >>>
if [[ -r ~/.local/share/herdr-tools/recovery/recovery.bash ]]; then
    source ~/.local/share/herdr-tools/recovery/recovery.bash
fi
# <<< herdr-tools recovery <<<
'''


def replace(target, data):
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        temp.write(data)
    path = Path(temp.name)
    try:
        if target.exists():
            shutil.copymode(target, path)
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uninstall', action='store_true')
    remove = parser.parse_args().uninstall
    rc = RC.read_bytes() if RC.exists() else b''
    if b'herdr-tools recovery' in rc and rc.count(BLOCK) != 1:
        sys.exit('The recovery block in ~/.bashrc has changed. Inspect it before continuing.')
    if remove:
        if BLOCK in rc:
            replace(RC, rc.replace(BLOCK, b''))
        for name in FILES:
            path = DEST / name
            if path.is_file() and not path.is_symlink():
                if path.read_bytes() == (SOURCE / name).read_bytes():
                    path.unlink()
                else:
                    print('Kept modified file:', path)
        print('Recovery disabled for new shells. Session data was not removed.')
        return

    if sys.platform != 'linux' or sys.version_info < (3, 10):
        sys.exit('Requires Linux and Python 3.10+.')
    for command in ('hc', 'bash', 'ps', 'python3'):
        if not shutil.which(command):
            sys.exit(f'Missing command: {command}')
    if b'recovery.bash' in rc.replace(BLOCK, b''):
        sys.exit('Another recovery hook is already in ~/.bashrc. Do not load two hooks.')
    subprocess.run(['bash', '-n', SOURCE / 'recovery.bash'], check=True)
    subprocess.run(['bash', '-n'], input=rc if BLOCK in rc else rc + BLOCK, check=True)
    DEST.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in FILES:
        path = DEST / name
        if path.is_symlink() or (path.exists() and BLOCK not in rc and path.read_bytes() != (SOURCE / name).read_bytes()):
            sys.exit(f'Refusing to overwrite {path}')
    for name in FILES:
        replace(DEST / name, (SOURCE / name).read_bytes())
    if BLOCK not in rc:
        replace(RC, rc + BLOCK)
    print('Recovery installed. Open a new Herdr Core terminal to use it.')


if __name__ == '__main__':
    main()
