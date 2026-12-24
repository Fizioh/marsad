/** "12.3000° S, 45.1000° W": four decimals, about ten metres. */
export function formatPoint(lon: number, lat: number): string {
  const [ns, ew] = [lat < 0 ? "S" : "N", lon < 0 ? "W" : "E"];
  return `${Math.abs(lat).toFixed(4)}° ${ns}, ${Math.abs(lon).toFixed(4)}° ${ew}`;
}
