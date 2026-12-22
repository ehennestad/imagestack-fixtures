# imagestack-fixtures

Small image files for testing [imagestack-matlab](https://github.com/ehennestad/imagestack-matlab),
each with an expected result. Other programs write the files, and the expected results never come from
imagestack. A misunderstanding of a file format in imagestack therefore shows up as a failing test.

There are 32 valid cases and 7 invalid ones, for TIFF, ImageJ TIFF, TIFF in several files, HDF5 and raw
binary files. All files together take about 110 KB.

## Contents

| Path | Content |
| --- | --- |
| `cases.yaml` | Hand-written cases and expected values. This is the file to review |
| `manifest.json` | Made from `cases.yaml`, with the size and checksum of every file. Tests read this file |
| `files/valid/`, `files/invalid/` | One folder per case |
| `generate/` | Python code that writes the files and the manifest |
| `check/` | Reads the files with other libraries and compares them with `cases.yaml` |
| `matlab/+stackfixtures/` | MATLAB functions for use in tests: `list`, `path` and `expected` |

## Pixel rule

Every valid file holds the same counting image. In the dimension order Y X C Z T:

```matlab
v = reshape(1:prod(sz), sz);   % most 5-D cases have sz = [5 7 2 3 4]
```

All lengths differ, so a swap of two dimensions fails. The stored value depends on the class:

| Class | Stored value |
| --- | --- |
| `uint16` and larger unsigned | `v` |
| `uint8` | `mod(v, 251)` |
| `int8` | `mod(v, 251) - 125` |
| `int16` and larger signed | `v - 420` |
| `single`, `double` | `v + 0.25` |

## Fields of a case

| Field | Meaning |
| --- | --- |
| `id` | Name of the case. It never changes its files: changed files get a new id |
| `open` | The file to open. Other files of the case are in the same folder |
| `parts` | For a recording in several files, the files that belong to it, in order |
| `writer` | The program that wrote the pixels |
| `expect` | Dimension `order`, `size` and `class`; `warning: true` if opening must give a warning |
| `metadata` | Pixel size (X, Y and, if known, Z) in micrometers and frame interval in seconds |
| `hints` | What the file does not say and a user must supply. `dataset` is the HDF5 dataset. `data_order` has the dimensions as MATLAB reads them, fastest first |
| `source` | Where the expected values come from |

An invalid case has `expect: error`, and `base` and `change` say which valid case it comes from and what is
wrong with it. A library must report an invalid file with an error of its own. It must not open the file
silently or pass on an internal error. The error may come when the pixels are read.

## Use in MATLAB

Requires R2021a or later. Add `matlab/` to the path:

```matlab
cases = stackfixtures.list(Folder="valid");
fixture = cases.tiff_imagej_hyperstack;
stack = imagestack.open(stackfixtures.path(fixture));
isequal(stack.read(), stackfixtures.expected(fixture))
```

The output of `list` can be the value of a `TestParameter` property. Pin one commit of this repository in the
library, so that new cases arrive when you choose.

## Add or change a case

```sh
python3.13 -m venv .venv
.venv/bin/pip install --require-hashes -r check/requirements.txt
```

1. Describe the case in `cases.yaml`. Take the expected values from the format's documentation or from the
   program that wrote the file, never from what imagestack returns.
2. Add a function that writes the files to `generate/writers.py`.
3. Run `.venv/bin/python generate/build.py`, then `.venv/bin/python check/check_files.py`.
4. Open a pull request. Eivind reviews and merges every change.

GitHub Actions writes all files again and fails if a byte differs, reads them with rasterio and pyfive, and
lists the expected values that changed.

## Licence

The code is under the [MIT licence](LICENSE). The generated files are in the public domain
([CC0 1.0](files/LICENSE.md)).
