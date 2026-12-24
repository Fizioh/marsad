# Demonstration data

This folder holds the only data versioned in the repository: a small, hand-made area of
interest and a list of depth control points. Everything else is downloaded into
`data/raw/` and `data/cache/`, which are ignored by Git.

## `demo_area.geojson`

A GeoJSON FeatureCollection with one Polygon: the Marsad demonstration area, covering the
Sharjah coasts, the Gulf of Oman and the approach to the Strait of Hormuz.

- Extent: longitude 54.0 to 60.0 E, latitude 22.0 to 27.0 N.
- Coordinates: WGS84 (EPSG:4326), longitude first, as required by
  [RFC 7946](https://www.rfc-editor.org/rfc/rfc7946).
- Exterior ring closed and counter-clockwise.
- Properties: `name`, `description`.

The rectangle is drawn for Marsad: it is not taken from any dataset and has no legal
meaning. It includes land (UAE, Oman, Iran). It is used to limit what the loaders download
and to scope the demonstration.

## `control_points.geojson`

A GeoJSON FeatureCollection of 20 sea points inside the demonstration area whose water depth
was measured independently of the bathymetry grids Marsad loads. It is the reference for
validating `depth_at` (OP-26): for each point, the depth returned by Marsad is compared with
`depth_m`. The latest results are in [docs/depth-check.md](../../docs/depth-check.md). Run the comparison with `marsad-check-depths` once the bathymetry is loaded
(see [Measuring Marsad](../../docs/measuring.md#checking-depths-against-the-control-points)).

Properties of each Point:

| Property | Meaning |
| --- | --- |
| `name` | station or core label, as published |
| `depth_m` | water depth in metres, positive downwards, as published |
| `description` | cruise, station and sampling date |
| `source` | full citation of the dataset that publishes the position and depth |
| `source_url` | link to that dataset |
| `retrieved` | date the value was checked against the source (YYYY-MM-DD) |

### Provenance

Fifteen points come from datasets published on [PANGAEA](https://www.pangaea.de), the
World Data Center for marine and environmental data. Each dataset gives the position
(latitude, longitude) and the elevation of the sampling event (a negative number, here
stored as a positive depth):

- 9 seabed sampling stations of R.V. Meteor cruise M1 (March 1965, International Indian
  Ocean Expedition) in the Gulf of Oman and the Strait of Hormuz, labels `GIK01054` to
  `GIK01075`. Datasets: PANGAEA.548408, PANGAEA.548499, PANGAEA.544880 and PANGAEA.875415,
  licensed CC BY 3.0.
- 5 seabed sampling stations of the same cruise (March and April 1965) in the Persian Gulf,
  west of the Musandam peninsula, between Abu Musa and Qatar's longitude: `GIK01079`,
  `GIK01081`, `GIK01082`, `GIK01194` and `GIK01195`. Dataset PANGAEA.509839 (Lutze, 1974),
  licensed CC BY 3.0.
- 1 gravity core (`GeoTü SL167`) of R.V. Meteor cruise M74/1b (October 2007) off the coast
  near Ras al Hadd, Oman. Dataset PANGAEA.964226, licensed CC BY 4.0. A multicorer at the same station
  area (M74/1b_943-4, PANGAEA.884084, about 500 m away) reports 789 m against 774 m, which
  gives an idea of the local variability.

Five points, `UAE coast 1` to `UAE coast 5`, are close to the shore of Sharjah, Ajman and Umm
al Quwain. They are the water sampling sites of a phytoplankton survey made from 2020 to
2022, published with their position and maximum depth in Table 1 of Solovieva et al. (2025),
[doi:10.3389/fmars.2025.1638235](https://doi.org/10.3389/fmars.2025.1638235), an open access
article under the Creative Commons Attribution License (CC BY). The four other sites of the
table have no published depth and are left out.

Every value was read on the dataset or article page on the `retrieved` date.

### Known limits

- **Positioning.** The 1965 stations predate satellite navigation and are published to
  about 0.001 to 0.0001 degree; the actual position uncertainty is probably of the order of
  a kilometre. Several stations lie on the steep slopes of the Gulf of Oman, where depth can
  change by hundreds of metres over that distance. Comparisons should use a tolerance that
  accounts for slope, not a fixed percentage.
- **Method.** The water depths are those recorded at sampling time (echo sounding or wire
  length); the datasets do not state the sounding method or a tidal correction.
- **Independence.** These soundings are independent measurements, but old cruise data can
  be among the inputs compiled into GEBCO. A close match therefore shows that Marsad reads
  the grid correctly, not that GEBCO is accurate.
- **Near-shore points.** The article behind the `UAE coast` points does not say how the depth
  was measured, nor correct it for the tide, and gives one maximum depth over several visits.
  At 4 to 14 m of water, a metre or two is a large relative difference: read these points in
  metres, not in percent.
- **Coverage gaps.** The other Persian Gulf points are 40 to 80 km offshore, in the open Gulf
  west of Musandam. No port authority or chart depth with an exact position was found.

## Licence

`demo_area.geojson` and this README are released under the repository licence
(Apache 2.0). The positions and depths in `control_points.geojson` are facts taken from the
cited PANGAEA datasets (CC BY 3.0 / CC BY 4.0) and from Solovieva et al. (2025, CC BY); keep the citations when reusing them. See
[DATA_LICENSES.md](../../DATA_LICENSES.md).
