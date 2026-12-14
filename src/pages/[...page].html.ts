import type { APIRoute } from 'astro';

// Keep the original directory URLs: /contacto/ resolves to /contacto/index.html.
export function getStaticPaths() {
  const snapshots = import.meta.glob<string>('../snapshot/**/index.html', {
    eager: true, query: '?raw', import: 'default',
  });
  return Object.entries(snapshots).map(([file, html]) => {
    if (!html.includes('</html>')) throw new Error(`Incomplete snapshot: ${file}`);
    return { params: { page: file.slice('../snapshot/'.length, -'.html'.length) }, props: { html } };
  });
}

export const GET: APIRoute = ({ props }) => new Response(props.html, {
  headers: { 'Content-Type': 'text/html; charset=utf-8' },
});
