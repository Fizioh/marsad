"""Satellite images actually acquired over a zone, from a STAC catalogue."""

from marsad.images.stac import (
    CDSE_STAC_URL,
    COLLECTIONS,
    CatalogueError,
    Image,
    search_images,
)

__all__ = ["CDSE_STAC_URL", "COLLECTIONS", "CatalogueError", "Image", "search_images"]
