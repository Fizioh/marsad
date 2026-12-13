import type { Acquisition } from "./api";
import { passTime } from "./PassList";

export const STATUS_LABELS: Record<Acquisition["status"], string> = {
  image_found: "image found",
  no_image: "no image",
  not_yet_published: "not published yet",
};

interface Props {
  acquisitions: Acquisition[];
}

/** Past passes, newest first, each marked with whether an image was published. */
export default function AcquisitionList({ acquisitions }: Props) {
  if (acquisitions.length === 0) return <p className="hint">No pass in this period.</p>;
  const found = acquisitions.filter((a) => a.status === "image_found").length;
  const checked = acquisitions.filter((a) => a.status !== "not_yet_published").length;
  return (
    <>
      <p className="hint">
        {found} of {checked} past passes produced an image.
      </p>
      <ol className="passes" aria-label="Past passes and their images">
        {[...acquisitions].reverse().map(({ pass, status, image_ids }) => (
          <li key={`${pass.norad_id}-${pass.start}`} className={`check ${status}`}>
            <strong>{pass.satellite}</strong> {passTime(pass)}
            <small>
              <span className="badge">{STATUS_LABELS[status]}</span>
              {image_ids.length > 0 && ` ${image_ids.length} catalogue items`}
            </small>
          </li>
        ))}
      </ol>
    </>
  );
}
