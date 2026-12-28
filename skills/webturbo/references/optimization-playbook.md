# High-Leverage Web Performance Optimization Playbook

Deep technical reference for Step 2 of `webturbo`. Apply only the levers supported by your measured `perf-report.json` bottleneck.

---

## 1. Delivery, Compression & Caching
- Serve hashed static assets with `Cache-Control: public, max-age=31536000, immutable`; keep HTML short-lived or `no-cache` with ETag/revalidation.
- Enable **Brotli** (preferred) with Gzip fallback; serve over HTTP/2 or HTTP/3. Avoid domain sharding under HTTP/2+.
- Defer third-party analytics, chat widgets, and embeds (`defer`, `async`, or load on first user interaction); use lightweight click-to-load facades for embedded videos/maps.
- Verify warm cache effectiveness via `--warm` in `perf_audit.py`—repeat-visit transfer KB should drop sharply for static bundles.

## 2. Critical Rendering Path & CSP Safety
- Inline critical above-the-fold CSS (`<= 14 KB`) and load remaining CSS non-blockingly—**always verify `Content-Security-Policy` `style-src` nonce/hash compliance** rather than weakening CSP with `'unsafe-inline'`.
- Mark boot scripts `type="module"` or `defer`; remove legacy polyfills targeting unsupported browsers.
- Limit `<link rel="preload">` strictly to genuinely critical LCP images, primary above-the-fold WOFF2 fonts (with `crossorigin`), and entry modules—over-preloading starves bandwidth and triggers browser warnings.
- Use `<link rel="preconnect">` only for origins actively used during initial render.

## 3. Images, Media & Web Fonts
- Set explicit `width`/`height` or CSS `aspect-ratio` on every image, video, and iframe to eliminate CLS.
- Encode photos/illustrations as **AVIF / WebP** with responsive `srcset` and accurate `sizes`.
- Mark the LCP hero image `loading="eager" fetchpriority="high"`; mark below-the-fold images `loading="lazy" decoding="async"`.
- Prefer system UI font stacks where brand guidelines allow. When loading custom fonts, ship **WOFF2 subsets** (essential for CJK/Chinese fonts where full files exceed several MB), pair `font-display: swap` with metric-matched fallback descriptors (`size-adjust`, `ascent-override`), and use inline SVG / SVG sprites instead of icon fonts.

## 4. JavaScript, React & Vite Optimization
- Split bundles at route boundaries (`React.lazy` / dynamic `import()`); load heavy charts, rich-text editors, diff viewers, and modals lazily on interaction.
- Eliminate barrel-file imports (`import { x } from 'big-lib'`) that defeat tree-shaking; audit duplicate dependencies (`rollup-plugin-visualizer` / `source-map-explorer`).
- Wrap heavy non-urgent UI updates in `startTransition` or `useDeferredValue` to protect typing and click responsiveness; split coarse React Contexts so root state updates do not re-render entire trees.
- Virtualize large tables/lists (render only visible rows + small overscan); clean up timers, `ResizeObserver`, and event listeners on unmount.

## 5. INP & Main-Thread Responsiveness
- Break synchronous work longer than `50 ms` by yielding with `await scheduler.yield()` (fallback `new Promise(r => setTimeout(r, 0))`).
- Offload large JSON/CSV parsing, sorting, filtering, and diffing to **Web Workers** using Transferable objects (`ArrayBuffer`).
- Downsample high-cardinality charts before rendering; attach `passive: true` to scroll/touch listeners and throttle via `requestAnimationFrame`.
- Animate only compositor-friendly properties (`transform`, `opacity`); apply `content-visibility: auto` + `contain-intrinsic-size` to off-screen sections; never leave permanent `will-change` on dozens of elements.

## 6. Data-Heavy Dashboards & Tables
- Push pagination (cursor-based), filtering, and aggregation to the backend; transfer only fields rendered in the viewport.
- Compress large API payloads (Brotli/Gzip) or stream incremental NDJSON chunks instead of blocking the main thread with a multi-megabyte `JSON.parse()`.
- Cache hot queries with ETag / SWR / IndexedDB where appropriate; use incremental WebSocket deltas rather than full-payload polling.
- Lazy-mount off-screen chart panels via `IntersectionObserver`.

## 7. Common Gotchas
- **Never lazy-load the LCP element**: `loading="lazy"` on hero images delays LCP significantly.
- **Do not treat Lighthouse scores as a single truth**: Scores fluctuate; gate on concrete metrics, multi-run medians, and field RUM p75 (`web-vitals`).
- **SSR is not automatically fast**: Uncached serial backend queries in SSR worsen TTFB; cache and parallelize first.
- **Do not break design tokens or accessibility**: Run functional, responsive (no horizontal overflow), and contrast checks after every optimization pass.
