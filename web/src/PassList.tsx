import type { Pass } from "./api";
import { passCalendar } from "./calendar";
import { sensorClass } from "./style";

/** "Mon 14 Dec, 06:52–06:53 UTC" for a pass. */
export function passTime(pass: Pass): string {
  const start = new Date(pass.start);
  const end = new Date(pass.end);
  const day = start.toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  const clock = (date: Date) => date.toISOString().slice(11, 16);
  return `${day}, ${clock(start)}–${clock(end)} UTC`;
}

interface Props {
  passes: Pass[];
  selected: number | null;
  onSelect: (index: number) => void;
}

/** Save the listed passes as a file that calendar applications open. */
function saveCalendar(passes: Pass[]) {
  const text = passCalendar(passes, "the Gulf of Oman");
  const url = URL.createObjectURL(new Blob([text], { type: "text/calendar" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `marsad-passes-${passes[0]?.start.slice(0, 10)}.ics`;
  link.click();
  // Some browsers read the file after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Passes as a list of buttons; the selected one is pressed. */
export default function PassList({ passes, selected, onSelect }: Props) {
  if (passes.length === 0) return <p className="hint">No pass in this period.</p>;
  return (
    <>
      <ol className="passes" aria-label="Passes over the demonstration area">
        {passes.map((pass, index) => (
          <li key={`${pass.norad_id}-${pass.start}`}>
            <button
              type="button"
              aria-pressed={index === selected}
              className={sensorClass(pass.sensor)}
              onClick={() => onSelect(index)}
            >
              <strong>{pass.satellite}</strong> {passTime(pass)}
              <small>
                {pass.orbit_direction}, max elevation {Math.round(pass.max_elevation_deg)}°
              </small>
            </button>
          </li>
        ))}
      </ol>
      <button type="button" onClick={() => saveCalendar(passes)}>
        Add these passes to a calendar
      </button>
    </>
  );
}
