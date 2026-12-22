"""List every expected value that differs from another commit, for the reviewer.

    python check/compare_with_base.py origin/main

The list is Markdown. The exit code is 1 if the files of an existing id changed:
libraries refer to a case by its id, so changed files get a new id.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_KEYS = ('open', 'parts', 'expect', 'metadata', 'hints')


def index_cases(text):
    return {case['id']: case for case in json.loads(text)['cases']}


def read_base(commit):
    listing = subprocess.run(['git', 'ls-tree', '--name-only', commit, 'manifest.json'],
                             cwd=ROOT, check=True, capture_output=True, text=True)
    if not listing.stdout.strip():
        return {}
    shown = subprocess.run(['git', 'show', f'{commit}:manifest.json'],
                           cwd=ROOT, check=True, capture_output=True)
    return index_cases(shown.stdout)


def main(commit):
    base = read_base(commit)
    current = index_cases((ROOT / 'manifest.json').read_text(encoding='utf-8'))

    print(f'## Expected values compared with {commit}\n')
    for name in sorted(current.keys() - base.keys()):
        print(f'- **New** `{name}`: `{json.dumps(current[name]["expect"])}`')
    for name in sorted(base.keys() - current.keys()):
        print(f'- **Removed** `{name}`')

    changed_files = []
    num_changed = 0
    for name in sorted(current.keys() & base.keys()):
        for key in EXPECTED_KEYS:
            old, new = base[name].get(key), current[name].get(key)
            if old != new:
                num_changed += 1
                print(f'- **Changed** `{name}`, {key}: '
                      f'`{json.dumps(old)}` is now `{json.dumps(new)}`')
        if base[name]['files'] != current[name]['files']:
            changed_files.append(name)
            print(f'- **Error** `{name}`: the files changed. Give the new files a new id.')

    if not num_changed:
        print('\nNo expected value of an existing case changed.')
    return 1 if changed_files else 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
