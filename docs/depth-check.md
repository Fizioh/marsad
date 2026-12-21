# Depth control points: results

This is the output of `marsad-check-depths` on the GEBCO_2026 grid loaded by the
**Live data check** workflow, run
[49173796172](https://github.com/Fizioh/marsad/actions/runs/49173796172) of
13 December 2026 (commit 4be9c8a). Reproduce it with `marsad-check-depths` once the
bathymetry is loaded (README, "Checking depths against the control points"). The
points, their sources and their limits are described in
[data/demo/README.md](../data/demo/README.md).

## Reading the results

- **The grid is read correctly.** Twelve of the fifteen points are within about 12 % of
  the published depth, and ten within 25 m. That includes 2 m at GIK01056 in the Strait
  of Hormuz and 5 m at 774 m depth off Ras al Hadd.
- **Large differences come from steep slopes.** GIK01066 (+222 m) and GIK01061 (-87 m)
  lie on the steep slope of the Gulf of Oman. There, a 1965 position uncertainty of about
  a kilometre is worth hundreds of metres of depth.
- **GIK01195 is unexplained (-127 m).** The dataset gives 143 m at 26.2 N, 55.3 E, a
  position rounded to 0.1 degree, about 6 km south of Greater Tunb island. GEBCO gives
  16 m there, and the surrounding Gulf floor is under 100 m deep. Either the published
  position is too coarse for this spot or the depth was recorded differently. The point
  is kept as published and listed here as unexplained.
- **The other Persian Gulf points agree.** Four of the five are within 12 m of their
  published depth (between -12 m and +3 m).

## Report

Generated on 2026-12-13 22:41 UTC with Marsad 0.0.1, from `data/demo/control_points.geojson`.

Depths in metres, positive down. Difference = Marsad minus reference; relative difference = difference / reference depth.

| Point | Longitude | Latitude | Reference depth (m) | Marsad depth (m) | Difference (m) | Relative difference | Grid (resolution) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| GIK01054 | 58.1030 | 24.7500 | 1525.0 | 1556.0 | +31.0 | +2.0 % | GEBCO_2026, 15" |
| GIK01055 | 57.2000 | 25.2160 | 1072.0 | 1158.0 | +86.0 | +8.0 % | GEBCO_2026, 15" |
| GIK01056 | 56.9167 | 26.3167 | 65.0 | 63.0 | -2.0 | -3.1 % | GEBCO_2026, 15" |
| GIK01057 | 57.2580 | 25.6580 | 204.0 | 226.0 | +22.0 | +10.8 % | GEBCO_2026, 15" |
| GIK01058 | 56.9660 | 25.4000 | 196.0 | 219.0 | +23.0 | +11.7 % | GEBCO_2026, 15" |
| GIK01059 | 56.7500 | 25.1660 | 206.0 | 213.0 | +7.0 | +3.4 % | GEBCO_2026, 15" |
| GIK01061 | 56.9660 | 25.1500 | 392.0 | 305.0 | -87.0 | -22.2 % | GEBCO_2026, 15" |
| GIK01066 | 57.0330 | 25.1160 | 726.0 | 948.0 | +222.0 | +30.6 % | GEBCO_2026, 15" |
| GIK01075 | 57.0000 | 25.6000 | 106.0 | 117.0 | +11.0 | +10.4 % | GEBCO_2026, 15" |
| GeoTü SL167 | 59.6915 | 22.6192 | 774.0 | 779.0 | +5.0 | +0.6 % | GEBCO_2026, 15" |
| GIK01079 | 54.9000 | 26.3000 | 75.0 | 69.0 | -6.0 | -8.0 % | GEBCO_2026, 15" |
| GIK01081 | 54.3700 | 26.1400 | 99.0 | 87.0 | -12.0 | -12.1 % | GEBCO_2026, 15" |
| GIK01082 | 54.0000 | 26.1000 | 92.0 | 83.0 | -9.0 | -9.8 % | GEBCO_2026, 15" |
| GIK01194 | 55.2500 | 26.0000 | 82.0 | 85.0 | +3.0 | +3.7 % | GEBCO_2026, 15" |
| GIK01195 | 55.3000 | 26.2000 | 143.0 | 16.0 | -127.0 | -88.8 % | GEBCO_2026, 15" |

### Summary

- Control points: 15
- Compared (sea in the grid): 15
- On land in the grid: 0
- Out of coverage: 0
- Mean difference (bias): +11.1 m
- Mean absolute difference: 43.5 m
- Root mean square difference: 74.3 m
- Largest absolute difference: 222.0 m
- Median absolute relative difference: 9.8 %
