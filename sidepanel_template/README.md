# Katalog for Chrome

The side panel opens Katalog alongside a webpage. Submit text, a URL, a YouTube link, a document, an image or a voice recording, then read the resulting book in the panel. **Follow up** adds a public answer to the book. Sources appear at the end. The panel keeps the current form and result in memory while it is open.

## Build and install

Use Node 22 and Chrome 116 or later. From `frontend/`, install dependencies and build the extension.

```sh
npm ci
npm run build:sidepanel
```

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select `sidepanel_template/dist/`.
3. Pin **Katalog** in Chrome's Extensions menu and click its toolbar icon to open the panel.
4. After rebuilding, click **Reload** for Katalog in `chrome://extensions` and reopen the panel.

## Choose a backend

With no API URL configured, the build uses `http://localhost:8000`. For a hosted backend, set `VITE_API_BASE_URL` to the Render HTTPS origin in `frontend/.env.local` or in the build environment, then rebuild. Each build declares Chrome host access for the configured API origin. The extension has no access to webpage contents, browser history or Chrome storage.

Copy the **ID** Chrome shows for the installed extension. Add `chrome-extension://EXTENSION_ID` to the backend's comma-separated `CORS_ORIGINS`, preserving other allowed origins. Restart the backend after changing its environment. API-provider and database credentials belong on the backend.

To try a standalone demonstration, set `VITE_USE_MOCK_API=true` before building. Mock builds use in-memory sample data and request no host permissions. The optional website keepalive is separate from the panel.

## Quick check

Open the panel and submit a public question in **Explain** or **Verify** mode. Check the default **Standard** research depth and try **Scholarly** to look for academic works. The **Follow up** form offers the same choice. Paper references show available publication details and label abstract-only evidence. Check that progress appears, the book opens, **Follow up** accepts another question, and the final source citations open in a tab. Closing the panel clears the local draft. Completed books on a live backend remain in the shared public library. Select the microphone only when you want to record and grant microphone access if Chrome prompts.
