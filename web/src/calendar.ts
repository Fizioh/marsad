/**
 * The listed passes as an iCalendar file (RFC 5545), which calendar applications import.
 * Kept apart from the components so it is tested without a browser.
 */
import type { Pass } from "./api";

/** "20261214T065200Z" for a date. */
function stamp(date: Date): string {
  return `${date.toISOString().slice(0, 19).replace(/[-:]/g, "")}Z`;
}

function escapeText(text: string): string {
  return text.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\n/g, "\\n");
}

/** Lines longer than 75 characters go on after a line break and a space. The text is ASCII. */
function fold(line: string): string {
  return line.length <= 75 ? line : `${line.slice(0, 75)}\r\n${fold(` ${line.slice(75)}`)}`;
}

/** One event per pass, over ``place``. ``now`` is written as the time of the prediction. */
export function passCalendar(passes: Pass[], place: string, now = new Date()): string {
  const events = passes.flatMap((pass) => [
    "BEGIN:VEVENT",
    // The same pass gets the same id, whatever the seconds of a newer prediction.
    `UID:${pass.norad_id}-${pass.start.slice(0, 13).replace(/\D/g, "")}@marsad`,
    `DTSTAMP:${stamp(now)}`,
    `DTSTART:${stamp(new Date(pass.start))}`,
    `DTEND:${stamp(new Date(pass.end))}`,
    `SUMMARY:${escapeText(`${pass.satellite} over ${place}`)}`,
    `DESCRIPTION:${escapeText(
      `Predicted pass, ${pass.orbit_direction}, max elevation ` +
        `${Math.round(pass.max_elevation_deg)} degrees.\n` +
        "The satellite could take an image; it may not. Not for navigation.",
    )}`,
    // The person is not busy during a pass.
    "TRANSP:TRANSPARENT",
    "END:VEVENT",
  ]);
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Marsad//Satellite passes//EN",
    ...events,
    "END:VCALENDAR",
  ];
  return `${lines.map(fold).join("\r\n")}\r\n`;
}
