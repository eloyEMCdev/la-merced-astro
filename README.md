# La Merced Clínica Dental — Astro nativo

Sitio estático construido con páginas, layouts y componentes `.astro`, una colección de contenido tipada y CSS propio. No utiliza WordPress, Elementor, Astra ni jQuery en el sitio publicado. Conserva las 140 rutas inventariadas del original, además de un 404 propio.

## Estructura

- `src/pages/`: inicio, rutas de contenido y 404.
- `src/layouts/` y `src/components/`: presentación nativa reutilizable.
- `src/content/entries/*.json`: textos, fechas, enlaces e imágenes en bloques estructurados; sin documentos HTML serializados.
- `src/content.config.ts`: contrato validado de la colección.
- `src/data/site.json`: datos de contacto y navegación.
- `src/data/routes.json`: inventario original para detectar pérdidas de rutas.
- `src/styles/global.css`: diseño y adaptación móvil propios.
- `public/media/`: imágenes locales con nombres ASCII derivados del SHA-256 de sus bytes, deduplicadas.
- `tools/import-content.py`: importador histórico offline. No se ejecuta durante el build ni requiere la copia WordPress para compilar.

Para editar textos, modificar la entrada JSON correspondiente respetando el esquema. Las rutas pueden contener caracteres Unicode y deben conservarse exactamente. El nombre histórico `trataminetosdentales` es deliberado para mantener su URL.

## Desarrollo y comprobación

Usar Node **26.12.1**, fijado en `.node-version`, y el lockfile incluido. Node 22.16.0 no cumple el requisito declarado del proyecto.

```sh
npm ci
npm run check
npm test
npm run check:dist
npm run preview
```

`npm test` compila primero el sitio. `check:dist` comprueba la salida generada y no sustituye una revisión visual. Para las pruebas del importador (solo mantenimiento de la migración):

```sh
python3 -B -m unittest discover -s tests -p test_import_content.py -v
```

## GitHub y Cloudflare Pages

La raíz del repositorio es esta carpeta (`site`), **no la carpeta padre**. Destino previsto: `eloyEMCdev/la-merced-astro`, rama `main`.

No incluir respaldos ZIP/DAF, instaladores PHP, bases de datos, credenciales, `.wrangler/`, `node_modules/` ni `dist/`. Las referencias originales se conservan fuera del repositorio. La compilación solo necesita este código y sus dependencias del lockfile.

Crear un proyecto **Cloudflare Pages** conectado al repositorio:

| Campo | Valor |
| --- | --- |
| Framework | Astro |
| Rama de producción | `main` |
| Directorio raíz | raíz del repositorio |
| Comando de compilación | `npm run check && npm run build && npm run check:dist` |
| Directorio de salida | `dist` |
| Node | `26.12.1` mediante `.node-version`; alinear también `NODE_VERSION` si está definida |

No requiere PHP, base de datos, Functions, adaptador SSR ni `wrangler deploy`. Documentación oficial consultada: Cloudflare Pages, **Build configuration** y **Build image / Override default versions**. Tras conectar Pages, verificar el build remoto, rutas profundas, 404 y dominio; una compilación local no prueba el despliegue remoto.

El dominio canónico está fijado en `astro.config.mjs` a `https://lamercedclinica.com`. Antes de publicar bajo un dominio definitivo diferente, actualizarlo junto con `src/data/site.json` y reconstruir.

## Funcionalidad y límites

- Contacto mediante teléfono y correo reales; no se presenta un formulario de envío que carezca de backend.
- El mapa es un enlace externo; no carga automáticamente un iframe.
- No se incorpora Analytics ni el controlador de cookies heredado. Si se añaden servicios externos, revisar su configuración, consentimiento y textos legales antes de activarlos.
- El contenido clínico y sus fechas proceden del original; no se han inventado nuevos tratamientos. Las políticas y promociones históricas deben revisarse editorial y legalmente antes de producción.
- El informe de migración conserva 60 ambigüedades de widgets promocionales repetidos en artículos: se mantuvieron para evitar eliminar texto clínico por inferencia. No constituyen una revisión editorial completada.
- La portada conserva información ampliada en un desplegable HTML nativo; es una reconstrucción de presentación, no una copia pixel a pixel del constructor WordPress.
- El audit de dependencias de esta fase informó cuatro avisos moderados en la cadena de herramientas Astro/SVGO/CSS. No se ha aplicado una degradación forzada de Astro para ocultarlos. Revisar de nuevo las actualizaciones antes de publicar; no se declara un audit limpio.

Preparar este proyecto no autoriza ni realiza por sí mismo un commit, push o despliegue.
