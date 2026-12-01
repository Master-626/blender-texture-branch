# Atlas · one object, two suppliers

Open **source.blend** in Blender 4.5. Keep the `source` and `replacement` directories beside it; do not move just the .blend. Files are original synthetic demonstration artwork, not sourced from an artist or client.

- **Atlas Vessel** and **Museum Twin** share one mesh and a material with nested shader groups. Branch the former; inspect the latter as an unaffected peer.
- **Atlas Beacon** uses a two-tile UDIM inlay. It belongs to **Expedition Assets** with Atlas Vessel. Museum Twin is outside.
- **replacement/review:** two supplier versions of BaseColor.png; only Inlay.1001.png, not Inlay.1002.png. An object-only choice can resolve the ambiguity; a collection-wide switch must not ignore the missing tile.
- **replacement/ready:** one unambiguous surface and both numbered tiles. **replacement/missing:** intentionally no texture images.
- After enabling the extension (Preferences → Get Extensions → Install from Disk), open the Texture Branch tab in the viewport sidebar. Use a replacement directory relative to the project, e.g. //replacement/ready, and a new sibling .blend for the result.

Do not overwrite this input. The included generator reconstructs the geometry and graphics from code. See the repository README and LICENSE-ASSETS.md for full instructions and permission to reuse.
