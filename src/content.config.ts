import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const href = z.string().regex(/^(?:\/(?!\/)|https?:\/\/|mailto:|tel:|#)/);
const inline = z.object({
  text: z.string(), href: href.optional(), bold: z.boolean().optional(),
  italic: z.boolean().optional(), break: z.boolean().optional(),
});
const image = z.object({
  src: z.string().startsWith('/media/'), alt: z.string(), caption: z.string().optional(),
  width: z.number().positive().optional(), height: z.number().positive().optional(),
});
const blocks = z.array(z.discriminatedUnion('type', [
  z.object({ type: z.literal('heading'), level: z.union([z.literal(2), z.literal(3), z.literal(4)]), content: z.array(inline) }),
  z.object({ type: z.literal('paragraph'), content: z.array(inline) }),
  z.object({ type: z.literal('list'), ordered: z.boolean(), items: z.array(z.array(inline)) }),
  image.extend({ type: z.literal('image') }),
  z.object({ type: z.literal('gallery'), images: z.array(image) }),
  z.object({ type: z.literal('quote'), content: z.array(inline) }),
  z.object({ type: z.literal('table'), headers: z.array(z.string()).optional(), rows: z.array(z.array(z.string())) }),
  z.object({ type: z.literal('divider') }),
]));
const pages = defineCollection({
  loader: glob({ base: './src/content/entries', pattern: '**/*.json' }),
  schema: z.object({
    route: z.string().refine((value) => value === '' || (!value.startsWith('/') && !value.endsWith('/') && !value.split('/').some((part) => part === '.' || part === '..'))),
    title: z.string().min(1), seoTitle: z.string().min(1), description: z.string(),
    kind: z.enum(['home', 'blog', 'service', 'page', 'article', 'legal', 'contact', 'team']),
    published: z.string().optional(), cover: z.string().startsWith('/media/').optional(), blocks,
  }),
});
export const collections = { pages };
