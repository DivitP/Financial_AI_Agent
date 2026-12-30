# Financial AI research workspace

The React client uses the dark palette in [tokens.css](src/tokens.css).
Inter is used when installed, with a local system sans-serif fallback.
[workspace.css](src/workspace.css) controls navigation and research setup.
[styles.css](src/styles.css) contains shared controls, report, data and chart styles.
All icons and charts are inline SVG. The decorative gold contours on the
setup screen are independent of financial data.

The sidebar becomes a **Navigation menu** at 1,000 CSS pixels and below.
Escape closes it and restores focus to the toggle. Use the first Tab stop
to skip directly to the current workspace. Narrow tables and forecast
charts scroll inside their own regions. Use **Show chart values** for
historical prices and **Accessible chart values** for forecast data.
The forecast median uses a dot for one session and a dashed line for
multiple sessions. The ranges describe samples and do not imply validated
confidence. The app respects reduced motion and keeps statuses in text.

## Local verification

Use [the repository runtimes](../../docs/development-runtimes.md) and the
installed Playwright Chromium browser. From this directory run

```sh
npm ci
npm run lint
npm test
npm run build
npm run test:e2e -- --config playwright.release.config.ts
```

The browser suite uses local fixtures and an isolated production preview.
It checks keyboard behavior, route-level axe rules and contrast at 320,
768 and 1,280 pixels. The entry and research views are exercised at
seven widths from 320 to 1,440 pixels. Screenshots under `test-results/`
are local review artifacts. Automated checks do not replace manual
screen-reader, zoom and platform-specific accessibility reviews.
