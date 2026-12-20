# JEPAfish Arena template

<a href="https://jepafish.com/"><img src="public/logos/jepafish-share.png" alt="Play JEPAfish at jepafish.com" width="800"></a>

**JEPAfish by Justin Diamond** · [Original project](https://github.com/Justin-Diamond/JEPAfish-arena) · [Live Arena](https://jepafish.com/)

This source-available React and Vite project runs the chess engines, analysis and replay viewer in the browser. Challenge an engine, watch two engines play, share a game link or export PGN and JSON files. The archive includes the leaderboard, recorded OpenBench matches and the whitepaper. The tournament results are a snapshot. There is no OpenBench server, admin panel, contact database, signup or traffic tracking.

## Run locally

Install Node.js 22.12 or later with npm. Extract the entire ZIP and open a terminal in the folder containing this README and `package.json`.

```sh
npm ci
npm run dev
```

Open the local URL printed by Vite in a current browser. Keep the terminal running. Opening `index.html` directly from disk prevents workers and game data from loading.

## Publish a static copy

```sh
npm run build
npm run preview
```

Preview the build at the address printed in the terminal. Upload the **contents of `dist/`** to a static host, including the notices, licenses, engine assets and replay directories. Relative URLs support a GitHub Pages project subfolder. Use HTTPS and serve WebAssembly files as `application/wasm`. Preserve the bytes of the replay `.bin` files. The viewer handles their gzip decoding.

The source ZIP is several hundred megabytes because it includes the replay collection, weights, downloadable engine packages and research files. Visitors load the selected game and engine assets on demand.

## Make it yours

- Start with `Home.jsx`, `home-copy.json`, `home.css` and `index.html` for the landing page, metadata, contact links and attribution. Edit `Welcome.jsx` to introduce the person running your copy.
- Change `Play.jsx` and `browser-engines.js` for game controls and the browser opponent list. Keep each worker with its matching model files, source and third-party notices under `public/`.
- Edit `ReviewLayout.jsx`, `review-layout.css` and `MatchEvaluation.jsx` for the game dashboard. The model weights in `public/engine/` also supply the feature maps.
- The standings and game library use `official.js`, `public/arena384/`, `public/official/`, `public/calibration/` and `public/supplement/`. Keep the indexes, match IDs and replay batches together. The paper and its figures are under `public/` and `public/study-data/`.

## License

For personal, educational, research and other noncommercial use, keep the [license](LICENSE), copyright notice and credit **JEPAfish by Justin Diamond** when sharing or hosting a modified version. Commercial use requires a separate written license from [Justin Diamond](mailto:justindiamondhq@gmail.com). Third-party code and artwork retain their own terms. See the notices bundled with each engine, [artwork credits](public/logos/README.md) and the generated `dist/NOTICES.txt`. The original paper, figures and analysis have a separate [Creative Commons Attribution 4.0 license](https://creativecommons.org/licenses/by/4.0/).
