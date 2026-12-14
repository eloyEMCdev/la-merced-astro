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
- Build command: `npm run build`
- Build output directory: `dist`
- Root directory: `/`
- Production branch: `main`
- Node.js: 22 or newer

The contact form and videos are intentionally excluded from this static deployment. The contact email is shown directly; videos should be hosted later on Cloudflare Stream, R2, or another CDN if they are needed.
