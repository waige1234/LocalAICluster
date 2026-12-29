# Local dashboard

Use Node 20 and npm 10. Run `npm ci --prefer-offline --ignore-scripts --no-audit --no-fund` here, using a trusted HTTPS registry. No bundling or CDN is required. The local FastAPI host serves `index.html` as /, `app.js` and `style.css` under /ui/, and `node_modules/vue/dist/vue.global.prod.js` as /ui/vue.js. Keep the [Vue 3.5.22 MIT license](https://github.com/vuejs/core/blob/v3.5.22/LICENSE) when distributing Vue.

Open the loopback control API in a browser. Enter the session bearer token in the password field and connect. The page keeps it in memory only. Disconnect reloads the page. Use manual refresh and task lookup. The dashboard does not save prompts or credentials in browser storage. Only submit to an authorized engine and model. Link tests generate traffic on request. Missing data is shown as a dash.

Run `node --check app.js`, `npm ls vue --depth=0` and `node test.cjs`. The Node test renders the empty state and exercises connection, submission, cancellation and link measurements with in-memory fixtures. Check unauthorized access, refresh and measured results separately against the running local API.

The lockfile records MIT licenses except for entities 4.5.0 (BSD-2-Clause), picocolors 1.1.1 (ISC) and source-map-js 1.3.0 (BSD-3-Clause). Only the Vue global runtime is served. Do not expose node_modules as a static directory. Preserve applicable license texts and notices if packaging any dependencies.
