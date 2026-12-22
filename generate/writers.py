"""Write the files of each case.

Every function writes the files of one case into a folder. The array sizes are
written out here and are not taken from cases.yaml, so a wrong size in either place
is found by check/check_files.py.
"""

import json
import struct

import h5py
import numpy as np
import tifffile

WRITERS = {}

TIFF_CLASSES = {
    'uint8': 'u1', 'int8': 'i1', 'uint16': 'u2', 'int16': 'i2',
    'uint32': 'u4', 'int32': 'i4', 'single': 'f4', 'double': 'f8',
}


def writer(case_id):
    def register(function):
        WRITERS[case_id] = function
        return function
    return register


def counting_image(size, dtype='u2'):
    """Array with the pixel rule of README.md. size is in the order Y X C Z T."""
    values = np.arange(1, np.prod(size) + 1, dtype='i8').reshape(size, order='F')
    dtype = np.dtype(dtype)
    if dtype.kind == 'f':
        return (values + 0.25).astype(dtype)
    if dtype == 'u1':
        return (values % 251).astype(dtype)
    if dtype == 'i1':
        return (values % 251 - 125).astype(dtype)
    if dtype.kind == 'i':
        return (values - 420).astype(dtype)
    return values.astype(dtype)


def as_pages(data):
    """Move the image dimensions Y X last and T first, as TIFF and h5py store them."""
    slow_to_fast = list(range(data.ndim - 1, 1, -1))
    return data.transpose(*slow_to_fast, 0, 1)


# ---- Plain TIFF ----------------------------------------------------------------------

def write_plain_tiff(path, pages, **options):
    # metadata=None: no JSON or ImageJ text. contiguous=False: a full directory per page.
    options = {'photometric': 'minisblack'} | options
    with tifffile.TiffWriter(path, bigtiff=options.pop('bigtiff', False),
                             byteorder=options.pop('byteorder', '<')) as file:
        for page in pages:
            file.write(page, metadata=None, contiguous=False, software=False, **options)


def register_plain_tiff(case_id, dtype='u2', size=(5, 7, 4), **options):
    @writer(case_id)
    def write(folder):
        pages = as_pages(counting_image(size, dtype))
        write_plain_tiff(folder / 'stack.tif', pages, **options)


for class_name, class_dtype in TIFF_CLASSES.items():
    register_plain_tiff(f'tiff/plain-{class_name}', class_dtype)
register_plain_tiff('tiff/big-endian', byteorder='>')
register_plain_tiff('tiff/bigtiff', bigtiff=True)
register_plain_tiff('tiff/lzw', compression='lzw')
register_plain_tiff('tiff/deflate', compression='deflate')
register_plain_tiff('tiff/packbits', compression='packbits')
register_plain_tiff('tiff/tiled', size=(40, 50, 3), tile=(16, 16))


@writer('tiff/rgb')
def write_rgb(folder):
    pages = counting_image((5, 7, 3, 4), 'u1').transpose(3, 0, 1, 2)
    write_plain_tiff(folder / 'stack.tif', pages, photometric='rgb')


# ---- ImageJ TIFF ---------------------------------------------------------------------

PIXELS_PER_MICROMETER = (2, 2)


@writer('tiff/imagej-hyperstack')
def write_imagej_hyperstack(folder):
    tifffile.imwrite(
        folder / 'stack.tif', as_pages(counting_image((5, 7, 2, 3, 4))), imagej=True,
        resolution=PIXELS_PER_MICROMETER,
        metadata={'axes': 'TZCYX', 'unit': 'um', 'spacing': 2.0, 'finterval': 0.1})


@writer('tiff/imagej-time-series')
def write_imagej_time_series(folder):
    tifffile.imwrite(
        folder / 'stack.tif', as_pages(counting_image((5, 7, 4))), imagej=True,
        resolution=PIXELS_PER_MICROMETER,
        metadata={'axes': 'TYX', 'unit': 'um', 'finterval': 0.1})


@writer('tiff/imagej-movie-as-channels')
def write_imagej_without_axes(folder):
    # No axis names on purpose: this is the call that users make.
    tifffile.imwrite(folder / 'stack.tif', as_pages(counting_image((5, 7, 10))), imagej=True)


# ---- TIFF in several files -----------------------------------------------------------

@writer('tiff/multipart-numeric-order')
def write_multipart(folder):
    pages = as_pages(counting_image((5, 7, 12)))
    for number, page in enumerate(pages, start=1):
        write_plain_tiff(folder / f'stack_{number}.tif', [page])


@writer('tiff/multipart-missing-part')
def write_multipart_with_gap(folder):
    pages = as_pages(counting_image((5, 7, 6)))
    for position, number in enumerate([1, 2, 4]):
        write_plain_tiff(folder / f'stack_{number}.tif', pages[2 * position:2 * position + 2])


@writer('tiff/multipart-unrelated-neighbour')
def write_unrelated_neighbour(folder):
    write_plain_tiff(folder / 'recording.tif', as_pages(counting_image((5, 7, 4))))
    write_plain_tiff(folder / 'reference.tif', [np.full((5, 7), 999, 'u2')])


@writer('tiff/multipart-channel-files')
def write_channel_files(folder):
    data = counting_image((5, 7, 2, 4))
    for channel in range(2):
        for part in range(2):
            pages = as_pages(data[:, :, channel, 2 * part:2 * part + 2])
            write_plain_tiff(folder / f'rec_ch{channel + 1}_part_{part + 1:03d}.tif', pages)


# ---- HDF5 ----------------------------------------------------------------------------

def write_hdf5(path, name, data, labels=None, **options):
    with h5py.File(path, 'w') as file:
        dataset = file.create_dataset(name, data=data, track_times=False, **options)
        for dimension, label in enumerate(labels or ''):
            dataset.dims[dimension].label = label


@writer('hdf5/labels')
def write_hdf5_labels(folder):
    write_hdf5(folder / 'stack.h5', 'data', as_pages(counting_image((5, 7, 2, 3, 4))), 'tzcyx')


@writer('hdf5/no-labels')
def write_hdf5_no_labels(folder):
    write_hdf5(folder / 'stack.h5', 'data', as_pages(counting_image((5, 7, 4))))


@writer('hdf5/no-labels-time-fastest')
def write_hdf5_time_fastest(folder):
    write_hdf5(folder / 'stack.h5', 'data', counting_image((5, 7, 4)))


@writer('hdf5/chunked-gzip')
def write_hdf5_gzip(folder):
    write_hdf5(folder / 'stack.h5', 'data', as_pages(counting_image((5, 7, 2, 3, 4), 'i2')),
               'tzcyx', chunks=(1, 1, 1, 5, 7), compression='gzip', shuffle=True)


@writer('hdf5/big-endian')
def write_hdf5_big_endian(folder):
    write_hdf5(folder / 'stack.h5', 'data', as_pages(counting_image((5, 7, 4), 'f4')),
               'tyx', dtype='>f4')


@writer('hdf5/dataset-in-group')
def write_hdf5_group(folder):
    with h5py.File(folder / 'stack.h5', 'w') as file:
        file.create_dataset('reference', data=np.full((2, 5, 7), 999, 'u2'), track_times=False)
        dataset = file.create_dataset('session/movie', data=as_pages(counting_image((5, 7, 4))),
                                      track_times=False)
        for dimension, label in enumerate('tyx'):
            dataset.dims[dimension].label = label


# ---- Binary --------------------------------------------------------------------------

def write_raw(path, data):
    little_endian = data.astype(data.dtype.newbyteorder('<'))
    path.write_bytes(little_endian.tobytes(order='F'))


def write_text(path, text):
    path.write_bytes(text.encode('utf-8'))


def imagestack_header(arrangement, size, class_name, pixel_size_z=1, unit_z='pixel'):
    """Fields of imagestack.metadata.StackMetadata, in the order imagestack writes them."""
    lengths = dict(zip(arrangement, size))
    return {
        'DimensionArrangement': arrangement, 'Size': list(size), 'Class': class_name,
        'SizeX': lengths['X'], 'SizeY': lengths['Y'], 'SizeZ': lengths.get('Z', 1),
        'SizeC': lengths.get('C', 1), 'SizeT': lengths.get('T', 1),
        'PhysicalSizeX': 0.5, 'PhysicalSizeY': 0.5, 'PhysicalSizeZ': pixel_size_z,
        'PhysicalSizeXUnit': 'micrometer', 'PhysicalSizeYUnit': 'micrometer',
        'PhysicalSizeZUnit': unit_z,
        'TimeIncrement': 0.1, 'TimeIncrementUnit': 'second',
        'StartTime': '', 'SpatialPosition': [0, 0, 0],
        'ChannelDescription': [], 'ChannelIndicator': [], 'ChannelColor': [],
        'FrameTimes': [], 'FramePositions': [],
    }


@writer('binary/imagestack-json')
def write_binary_json(folder):
    size = (5, 7, 2, 3, 4)
    header = imagestack_header('YXCZT', size, 'uint16', 2, 'micrometer')
    write_raw(folder / 'rec.raw', counting_image(size))
    write_text(folder / 'rec.raw.json', json.dumps(header, indent=2) + '\n')


@writer('binary/imagestack-yaml')
def write_binary_json_in_yaml(folder):
    size = (5, 7, 4)
    write_raw(folder / 'rec.raw', counting_image(size, 'i2'))
    write_text(folder / 'rec.yaml', json.dumps(imagestack_header('YXT', size, 'int16'), indent=2))


@writer('binary/nansen-yaml')
def write_binary_nansen_yaml(folder):
    write_raw(folder / 'rec.raw', counting_image((5, 7, 4), 'u1'))
    write_text(folder / 'rec.yaml', '\n'.join([
        'DimensionArrangement: YXT',
        'Size: [5.0, 7.0, 4.0]',
        'Class: uint8',
        'SizeX: 7.0',
        'SizeY: 5.0',
        'SizeZ: 1.0',
        'SizeC: 1.0',
        'SizeT: 4.0',
        'PhysicalSizeX: 0.5',
        'PhysicalSizeY: 0.5',
        'PhysicalSizeZ: 1.0',
        'PhysicalSizeXUnit: micrometer',
        'PhysicalSizeYUnit: micrometer',
        'PhysicalSizeZUnit: pixel',
        'TimeIncrement: 0.1',
        'TimeIncrementUnit: second',
        'StartTime: []',
        'SpatialPosition: [0.0, 0.0, 0.0]',
        '']))


@writer('binary/nansen-ini')
def write_binary_nansen_ini(folder):
    write_raw(folder / 'rec.raw', counting_image((5, 7, 4), 'f4'))
    write_text(folder / 'rec.ini', 'Size = 5   7   4\nClass = single\n')


# ---- Invalid files -------------------------------------------------------------------

def replace_once(content, old, new):
    if content.count(old) != 1 or len(old) != len(new):
        raise ValueError(f'{old!r} must occur once and keep its length')
    return content.replace(old, new)


@writer('invalid/tiff-truncated')
def write_truncated_tiff(folder):
    path = folder / 'stack.tif'
    WRITERS['tiff/plain-uint16'](folder)
    with tifffile.TiffFile(path) as file:
        last_page = file.pages[-1]
        start, num_bytes = last_page.dataoffsets[0], last_page.databytecounts[0]
    content = path.read_bytes()
    if start + num_bytes != len(content):
        raise ValueError('The pixels of the last image must end the file')
    path.write_bytes(content[:start + num_bytes // 2])


@writer('invalid/tiff-directory-past-end')
def write_directory_past_end(folder):
    path = folder / 'stack.tif'
    WRITERS['tiff/plain-uint16'](folder)
    content = bytearray(path.read_bytes())
    with tifffile.TiffFile(path) as file:
        second_directory = file.pages[1].offset
    # A classic TIFF directory: entry count, entries of 12 bytes, offset of the next one.
    num_entries, = struct.unpack_from('<H', content, second_directory)
    struct.pack_into('<I', content, second_directory + 2 + 12 * num_entries, len(content) + 1000)
    path.write_bytes(content)


@writer('invalid/imagej-too-few-images')
def write_too_few_images(folder):
    path = folder / 'stack.tif'
    WRITERS['tiff/imagej-time-series'](folder)
    content = replace_once(path.read_bytes(), b'images=4\n', b'images=9\n')
    path.write_bytes(replace_once(content, b'frames=4\n', b'frames=9\n'))


@writer('invalid/multipart-different-size')
def write_parts_of_different_size(folder):
    for number, width in enumerate([7, 6, 7], start=1):
        write_plain_tiff(folder / f'stack_{number}.tif', [counting_image((5, width))])


@writer('invalid/hdf5-text-dataset')
def write_text_dataset(folder):
    write_hdf5(folder / 'stack.h5', 'data', np.full((4, 5, 7), b'no image', 'S8'))


@writer('invalid/hdf5-compound-dataset')
def write_compound_dataset(folder):
    write_hdf5(folder / 'stack.h5', 'data', np.zeros((4, 5, 7), [('a', '<u2'), ('b', '<f4')]))


@writer('invalid/binary-too-short')
def write_short_binary(folder):
    WRITERS['binary/imagestack-json'](folder)
    path = folder / 'rec.raw'
    path.write_bytes(path.read_bytes()[:200])
