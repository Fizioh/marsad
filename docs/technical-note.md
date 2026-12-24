# Which satellite sees which sea area, and when: technical note on Marsad v0.1.0

> **Draft** until v0.1.0 is released. Every figure below is measured on real data.

## The problem

Someone watching a stretch of sea (a coast guard analyst, a researcher, a journalist)
often asks two simple questions: *when will a satellite next image this area?*
and *how deep is the water there, and whose waters are they?* The answers exist in open
data, but spread over orbital element files, mission documents, a global bathymetry grid
and maritime boundary datasets, each with its own format. Marsad puts them behind three
tools that an AI assistant can call through the Model Context Protocol (MCP):
`next_passes`, `depth_at` and `maritime_zone_at`. A fourth, `available_images`, lists the
images already published over an area ([block 2](technical-note-block-2.md)).

The first release covers one demonstration area: the coast of Sharjah, the Gulf of Oman
and the approach to the Strait of Hormuz (lon 54° to 60° E, lat 22° to 27° N).

## The choices

**Open data only.** Orbits from CelesTrak general perturbations elements, satellite status
from the CelesTrak satellite catalogue, depths from GEBCO, maritime zones from Marine
Regions, published images from the Copernicus, USGS and NASA catalogues. Licences are listed in [DATA_LICENSES.md](../DATA_LICENSES.md).

**Geometry, not acquisition.** Marsad predicts when the area a sensor *can* image crosses
the zone. Whether the operator actually records is a mission planning decision that
Marsad does not know; the validation measures that gap explicitly instead of hiding it.

**A simple, documented swath model.** Each sensor is a band perpendicular to the ground
track: Sentinel-2 MSI 290 km centred on nadir, descending passes only; Sentinel-1 IW
250 km on the right-hand side, between 30.86° and 46.0° incidence, on both orbit
directions; Landsat 8 and 9 185 km centred on nadir, descending passes only; NISAR a
left-looking band between 33° and 47° incidence, about 250 km wide; VIIRS on NOAA-20 and
NOAA-21 3040 km centred on nadir, day and night. Sources and known biases are in [swath-model.md](swath-model.md).

**Fast pass search.** SGP4 propagation with Skyfield, a coarse 30 s scan, then
refinement of each pass start and end to 0.5 s. Ten days over the demonstration area for
five satellites take about one second ([performance.md](performance.md)).

**PostGIS for the static layers.** Bathymetry is stored as raster tiles, zones as
polygons, in PostgreSQL 17 with PostGIS 3.5. The MCP server connects with a read-only
role with a statement timeout, and every tool validates and bounds its inputs (zone size,
horizon of at most 16 days).

**Explicit answers at the edges.** A point on land, outside the loaded grid, or in no
maritime zone returns a stated result, not a guess. Satellites that the catalogue reports
as no longer operational are left out of their family (`sentinel-1`, `landsat`...).

## The validation

The protocol was written before any measurement: [validation-protocol.md](validation-protocol.md).
It compares the predicted passes over 14 days with the acquisition plans that ESA
publishes for Sentinel-1 and Sentinel-2, which come from mission planning and share none
of Marsad's inputs. Acceptance: median start and end difference at most 10 s, 95th
percentile at most 30 s, at least 95 % of the planned data takes over the zone predicted.

`marsad-validate-passes` produces the table in one command. The time of a planned data
take over the zone is derived from its footprint (dated along the fitted orbit plane);
on synthetic data takes this agrees with the pass search within 5 s, which bounds the
error the method itself adds.

The first measurement, over 14 to 28 December 2026, **fails** the acceptance criteria
([report](validation/2026-12-pass-timing.md)). All 31 planned data takes were predicted, and the
median difference is 4.6 s at the start and 7.6 s at the end, but the 95th percentile is 32.8 s
for a threshold of 30 s. Two effects explain the large differences. Sentinel-2C passes are 30 s
ahead of their plan every time; three catalogue images suggest that the plan is offset, not
the prediction. Sentinel-1 often starts or stops recording inside the area, where the plan gives
the switching time and Marsad the geometry. On the edges free of both effects the 95th percentile
is 7.2 s. That last figure was worked out after the result and does not change the verdict.

**Against the images actually published.** The predictions were also checked against
the Copernicus Data Space catalogue over the 30 days before 13 December 2026 ([concordance.md](concordance.md)): 71 of the 85
predicted passes (84 %) produced at least one image, and none of the 838 catalogue images
of the demonstration area falls outside a predicted pass. Sentinel-1 images are matched to
their pass within 2 minutes. This checks the orbit and swath models against real
acquisitions; it does not replace the time-to-the-second comparison above.

A second run over the 30 days before 21 December 2026, eight days later and so mostly on the
same period, added the other satellites
([concordance.md](concordance.md#results-of-21-december-2026)). The Sentinel result is
similar: 73 of 85 passes (86 %) with an image, and no unexplained Sentinel image. Landsat 8
and 9 have an image for 14 of 20 passes, with no unexplained image either. VIIRS has a
granule for 169 of 171 passes, but 16 NOAA-20 granules match no predicted pass: the catalogue's
footprints are generous, so a granule can list the area when the swath only comes near it.
That explanation is likely, not verified granule by granule. NISAR frames are published more
than a month late; over September 2026, 22 of 23 predicted passes have a frame and none of the
106 frames is unexplained.

**Depths.** `marsad-check-depths` compares `depth_at` with 20 independent points: soundings
from R.V. Meteor stations (1965) and a 2007 core in the Gulf of Oman, the Strait of Hormuz and
the Persian Gulf west of Musandam, and five near-shore points off Sharjah, Ajman and Umm al
Quwain ([results](depth-check.md)). On GEBCO_2026, sixteen of the twenty are within about 12 %
of the published depth and fifteen within 25 m; the near-shore points agree within 3.2 m. Two of
the large differences are on the steep slope of the Gulf of Oman, where a 1965 position
uncertainty of about a kilometre is worth hundreds of metres. One Persian Gulf point
(GIK01195, -127 m, a position rounded to 0.1 degree next to Greater Tunb) is unexplained and
listed as such.

## The limits

- Five satellite families (Sentinel-1, Sentinel-2, Landsat, NISAR, VIIRS). Passes can be
  asked for any sea area; depths and maritime zones are loaded for one demonstration area.
- A predicted pass is an opportunity, not an image: Sentinel-1 in particular does not
  record over every stretch of open sea.
- SGP4 accuracy degrades with the age of the elements; Marsad warns when the elements are
  more than 14 days away from the requested period.
- The swath model ignores the sub-swath structure of Sentinel-1 and the exact detector
  layout of Sentinel-2, and NISAR's look direction was inferred from published frames;
  footprint shapes are approximate, timings are what is measured.
- Maritime boundaries come from public datasets and can be disputed; they are not legal
  advice. GEBCO depths are not for navigation.
- The HTTP transport is open by default and meant for a private network. It can require
  OAuth access tokens checked by introspection (README, "Requiring a token"); the HTTP API
  (`marsad-api`) has no authentication of its own and should stay behind a proxy that adds it.

## Where to go next

The code, data loaders and tests are in this repository. Block 2 adds a read-only HTTP
API, a 2D map and the link between predicted passes and published images: see the
[technical note on block 2](technical-note-block-2.md).
