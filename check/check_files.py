"""Read every generated file with a second reader and compare it with cases.yaml.

    python check/check_files.py

The files are written by tifffile, h5py and numpy. They are read here with rasterio
(which has its own copy of libtiff), pyfive (HDF5 in pure Python) and the Python
standard library. This script does not import the generator.
"""

import array
import json
import math
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pyfive
import rasterio
import yaml

ROOT = Path(__file__).resolve().parent.parent
STACK_ORDER = 'YXCZT'
CLASS_NAMES = {'float32': 'single', 'float64': 'double'}
ARRAY_TYPE_CODES = {'uint8': 'B', 'int16': 'h', 'uint16': 'H', 'single': 'f'}

warnings.filterwarnings('ignore', category=rasterio.errors.NotGeoreferencedWarning)


# ---- Expected values -----------------------------------------------------------------

def stored_value(count, class_name):
    """The pixel rule of README.md for one pixel."""
    if class_name in ('single', 'double'):
        return count + 0.25
    if class_name == 'uint8':
        return count % 251
    if class_name == 'int8':
        return count % 251 - 125
    if class_name.startswith('int'):
        return count - 420
    return count


def expected_pixels(size, class_name):
    values = [stored_value(count, class_name) for count in range(1, math.prod(size) + 1)]
    return np.array(values).reshape(size, order='F')


# ---- Second readers: each returns the array, its dimension letters and its metadata ---

def read_tiff_pages(path):
    """Return the pages as an array (page, sample, row, column) and the tags of page 1."""
    with rasterio.open(path) as file:
        # The names are GTIFF_DIR:<number>:<path>, and rasterio lists 10 before 2.
        names = sorted(file.subdatasets, key=lambda name: int(name.split(':')[1])) or [str(path)]
    pages, tags = [], []
    for name in names:
        with rasterio.open(name) as page:
            pages.append(page.read())
            tags.append(page.tags())
    return np.stack(pages), tags[0]


def parse_imagej_text(tags):
    text = tags.get('TIFFTAG_IMAGEDESCRIPTION', '')
    if not text.startswith('ImageJ='):
        return None
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def read_imagej_metadata(fields, tags):
    if fields.get('unit') != 'um':
        return {}
    pixel_size = [1 / float(tags[f'TIFFTAG_{axis}RESOLUTION']) for axis in 'XY']
    if 'spacing' in fields:
        pixel_size.append(float(fields['spacing']))
    return {'pixel_size_um': pixel_size, 'frame_interval_s': float(fields['finterval'])}


def read_tiff(case, folder):
    names = case.get('parts', [case['open']])
    pages, tags = zip(*(read_tiff_pages(folder / name) for name in names))
    pages, tags = np.concatenate(pages), tags[0]
    num_pages, num_samples = pages.shape[:2]

    # Lengths of the dimensions along the pages, slowest first.
    fields = parse_imagej_text(tags)
    metadata = {}
    if fields:
        lengths = {'T': 'frames', 'Z': 'slices', 'C': 'channels'}
        lengths = {letter: int(fields.get(name, 1)) for letter, name in lengths.items()}
        metadata = read_imagej_metadata(fields, tags)
        if int(fields['images']) != num_pages:
            raise ValueError('The ImageJ text and the number of images differ')
    elif re.search(r'ch\d+_part_\d+', names[0]):
        num_channels = len({re.search(r'ch(\d+)_part_', name)[1] for name in names})
        lengths = {'C': num_channels, 'T': num_pages // num_channels}
    else:
        lengths = {'T': num_pages}

    if num_samples > 1:
        return pages.reshape(*lengths.values(), *pages.shape[1:]), [*lengths, *'CYX'], metadata
    return pages.reshape(*lengths.values(), *pages.shape[2:]), [*lengths, *'YX'], metadata


def read_hdf5(case, folder):
    hints = case['hints']
    with pyfive.File(folder / case['open']) as file:
        dataset = file[hints['dataset']]
        if dataset.dtype.kind not in 'iuf':
            raise ValueError(f'Datatype {dataset.dtype} is not a number')
        if 'DIMENSION_LABELS' in dataset.attrs:
            if 'data_order' in hints:
                raise ValueError('data_order repeats what the file says')
            labels = [label.decode() if isinstance(label, bytes) else str(label)
                      for label in dataset.attrs['DIMENSION_LABELS']]
            order = [label.upper() for label in labels]
        else:
            order = list(reversed(hints['data_order']))
        return np.asarray(dataset[()]), order, {}


def read_binary_header(path):
    json_path = path.with_name(path.name + '.json')
    yaml_path = path.with_suffix('.yaml')
    if json_path.exists():
        return json.loads(json_path.read_text())
    if yaml_path.exists():
        return yaml.safe_load(yaml_path.read_text())
    lines = path.with_suffix('.ini').read_text().splitlines()
    header = dict(re.split(r'\s*=\s*', line, maxsplit=1) for line in lines)
    return {'Size': header['Size'].split(), 'Class': header['Class']}


def read_binary(case, folder):
    path = folder / case['open']
    header = read_binary_header(path)
    size = [int(float(length)) for length in header['Size']]
    pixels = array.array(ARRAY_TYPE_CODES[header['Class']], path.read_bytes())
    if sys.byteorder == 'big':
        pixels.byteswap()
    if len(pixels) != math.prod(size):
        raise ValueError('The header and the number of pixels differ')

    if 'DimensionArrangement' not in header:
        order = case['hints']['data_order']
        return np.array(pixels).reshape(size, order='F'), list(order), {}

    order = header['DimensionArrangement']
    for letter, length in zip(order, size, strict=True):
        if header[f'Size{letter}'] != length:
            raise ValueError(f'Size and Size{letter} differ')
    axes = [axis for axis in 'XYZ' if header[f'PhysicalSize{axis}Unit'] == 'micrometer']
    metadata = {'pixel_size_um': [header[f'PhysicalSize{axis}'] for axis in axes]}
    if header['TimeIncrementUnit'] == 'second':
        metadata['frame_interval_s'] = header['TimeIncrement']
    return np.array(pixels).reshape(size, order='F'), list(order), metadata


READERS = {'.tif': read_tiff, '.h5': read_hdf5, '.raw': read_binary}


def read_case(case):
    prefix = '' if case['id'].startswith('invalid/') else 'valid/'
    folder = ROOT / 'files' / f"{prefix}{case['id']}"
    return READERS[Path(case['open']).suffix](case, folder)


# ---- Checks --------------------------------------------------------------------------

def to_stack_order(data, order):
    """Put the dimensions in the order Y X C Z T and drop those of length 1."""
    kept = [axis for axis, length in enumerate(data.shape) if length > 1]
    data, order = data.squeeze(), [order[axis] for axis in kept]
    axes = sorted(range(len(order)), key=lambda axis: STACK_ORDER.index(order[axis]))
    return data.transpose(axes), ''.join(order[axis] for axis in axes)


def is_close(actual, expected):
    if actual.keys() != expected.keys():
        return False
    return all(np.shape(actual[key]) == np.shape(expected[key])
               and np.allclose(actual[key], expected[key], rtol=1e-6) for key in expected)


def check_valid(case):
    expect = case['expect']
    data, order, metadata = read_case(case)
    data, order = to_stack_order(data, order)
    class_name = CLASS_NAMES.get(data.dtype.name, data.dtype.name)
    actual = {'order': order, 'size': list(data.shape), 'class': class_name}
    problems = [f'{key} is {actual[key]}, cases.yaml says {expect[key]}'
                for key in actual if actual[key] != expect[key]]
    if not problems and not np.array_equal(data, expected_pixels(expect['size'], class_name)):
        problems.append('the pixels differ from the pixel rule')
    if not is_close(metadata, case.get('metadata', {})):
        problems.append(f"metadata is {metadata}, cases.yaml says {case.get('metadata')}")
    return problems


def check_invalid(case, base):
    """The fault must be real: the second reader refuses the file or loses images.

    GDAL stops at a damaged directory without an error and returns the images before it.
    """
    try:
        data, order, _ = read_case(case)
        data, _ = to_stack_order(data, order)
        if list(data.shape) != base['expect']['size']:
            print(f"  {case['id']}: opens with size {list(data.shape)} "
                  f"instead of {base['expect']['size']}")
            return []
    except (ValueError, rasterio.errors.RasterioError) as error:
        print(f"  {case['id']}: {str(error).splitlines()[0]}")
        return []
    return ['the second reader opened the file as if it had no fault']


def main():
    cases = yaml.safe_load((ROOT / 'cases.yaml').read_text(encoding='utf-8'))
    cases_by_id = {case['id']: case for case in cases}
    num_failed = 0
    print('What the second reader says about the invalid files:')
    for case in cases:
        try:
            if case['id'].startswith('invalid/'):
                problems = check_invalid(case, cases_by_id[case['base']])
            else:
                problems = check_valid(case)
        except Exception as error:  # Report the other cases too.
            problems = [f'{type(error).__name__}: {error}']
        for problem in problems:
            print(f"FAILED {case['id']}: {problem}")
        num_failed += bool(problems)
    print(f'{len(cases) - num_failed} of {len(cases)} cases agree with cases.yaml')
    return 1 if num_failed else 0


if __name__ == '__main__':
    sys.exit(main())
