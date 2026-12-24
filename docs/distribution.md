# Listing Marsad in MCP directories

Ready-to-use entries for each directory. Nothing here is submitted automatically: the
package must be on PyPI first ([releasing.md](releasing.md)). Submission rules were read on
2026-12-24 and change often: check the linked page before submitting.

## Texts

| Field | Text |
| --- | --- |
| Name | Marsad |
| Registry name | `io.github.Fizioh/marsad` |
| One line (100 characters at most) | Which satellite sees which sea area, and when: passes, images, depths and maritime zones. |
| Licence | Apache-2.0 |
| Command | `uvx marsad` |
| Categories | Aerospace, location and maps, research and data |
| Tags | satellite, sentinel, landsat, maritime, bathymetry, earth-observation, postgis |

Description:

> Marsad answers questions about the sea from open data. Ask when Sentinel-1, Sentinel-2,
> Landsat 8/9, NISAR or VIIRS next passes over an area, up to 16 days ahead, and which
> images were already taken, from the Copernicus, USGS and NASA catalogues. Both work
> with no account, key or database. With a PostGIS database loaded from GEBCO and Marine
> Regions, it also gives the depth and the maritime zone at a point. All tools are
> read-only. A predicted pass is an opportunity, not a promise of an image. Not for
> navigation or legal use.

Example prompts:

- Which Sentinel satellites pass over the Strait of Hormuz in the next three days?
- Were images published over the Gulf of Oman last week, with less than 20 % cloud?
- When does Landsat next see the Strait of Gibraltar?

## Directories, in this order

1. **[Official MCP registry](https://registry.modelcontextprotocol.io)**: the entry is
   [`server.json`](../server.json). *Actions > MCP registry > Run workflow* on the version
   tag publishes it, signed in through GitHub. The registry checks that the README on PyPI
   holds the `mcp-name` line, so keep it. A published version cannot be changed. Other
   directories read this registry.
2. **[Glama](https://glama.ai/mcp/servers)**: lists public GitHub repositories by itself.
   Sign in with GitHub, claim the server, and check that its build starts `marsad-mcp`
   over stdio (it does without a database).
3. **[awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers)**: a pull
   request, *Aerospace & Astrodynamics* section, alphabetical order. It asks for a link to
   the Glama listing in our README first. Line to add:

   ```markdown
   - [Fizioh/marsad](https://github.com/Fizioh/marsad) [![Fizioh/marsad MCP server](https://glama.ai/mcp/servers/Fizioh/marsad/badges/score.svg)](https://glama.ai/mcp/servers/Fizioh/marsad) 🎖️ 🐍 ☁️ 🍎 🪟 🐧 - Which satellite sees which sea area, and when: Sentinel, Landsat, NISAR and VIIRS passes and published images, depths and maritime zones, from open data.
   ```

4. **[PulseMCP](https://www.pulsemcp.com/submit)** and **[mcp.so](https://mcp.so)**: a short
   form with the repository address and the texts above. Look for an existing entry first.
5. **Hosted server only**, once it is online: [Smithery](https://smithery.ai/new) (public
   HTTPS address of the server) and the
   [Claude connectors directory](https://claude.com/docs/connectors/building/submission).
   The latter asks for a paid Claude plan, a documentation page, a privacy policy, a
   support contact, an icon and a test account with data. Our tools already have the
   titles and read-only hints it requires.
