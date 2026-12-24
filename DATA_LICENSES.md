# Data licences and attribution

Marsad does not redistribute any of the datasets below: scripts download them from their
publishers into `data/raw/` and `data/cache/`, which are never versioned. The one exception
is the database image `ghcr.io/fizioh/marsad-db:demo`, which contains a clip of the GEBCO
grid (public domain) and nothing else. Each dataset keeps
its own licence. This file records, for each source, the licence, the attribution to show,
what is allowed and any usage limits, with a link to the official terms.

Terms were checked against the publishers' official pages on 2026-12-13. Publishers can
change their terms at any time: the official page always wins over this summary. Points we
could not confirm on an official page are marked **Not verified**.

None of these datasets is fit for navigation or for any purpose involving safety at sea.

## Summary

| Source | Version used | Licence | Commercial use | Redistribution | Usage limits |
| --- | --- | --- | --- | --- | --- |
| [GEBCO Grid](#gebco-grid) | GEBCO_2026 | Public domain, with conditions | Allowed | Allowed | None stated |
| [EMODnet Bathymetry](#emodnet-bathymetry) | DTM 2024 | CC BY 4.0 | Allowed by CC BY 4.0 | Allowed by CC BY 4.0 | None stated; does not cover the demonstration area |
| [Marine Regions](#marine-regions-maritime-boundaries) | Maritime Boundaries v12 | CC BY 4.0 | See section | Publisher asks not to offer the files for download elsewhere | None stated |
| [CelesTrak](#celestrak-gp-orbital-elements) | GP elements and SATCAT status, live | No licence stated | Not verified | Not verified | Strict download frequency rules |
| [Copernicus Data Space catalogue](#copernicus-data-space-ecosystem-stac-catalogue) | STAC API v1, live metadata | Sentinel data: free, full and open; other content: see section | Sentinel data allowed; catalogue content not verified | Marsad returns metadata only, never files | Quotas per user; Marsad paces requests |
| [USGS LandsatLook catalogue](#usgs-landsatlook-stac-catalogue) | STAC API, Collection 2 level 2, live metadata | No restrictions (US public domain) | Allowed | Allowed; source statement requested | None stated; Marsad paces requests |
| [NASA CMR-STAC (ASF), NISAR](#nasa-cmr-stac-alaska-satellite-facility-nisar) | `NISAR_L1_RSLC_PROVISIONAL_V1_1`, live metadata | NASA open data, without restriction | Allowed | Allowed | None stated; Marsad paces requests |
| [NASA CMR-STAC (LAADS), VIIRS](#nasa-cmr-stac-laads-viirs) | `VJ102DNB_2.1`, `VJ202DNB_2.1`, live metadata | NASA open data, without restriction | Allowed | Allowed | None stated; Marsad paces requests |
| [ESA acquisition plans](#esa-acquisition-plans) | KML files, for the pass validation only | ESA website terms | **Not allowed** | **Not allowed** | None stated |

## GEBCO Grid

- **Product:** GEBCO_2026 Grid, released on 27 April 2026, global, 15 arc-second intervals.
  It supersedes GEBCO_2025.
- **Licence:** the GEBCO Grid is placed in the public domain and may be used free of charge,
  subject to the conditions of its terms of use.
- **Allowed:** copy, publish, distribute and transmit the grid; adapt it; exploit it
  commercially, including by combining it with other information or including it in your
  own product.
- **Conditions:**
  - acknowledge the source;
  - do not suggest official status, or that GEBCO, the IHO or the IOC endorse your use;
  - do not mislead others about the grid or its source.
- **Disclaimer:** provided "as is", without guarantee of accuracy or completeness. It must not
  be used for navigation or for any purpose involving safety at sea.
- **Attribution text** (recommended citation on the GEBCO_2026 page):

  > GEBCO Bathymetric Compilation Group 2026 (2026). The GEBCO_2026 Grid - a continuous
  > terrain model for oceans and land at 15 arc-second intervals. NERC EDS British
  > Oceanographic Data Centre NOC. doi:10.5285/4f68d5c7-45eb-f999-e063-7086abc036fa

- **Usage limits:** none stated.
- **Official terms:** <https://www.gebco.net/data-products/gridded-bathymetry/terms-of-use>
- **Product page:** <https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2026-grid>
- **Release note:** <https://www.gebco.net/news/release-gebco2026-grid>

## EMODnet Bathymetry

- **Product:** EMODnet Digital Bathymetry (DTM 2024), grid of 1/16 x 1/16 arc minute
  (about 115 m).
- **Coverage warning:** the DTM covers European seas (and the Caribbean). Its published
  extent on the EMODnet ERDDAP server is longitude -36 to 43 E, latitude 15 to 90 N, so it
  does **not** cover the Marsad demonstration area (54 to 60 E). Marsad uses GEBCO there;
  EMODnet is listed for future areas.
- **Licence:** data products created by EMODnet are owned by the European Union and licensed
  under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/),
  unless indicated otherwise. Underlying survey data sets from other originators keep their
  own terms, listed in each record's metadata.
- **Allowed:** what CC BY 4.0 allows: share and adapt, including for commercial purposes,
  with attribution. EMODnet states that it aims to provide data "free of restrictions of use
  and free of costs". It does not state separate commercial or redistribution rules.
- **Disclaimer:** "DO NOT USE FOR NAVIGATION" (product metadata).
- **Attribution text** (from the EMODnet terms of use, for data products):

  > This data product was created by EMODnet, owned by the European Union and licensed
  > under CC BY 4.0.

  and, for a derived work: "Information used in this [type of derived work] was made
  available by EMODnet, founded by EC DG MARE and funded by EMFAF."

  Cite the product with its DOI: <https://doi.org/10.12770/cf51df64-56f9-4a99-b1aa-36b8d7b743a1>
  (labelled "DOI of the EMODnet DTM 2024" in the EMODnet catalogue). **Not verified:** the
  exact author string EMODnet recommends for this DOI; the catalogue record does not print one.
- **Usage limits:** none stated.
- **Official terms:** <https://emodnet.ec.europa.eu/en/terms-use-emodnet-online-services-data-and-data-products>
- **Product page:** <https://emodnet.ec.europa.eu/en/emodnet-bathymetry-dtm-2024-release>
- **Extent:** <https://erddap.emodnet.eu/erddap/griddap/bathymetry_dtm_2024.fgdc>

## Marine Regions (Maritime Boundaries)

- **Product:** Maritime Boundaries Geodatabase: Maritime Boundaries and Exclusive Economic
  Zones (200NM), version 12 (2023), the latest version listed on the Marine Regions sources
  page. Published by the Flanders Marine Institute (VLIZ).
- **Licence:** "Marine Regions' products have been licensed under CC-BY since Maritime
  Boundaries version 11 (2019)"; the site links to
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Allowed:** what CC BY 4.0 allows, with attribution. Two points to respect:
  - VLIZ "kindly request[s] our users not to make our products available for download
    elsewhere" and to refer people to marineregions.org for the latest versions. Marsad is
    designed never to serve the boundary files themselves, only answers to point queries,
    and the demonstration database image leaves the zones out for the same reason.
  - The disclaimer says Marine Regions "is developed solely for scientific, educational and
    research purposes" and "is not meant to be used for legal, economical (in the sense of
    exploration of natural resources) or navigational purposes". It asks users to contact
    VLIZ for uses beyond the licence terms. **Not verified:** how VLIZ reconciles this
    wording with the commercial use that CC BY 4.0 permits; contact VLIZ before any
    commercial use.
- **Disclaimer:** "The data has no legal value whatsoever." VLIZ expresses no opinion about
  the legal status of any country, territory or area, or about its boundaries.
- **Attribution text** (preferred citation on the sources page):

  > Flanders Marine Institute (2023). Maritime Boundaries Geodatabase: Maritime Boundaries
  > and Exclusive Economic Zones (200NM), version 12. Available online at
  > https://www.marineregions.org/. https://doi.org/10.14284/632

- **Usage limits:** none stated.
- **Official terms:** <https://www.marineregions.org/disclaimer.php>
- **Product page:** <https://www.marineregions.org/sources.php>

## CelesTrak (GP orbital elements)

- **Product:** general perturbations (GP) orbital elements, queried from
  `https://celestrak.org/NORAD/elements/gp.php` (for example by `CATNR` or `GROUP`, with a
  `FORMAT` such as `JSON` or `TLE`). The elements come from US government Space
  Surveillance Network data, received through Space-Track.
- **Licence:** **Not verified.** Neither the usage policy nor the GP documentation states a
  licence. CelesTrak describes its resources as freely available to all users.
- **Allowed (commercial use, redistribution):** **Not verified.** CelesTrak publishes no
  terms on these points. The upstream US government data is also distributed by
  Space-Track under its own user agreement, which we have not reviewed. Marsad is designed
  to store the elements locally for its own computations, not to republish them.
- **Attribution text:** none required on the official pages. Marsad credits the source as
  "Orbital elements: CelesTrak (https://celestrak.org)".
- **Usage limits** (usage policy and GP documentation):
  - CelesTrak checks for new GP data once every 2 hours: do not query more often.
  - Download only the data you need, when you are going to use it, and only once per update.
    Since 26 March 2026 this is enforced: repeated requests get HTTP 403 until the data
    updates.
  - Do not query the directory listings more than once per hour.
  - On HTTP 301, 403, 404 or 500, stop and report to a human instead of retrying. More than
    50 such errors in 2 hours gets the IP address firewalled.
  - Downloading more than 100 MB a day may get the client blocked.
  - Marsad's downloader must cache elements and respect these rules.
- **Official terms:** <https://celestrak.org/usage-policy.php>
- **Formats and query rules:** <https://celestrak.org/NORAD/documentation/gp-data-formats.php>

### CelesTrak SATCAT (operational status)

- **Product:** the CelesTrak satellite catalogue, queried per satellite from
  `https://celestrak.org/satcat/records.php?CATNR=<id>&FORMAT=JSON`. Marsad reads the
  operational status code and decay date only, to decide which satellites a family
  includes. Nothing from SATCAT is republished.
- **Licence, allowed uses, attribution:** as for the GP elements above (not verified, no
  licence stated); credited with the same line.
- **Usage limits** (usage policy, checked in December 2026): CelesTrak says the download
  limits now enforced for GP data will soon apply to SATCAT too. The HTTP error rules
  already apply to all its data: stop on any non-200 response and report to a human. Marsad
  caches each record for 24 hours by default (never less than 2 hours), makes one request
  per satellite and stops at the first error.
- **Status codes:** <https://celestrak.org/satcat/status.php>

## Copernicus Data Space Ecosystem (STAC catalogue)

- **Product:** the public STAC API of the Copernicus Data Space Ecosystem,
  `https://stac.dataspace.copernicus.eu/v1`, collections `sentinel-1-grd`, `sentinel-2-l2a`
  and `sentinel-2-l1c`. The `available_images` tool reads item metadata only: identifier,
  acquisition time, platform, orbit direction and relative orbit, cloud cover, footprint
  and the link to the item. Marsad downloads no image, and searching needs no account.
- **Licence:** the Terms and Conditions say Copernicus Sentinel data is free, full and
  open, under the Copernicus data policy (Commission Delegated Regulation (EU) No
  1159/2013). For other content of the service, the same terms say it is intended for
  non-commercial use and must not be resold or redistributed. **Not verified:** whether
  catalogue metadata counts as Sentinel data or as other content. Marsad therefore returns
  metadata in answers to a query, with a link to the item, and does not mirror or bulk
  republish the catalogue.
- **Attribution:** "Contains modified Copernicus Sentinel data [year]" for derived
  products, and "Copernicus Sentinel data [year]" otherwise, as the Copernicus data policy
  asks. **Not verified** for answers that only list catalogue metadata; Marsad shows the
  first line in its documentation and in the tool description to be safe.
- **Usage limits** (Quotas page, checked on 2026-12-13): for registered users, 4 concurrent
  connections and 20 MB/s, and a request quota that the page applies to S3 access. Marsad
  sends catalogue requests one at a time per process, at least 0.2 s apart, follows at most
  10 result pages per search, and stops with an error on HTTP 429 instead of retrying.
- **Official terms:** <https://dataspace.copernicus.eu/node/10> (Terms and Conditions)
- **Quotas:** <https://documentation.dataspace.copernicus.eu/Quotas.html>

## USGS LandsatLook (STAC catalogue)

- **Product:** the public STAC API of the USGS Earth Resources Observation and Science
  (EROS) Center, `https://landsatlook.usgs.gov/stac-server`, collection `landsat-c2l2-sr`
  (Landsat Collection 2, level 2 surface reflectance; Marsad keeps Landsat 8 and 9). The
  `available_images` tool reads item metadata only: identifier, acquisition time, platform,
  WRS-2 path and row (the orbit direction is derived from the row), cloud cover, footprint
  and the link to the item. Marsad downloads no image, and searching needs no account.
- **Licence:** the USGS answers that "There are no restrictions on Landsat data downloaded
  from the USGS; it can be used or redistributed as desired." Commercial use is therefore
  allowed.
- **Attribution:** the USGS requests "a statement of the data source when citing, copying,
  or reprinting USGS Landsat data". Marsad uses "Landsat imagery courtesy of the U.S.
  Geological Survey" in its documentation and in the tool description.
- **Usage limits:** none stated. Requests share the pacing of the Copernicus catalogue: one
  at a time per process, at least 0.2 s apart, at most 10 result pages per search, and an
  error on HTTP 429 instead of a retry.
- **Official terms:** <https://www.usgs.gov/faqs/are-there-any-restrictions-use-or-redistribution-landsat-data>
- **Data citation:** <https://www.usgs.gov/centers/eros/science/usgs-eros-archive-data-use-and-citation>
- **Landsat data policy** (linked from the collection): <https://d9-wret.s3.us-west-2.amazonaws.com/assets/palladium/production/s3fs-public/atoms/files/Landsat_Data_Policy.pdf>

## NASA CMR-STAC, Alaska Satellite Facility (NISAR)

- **Product:** NASA's Common Metadata Repository STAC API for the Alaska Satellite Facility
  DAAC, `https://cmr.earthdata.nasa.gov/stac/ASF`, collection
  `NISAR_L1_RSLC_PROVISIONAL_V1_1` (NISAR L-band level 1 RSLC, one item per frame). The
  `available_images` tool reads item metadata only: identifier, start and end time,
  footprint and the link to the item; the orbit direction and relative orbit are read from
  the product name (JPL D-102255C naming convention). Searching needs no account; Marsad
  downloads no file (downloads would need an Earthdata login).
- **Licence:** the collection page says it "is openly shared, without restriction, in
  accordance with the EOSDIS Data Use and Citation Guidance". NASA states that its Earth
  science data are available "fully, openly, and without restrictions", "freely available
  for corporate use as well". Commercial use is therefore allowed.
- **Attribution:** the EOSDIS guidance asks to cite the dataset; Marsad names NASA, the ASF
  DAAC and the collection in its documentation.
- **Delay and coverage:** frames appear in the catalogue more than a month after
  acquisition, and the observation plan favours land, ice and coasts over the open ocean.
- **Official terms:** <https://earthdata.nasa.gov/learn/articles/nasa-earth-science-data-yours-use-fully-and-without-restrictions>
- **Collection:** <https://www.earthdata.nasa.gov/data/catalog/asf-nisar-l1-rslc-provisional-v1-1>

## NASA CMR-STAC, LAADS (VIIRS)

- **Product:** NASA's CMR STAC API for the Level-1 and Atmosphere Archive and Distribution
  System, `https://cmr.earthdata.nasa.gov/stac/LAADS`, collections `VJ102DNB_2.1` (VIIRS
  day/night band level 1B on NOAA-20) and `VJ202DNB_2.1` (the same on NOAA-21), one item
  per 6-minute granule. The `available_images` tool reads item metadata only: identifier,
  start and end time, footprint and the link to the item; the satellite comes from the
  collection. Searching needs no account; Marsad downloads no file.
- **Licence:** NASA Earth science data is available "fully, openly, and without
  restrictions", corporate use included (see the NISAR section). VIIRS on the NOAA
  satellites is a NOAA instrument, and NOAA data is in the U.S. public domain.
- **Note:** Suomi NPP is not supported: NOAA began deorbiting it on 1 December 2026.
- **Official terms:** <https://earthdata.nasa.gov/learn/articles/nasa-earth-science-data-yours-use-fully-and-without-restrictions>
- **Suomi NPP end:** <https://www.nesdis.noaa.gov/news/noaa-deorbit-the-suomi-npp-satellite-after-more-15-years-service>

## ESA acquisition plans

- **What:** the Sentinel-1 and Sentinel-2 acquisition plans (KML) of Sentinel Online, read by
  `marsad-validate-passes` to check pass timing. No tool, API or map uses them.
- **Terms:** the website's contents are for non-commercial use and may not be resold,
  redistributed or used for derivative works without written authorisation. Read on
  24 December 2026: <https://sentinels.copernicus.eu/web/sentinel/terms-conditions>
- **In this repository:** no plan file and no planned time, only the statistics of the
  comparison. Users download the plans from ESA themselves.
- **Credit:** European Space Agency - ESA.

## Demonstration data in this repository

`data/demo/` is the only data versioned here. It contains a polygon drawn for Marsad and a
list of depth control points taken from published PANGAEA datasets (CC BY 3.0 or CC BY 4.0)
and from one open access article (Solovieva et al. 2025, CC BY), each cited point by point. See [data/demo/README.md](data/demo/README.md).
