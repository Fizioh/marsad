import { useState } from "react";

import { type ViewState, mcpCall, viewLink } from "./view";

interface Props {
  view: ViewState;
  location?: { origin: string; pathname: string };
}

/** The link of the current view, and the MCP call an agent makes to get the same answer. */
export default function SharePanel({ view, location = window.location }: Props) {
  const [copied, setCopied] = useState("");
  const link = viewLink(view, location);
  const call = mcpCall(view);
  const callText = call ? JSON.stringify(call, null, 2) : "";

  const copy = async (what: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(`${what} copied`);
    } catch {
      setCopied(`Could not copy the ${what.toLowerCase()}: select it and copy it by hand.`);
    }
  };

  return (
    <section className="share" aria-label="Share this view">
      <label>
        Link
        <input readOnly value={link} onFocus={(event) => event.target.select()} />
      </label>
      <button type="button" onClick={() => void copy("Link", link)}>
        Copy link
      </button>
      {call ? (
        <>
          <p className="hint">
            Same answer for an agent: <code>{call.tool}</code> on the Marsad MCP server.
          </p>
          <pre aria-label="MCP call">{callText}</pre>
          <button type="button" onClick={() => void copy("MCP call", callText)}>
            Copy MCP call
          </button>
        </>
      ) : (
        <p className="hint">
          {view.satellites.length === 0
            ? "Choose a satellite to get an MCP call."
            : "This list has no MCP tool yet: the HTTP API answers it."}
        </p>
      )}
      <p className="hint" aria-live="polite">
        {copied}
      </p>
    </section>
  );
}
