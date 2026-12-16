import routes from '../data/routes.json';

export function GET({ site }) {
  const urls = routes.map(route => {
    const href = new URL(route ? '/' + route + '/' : '/', site).href.replaceAll('&', '&amp;');
    return '  <url><loc>' + href + '</loc></url>';
  });
  return new Response(['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">', ...urls, '</urlset>', ''].join('\n'));
}
