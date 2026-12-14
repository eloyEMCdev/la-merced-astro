# La Merced Clínica Dental — static Astro snapshot

This project contains a static snapshot of the public WordPress site generated with Astro's static output. The original route structure is preserved, including the service pages and health articles.

## Local development

```sh
npm install
npm run build
npm run dev
```

The HTML snapshots live in `src/snapshot/`. The Astro endpoint `src/pages/[...page].html.ts` generates each route as a static `index.html` in `dist/`. Images, styles and other assets are served from `public/`.

## Cloudflare Pages

- Framework preset: **Astro**
- Build command: `npm run build`
- Build output directory: `dist`
- Root directory: `/`
- Production branch: `main`
- Node.js: 22 or newer

The contact form and videos are intentionally excluded from this static deployment. The contact email is shown directly; videos should be hosted later on Cloudflare Stream, R2, or another CDN if they are needed.
