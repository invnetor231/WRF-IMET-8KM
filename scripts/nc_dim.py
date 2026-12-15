#!/usr/bin/env python3
"""Imprime o tamanho de uma dimensão de um NetCDF. Uso: nc_dim.py arquivo.nc num_metgrid_levels"""
import sys
try:
    from netCDF4 import Dataset
    ds = Dataset(sys.argv[1]); print(len(ds.dimensions[sys.argv[2]]))
except ImportError:
    from scipy.io import netcdf_file
    ds = netcdf_file(sys.argv[1], mmap=False); print(int(ds.dimensions[sys.argv[2]]))
