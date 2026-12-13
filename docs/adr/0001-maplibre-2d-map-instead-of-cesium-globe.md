# ADR-0001: Use a 2D MapLibre map instead of a 3D CesiumJS globe

- Status: Accepted
- Date: 2026-12-13
- Deciders: Yassine Benosmane

## Context

The web front end has to show, for a maritime area, the ground tracks of the
tracked satellites, the sensor swaths, the list of upcoming passes and the
footprints of the images found in the catalogue.

The first plan was a 3D globe built with CesiumJS. Constraints that matter:

- The project is open source: anyone should be able to clone the repository
  and run the demo.
- One maintainer, and a front end that must be built and tested in CI.

## Decision

We will use a 2D map built with MapLibre GL JS, because CesiumJS costs too
much to carry for this project:

- CesiumJS is a heavy package.
- Its build configuration is more delicate.
- Its default terrain and imagery rely on a Cesium ion access token.

MapLibre GL JS runs without an account or an API key.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| CesiumJS 3D globe | Heavy package, more delicate configuration, default terrain and imagery tied to a Cesium ion token |

## Consequences

- Positive: lighter front end; the demo runs without an account or a key.
- Negative: no 3D view of the orbits. Web Mercator distorts swaths at high
  latitudes, and tracks crossing the antimeridian need explicit handling.
- Follow-up: re-evaluate a globe view if users ask for global coverage.

## Evidence

- Pull request that introduced the MapLibre map: https://github.com/Fizioh/marsad/pull/40
