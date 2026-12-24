# Measuring Marsad

The commands that compare Marsad with reality, and how to run them again.

## Measuring pass accuracy

`marsad-validate-passes` runs the [validation protocol](validation-protocol.md): it
compares the predicted passes with the acquisition plans published by ESA (KML files) over
the demonstration area and writes `validation/passes-<start>.csv` (one row per pass or data
take) and `validation/passes-<start>.md` (metrics, thresholds, PASS or FAIL, plan files,
element epochs, commit). It downloads nothing: save the plans and the element sets first and
keep them with the results, so anyone can replay the measurement.

```bash
marsad-validate-passes --start 2026-12-14 --days 14 \
    --tle validation/elements-2026-12-14.txt \
    --plans plans/S1C_*.kml plans/S1D_*.kml plans/S2B_*.kml plans/S2C_*.kml
```

The command exits with 1 when a threshold is not met; the results are published either way.

With `--images names.txt` (Sentinel-2 image names, one per line), the report also compares the
planned start of each data take with the real one, which is in the names. It does not change
the verdict.

`marsad-check-concordance --days 30` makes a quicker check that needs no plan file: it pairs
the predicted passes of the last 30 days with the images actually published in the
Copernicus catalogue, both ways, and writes a Markdown report. See
[docs/concordance.md](concordance.md) for the method and the latest results.

## Evaluating agents on Marsad

`marsad-eval` asks an agent 100 questions with verified answers (*"which satellite will
be the first to see the Strait of Hormuz between 13 and 16 December 2026?"*), in a
frozen copy of the server, and scores whether it calls the right tools and answers
right. `marsad-eval run --agent oracle` checks the suite without a model;
`--agent anthropic --model claude-opus-5-5` runs a model of the Anthropic API. Questions,
grading and how to add a provider: [docs/evals.md](evals.md).

## Checking depths against the control points

`data/demo/control_points.geojson` holds 20 sea points whose depth was measured
independently of GEBCO (see [data/demo/README.md](../data/demo/README.md) for their sources
and limits; the latest results on GEBCO_2026 are in [docs/depth-check.md](depth-check.md)).
Once the bathymetry is loaded, compare `depth_at` with them:

```bash
marsad-check-depths                          # Markdown report on stdout
marsad-check-depths --output depth-check.md  # or in a file
```

Run it from the repository root (or pass `--points path/to/points.geojson`). The report is a
Markdown table with, for each point, the reference depth, the depth returned by Marsad, the
difference (Marsad minus reference) in metres and relative to the reference, and the grid
that answered with its resolution; then summary statistics (bias, mean absolute difference,
root mean square difference, largest difference, median relative difference, and how many
points fell on land or outside the loaded grids), the date and the Marsad version. The
command exits with status 2 and a message if the bathymetry is not loaded or the database
cannot be reached. The 1965 stations have position uncertainties of the order of a
kilometre on steep slopes, so read large differences there with care.
