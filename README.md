# La Merced Clínica Dental — static Astro snapshot

This project contains a static snapshot of the public WordPress site generated with Astro's static output. The original route structure is preserved, including the service pages and health articles.

## Local development

```sh
npm install
npm run build
npm run dev
```

The snapshot files live in `public/`; Astro copies them unchanged to `dist/` during the build.

## Cloudflare Pages

- Framework preset: **Astro**
- Root directory: `site`
- Build command: `npm run build`
- Output directory: `dist`
- Node.js: 22 or newer

The contact form and other WordPress-backed behavior are intentionally not included in this static phase. They must be connected to a separate form endpoint before launch.
