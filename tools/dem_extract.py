"""
Cuts a metric elevation grid around each candidate mountain from the Copernicus GLO-30 tiles in
data/dem/, reprojected to a local azimuthal-equidistant grid centred on the summit (x east, y north,
metres). Needs GDAL, so run it with QGIS's Python:

    "C:/Program Files/QGIS 3.44.15/bin/python-qgis-ltr.bat" tools/dem_extract.py

Writes data/sites/<site>.npz with: z (float32, rows north->south), res, half (half-width in m),
lat0, lon0. Copernicus DEM (C) DLR e.V. 2010-2014 and (C) Airbus Defence and Space GmbH 2014-2018,
provided under COPERNICUS by the European Union and ESA.
"""
import glob
import json
import os

import numpy as np
from osgeo import gdal

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DEM = os.path.join(ROOT, "data", "dem")
OUT = os.path.join(ROOT, "data", "sites")
SITES = json.load(open(os.path.join(ROOT, "tools", "sites.json")))
RES = 30.0
HALF = 30000.0

os.makedirs(OUT, exist_ok=True)
tiles = sorted(glob.glob(os.path.join(DEM, "*.tif")))
vrt = gdal.BuildVRT(os.path.join(OUT, "all.vrt"), tiles)
vrt = None
for key, s in SITES.items():
    srs = f"+proj=aeqd +lat_0={s['lat']} +lon_0={s['lon']} +datum=WGS84 +units=m +no_defs"
    dst = os.path.join(OUT, key + ".tif")
    gdal.Warp(dst, os.path.join(OUT, "all.vrt"), dstSRS=srs, outputBounds=(-HALF, -HALF, HALF, HALF),
              xRes=RES, yRes=RES, resampleAlg="bilinear", dstNodata=-9999, outputType=gdal.GDT_Float32)
    ds = gdal.Open(dst)
    z = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    ds = None
    os.remove(dst)
    missing = float((z < -1000).mean())
    np.savez_compressed(os.path.join(OUT, key + ".npz"), z=z, res=RES, half=HALF, lat0=s["lat"], lon0=s["lon"])
    print(f"{key}: max {z.max():.0f} m, nodata {missing:.1%}")
