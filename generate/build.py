"""Write all generated files and manifest.json from cases.yaml.

    python generate/build.py

files/valid and files/invalid are deleted and written again.
"""

import hashlib
import json
import shutil
from pathlib import Path

import yaml

from writers import WRITERS

ROOT = Path(__file__).resolve().parent.parent
VALID_KEYS = {'id', 'open', 'parts', 'writer', 'expect', 'metadata', 'hints', 'source'}
INVALID_KEYS = {'id', 'open', 'parts', 'base', 'change', 'expect', 'hints'}
OPTIONAL_KEYS = {'parts', 'metadata', 'hints'}


def check_keys(case, valid_ids):
    is_invalid = case['id'].startswith('invalid/')
    allowed = INVALID_KEYS if is_invalid else VALID_KEYS
    unknown = case.keys() - allowed
    missing = allowed - OPTIONAL_KEYS - case.keys()
    if unknown or missing:
        raise ValueError(f"{case['id']}: unknown keys {unknown}, missing keys {missing}")
    if is_invalid and (case['expect'] != 'error' or case['base'] not in valid_ids):
        raise ValueError(f"{case['id']}: needs expect: error and an existing base")


def case_folder(case_id):
    prefix = '' if case_id.startswith('invalid/') else 'valid/'
    return f'files/{prefix}{case_id}'


def describe_file(path):
    content = path.read_bytes()
    return {'name': path.name, 'bytes': len(content),
            'sha256': hashlib.sha256(content).hexdigest()}


def main():
    cases = yaml.safe_load((ROOT / 'cases.yaml').read_text(encoding='utf-8'))
    ids = [case['id'] for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError('cases.yaml has an id twice')
    if set(ids) != WRITERS.keys():
        raise ValueError(f'Only in cases.yaml or only in writers.py: {set(ids) ^ WRITERS.keys()}')
    for case in cases:
        check_keys(case, {name for name in ids if not name.startswith('invalid/')})

    for name in ('valid', 'invalid'):
        shutil.rmtree(ROOT / 'files' / name, ignore_errors=True)

    entries = []
    for case in cases:
        folder = ROOT / case_folder(case['id'])
        folder.mkdir(parents=True)
        WRITERS[case['id']](folder)
        files = [describe_file(path) for path in sorted(folder.iterdir())]
        names = {file['name'] for file in files}
        if not names >= {case['open'], *case.get('parts', [])}:
            raise ValueError(f"{case['id']}: a file named in cases.yaml was not written")
        entries.append({'id': case['id'], 'folder': case_folder(case['id']),
                        **{key: value for key, value in case.items() if key != 'id'},
                        'files': files})

    text = json.dumps({'format': 1, 'cases': entries}, indent=2, ensure_ascii=False)
    (ROOT / 'manifest.json').write_text(text + '\n', encoding='utf-8', newline='\n')
    print(f'Wrote {len(entries)} cases')


if __name__ == '__main__':
    main()
