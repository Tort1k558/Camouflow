# Proxy partner links

`proxy.json` is bundled with the desktop app. When its `partners` list is not
empty, the **Proxies** page shows a "Need proxies?" block with one button per
partner. The block is hidden while the list is empty, which is the default.

```json
{
  "partners": [
    {"name": "Example Proxies", "url": "https://example.com/?ref=YOUR_CODE", "note": "Residential and mobile"}
  ]
}
```

Rules enforced by `app/services/partners.py`:

- at most 4 entries; `name` up to 40 characters, `note` up to 80;
- `url` must be `https://` with a real host and no embedded credentials;
- an invalid entry is skipped, a malformed file hides the block.

The block always carries the label "Partner links. CamouFlow may earn a
commission." Keep it truthful: list only providers you actually have an
agreement with, and remove the entry when the agreement ends. Clicking a button
opens the link in the system browser; the app sends nothing to the partner itself.
