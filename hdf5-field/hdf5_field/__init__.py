"""hdf5_field — HDF5's object model, chunked layout, datatype and
dataspace arithmetic ported onto the field layer v2.

The on-disk superblock/object-header format is examined in the
teardown map, not reproduced: stock HDF5 identifies every object by
its byte offset in the file; here every group, dataset, attribute
and data payload is a landed record whose identity is its dynamic
256-bit field address.
"""

from .core import (
    FieldFile,
    H5S_MAX_RANK,
    TYPE_CLASSES,
    make_dataspace,
    make_datatype,
    num_elements,
    row_major_index,
    hyperslab_coords,
    select_hyperslab,
    chunk_grid,
    chunks_touched,
    STD_I32LE,
    STD_U8LE,
    IEEE_F64LE,
    IEEE_F32LE,
)

__all__ = [
    "FieldFile",
    "H5S_MAX_RANK",
    "TYPE_CLASSES",
    "make_dataspace",
    "make_datatype",
    "num_elements",
    "row_major_index",
    "hyperslab_coords",
    "select_hyperslab",
    "chunk_grid",
    "chunks_touched",
    "STD_I32LE",
    "STD_U8LE",
    "IEEE_F64LE",
    "IEEE_F32LE",
]
