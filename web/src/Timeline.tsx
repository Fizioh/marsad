import { useEffect, useRef, useState } from "react";

import type { Pass } from "./api";
import { passTime } from "./PassList";
import { sensorClass } from "./style";
import { HOUR, NEAR_HOURS, dayStart, formatMoment, isNear, lanes, percent } from "./timeline";

/** Hours the cursor moves per animation step, and the step's length in milliseconds. */
const STEP_HOURS = 0.25;
const STEP_MS = 80;

interface Props {
  passes: Pass[];
  /** First UTC day shown, YYYY-MM-DD. */
  day: string;
  days: number;
  /** The cursor, in milliseconds, or null when every pass is shown. */
  time: number | null;
  onTime: (time: number | null) => void;
  selected: number | null;
  onSelect: (index: number) => void;
}

/**
 * The passes on a time axis, one lane per satellite. The cursor picks the moment shown on the
 * map; playing moves it through the period.
 */
export default function Timeline({ passes, day, days, time, onTime, selected, onSelect }: Props) {
  const start = dayStart(day);
  const end = start + days * 24 * HOUR;
  const [playing, setPlaying] = useState(false);
  const latest = useRef(time);
  useEffect(() => {
    latest.current = time;
  }, [time]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      const next = (latest.current ?? start) + STEP_HOURS * HOUR;
      latest.current = next;
      if (next >= end) {
        onTime(end);
        setPlaying(false);
      } else {
        onTime(next);
      }
    }, STEP_MS);
    return () => window.clearInterval(timer);
  }, [playing, start, end, onTime]);

  const near = time === null ? [] : passes.filter((pass) => isNear(pass, time));
  const hours = time === null ? 0 : (time - start) / HOUR;

  return (
    <section className="timeline" aria-label="Timeline">
      <div className="timeline-bar">
        <button
          type="button"
          aria-pressed={playing}
          onClick={() => {
            if (!playing && (time === null || time >= end)) onTime(start);
            setPlaying(!playing);
          }}
        >
          {playing ? "Pause" : "Play"}
        </button>
        <span className="moment" aria-live="polite">
          {time === null
            ? "All passes"
            : `${formatMoment(time)}: ${near.length} pass${near.length === 1 ? "" : "es"} within ${NEAR_HOURS} h`}
        </span>
        {time !== null && (
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              onTime(null);
            }}
          >
            Show all
          </button>
        )}
      </div>
      <div className="lanes">
        {lanes(passes).map((lane) => (
          <div key={lane.satellite} className="lane">
            <span className="lane-name">{lane.satellite}</span>
            <div className="lane-track">
              {lane.passes.map((index) => {
                const pass = passes[index];
                if (!pass) return null;
                return (
                  <button
                    key={pass.start}
                    type="button"
                    className={`mark ${sensorClass(pass.sensor)}`}
                    aria-pressed={index === selected}
                    aria-label={`${pass.satellite}, ${passTime(pass)}`}
                    style={{
                      left: `${percent(Date.parse(pass.start), start, days)}%`,
                    }}
                    onClick={() => {
                      setPlaying(false);
                      onTime(Date.parse(pass.start));
                      onSelect(index);
                    }}
                  />
                );
              })}
              {time !== null && (
                <span className="cursor" style={{ left: `${percent(time, start, days)}%` }} />
              )}
            </div>
          </div>
        ))}
      </div>
      <input
        type="range"
        aria-label="Time shown on the map, hours from the first day"
        min={0}
        max={days * 24}
        step={STEP_HOURS}
        value={hours}
        onChange={(event) => {
          setPlaying(false);
          onTime(start + Number(event.target.value) * HOUR);
        }}
      />
    </section>
  );
}
