import type { Image } from "./api";
import { sensorClass } from "./style";

/** "Sat 12 Dec, 06:52 UTC" for an acquisition time. */
export function acquiredTime(image: Image): string {
  const date = new Date(image.acquired);
  const day = date.toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  return `${day}, ${date.toISOString().slice(11, 16)} UTC`;
}

/** Orbit and cloud cover of an image, in one line. */
export function imageDetails(image: Image): string {
  const parts = [
    image.orbit_direction,
    image.relative_orbit === null ? null : `relative orbit ${image.relative_orbit}`,
    image.cloud_cover === null ? null : `${Math.round(image.cloud_cover)}% cloud`,
  ];
  return parts.filter(Boolean).join(", ");
}

interface Props {
  images: Image[];
  selected: number | null;
  onSelect: (index: number) => void;
}

/** Catalogue images as a list; the selected one shows its metadata and catalogue link. */
export default function ImageList({ images, selected, onSelect }: Props) {
  if (images.length === 0) return <p className="hint">No image in the catalogue.</p>;
  return (
    <ol className="passes" aria-label="Images acquired over the demonstration area">
      {images.map((image, index) => (
        <li key={image.id}>
          <button
            type="button"
            aria-pressed={index === selected}
            className={sensorClass(image.collection)}
            onClick={() => onSelect(index)}
          >
            <strong>{image.satellite ?? image.collection}</strong> {acquiredTime(image)}
            <small>{imageDetails(image)}</small>
          </button>
          {index === selected && (
            <p className="image-meta">
              <code>{image.id}</code>
              {image.url && (
                <>
                  {" "}
                  <a href={image.url} target="_blank" rel="noreferrer">
                    catalogue item
                  </a>
                </>
              )}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
