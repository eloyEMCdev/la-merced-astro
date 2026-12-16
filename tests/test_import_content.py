import importlib.util
import pathlib
import tempfile
import unittest

MODULE = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'import-content.py'

def importer():
    spec = importlib.util.spec_from_file_location('content_import', MODULE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class ImportTests(unittest.TestCase):
    def test_nested_relative_link_uses_page_directory(self):
        entry, _ = importer().extract('<main><p><a href="child/">Next</a></p></main>', 'section/page', {'child', 'section/page/child'}, {})
        self.assertEqual(entry['blocks'][0]['content'][0]['href'], '/section/page/child/')

    def test_table_excludes_toggle_but_keeps_price(self):
        html = '<main><table><tr><td>50 €<label class="seo-btn">Toggle</label></td></tr></table></main>'
        entry, _ = importer().extract(html, '', {''}, {})
        self.assertEqual(entry['blocks'][0]['rows'], [['50 €']])

    def test_native_blocks_exclude_chrome_preserve_inline(self):
        self.assertTrue(MODULE.exists(), 'native content importer is missing')
        m = importer()
        html = '<title>SEO</title><meta name="description" content="Real"><header><p>Menu</p></header><div data-elementor-type="wp-page"><h1>Title</h1><p>Clinical <strong>full text</strong> <a href="http://contacto">contact</a>.</p><ul><li>One</li><li>Two</li></ul><form><p>Spam</p></form></div><footer>Footer</footer>'
        result, audit = m.extract(html, '', {'', 'contacto'}, {})
        self.assertEqual(result['title'], 'Title')
        self.assertEqual(result['seoTitle'], 'SEO')
        self.assertEqual([b['type'] for b in result['blocks']], ['paragraph', 'list'])
        self.assertIn({'text':'full text', 'bold':True}, result['blocks'][0]['content'])
        self.assertIn({'text':'contact', 'href':'/contacto/'}, result['blocks'][0]['content'])

    def test_gallery_caption_and_expired_institution_images(self):
        m = importer()
        html = '<main><h1>Gallery</h1><div class="elementor-image-carousel"><img src="/wp-content/uploads/a.jpg" alt="A"><img src="/wp-content/uploads/b.png" alt="B"></div><figure><img src="https://media-exp1.licdn.com/expired" alt="Logotipo CEU"><figcaption>Real caption</figcaption></figure></main>'
        entry, audit = m.extract(html, 'gallery', {'gallery'}, {'/wp-content/uploads/a.jpg':'/media/a.jpg','/wp-content/uploads/b.png':'/media/b.png','/institutions/ceu.ico':'/media/ceu.ico'})
        self.assertEqual(entry['blocks'][0]['type'], 'gallery')
        self.assertEqual(len(entry['blocks'][0]['images']), 2)
        self.assertEqual(entry['blocks'][1]['src'], '/media/ceu.ico')
        self.assertEqual(entry['blocks'][1]['caption'], 'Real caption')
        self.assertEqual(audit['missing_assets'], [])

    def test_import_offline_hash_dedupe_all_routes_and_provenance(self):
        m = importer()
        self.assertTrue(hasattr(m, 'run_import'), 'offline importer pipeline missing')
        with tempfile.TemporaryDirectory() as tmp:
            base=pathlib.Path(tmp); source=base/'reference'; dest=base/'site'
            snapshots=source/'src/snapshot'; snapshots.mkdir(parents=True)
            (snapshots/'index.html').write_text('<main><h1>Home</h1><p>Real</p></main>')
            (snapshots/'contacto').mkdir(); (snapshots/'contacto/index.html').write_text('<main><h1>Contact</h1><p>Address</p></main>')
            uploads=source/'public/wp-content/uploads'; uploads.mkdir(parents=True)
            (uploads/'a.png').write_bytes(b'actual fixture image bytes'); (uploads/'b.png').write_bytes(b'actual fixture image bytes')
            report=m.run_import(source,dest,base/'report.json',expected_count=2)
            self.assertEqual(report['route_count'],2)
            self.assertEqual(report['copied_media_count'],1)
            self.assertEqual(len(report['sources']),2)
            self.assertEqual(report['verification']['entry_count'],2)
            self.assertEqual(report['verification']['internal_link_errors'],[])
            self.assertEqual(report['verification']['media_hash_errors'],[])
            entries=list((dest/'src/content/entries').glob('*.json'))
            self.assertEqual(len(entries),2)
            import json
            mapping=json.loads((dest/'src/data/asset-map.json').read_text())
            self.assertEqual(mapping['/wp-content/uploads/a.png'],mapping['/wp-content/uploads/b.png'])
            self.assertNotIn('rawHTML', ''.join(p.read_text() for p in entries))

    def test_cookie_document_and_images_inside_lists_survive_not_banner(self):
        m=importer()
        html='<main><h1>Cookies</h1><div class="cmplz-document"><h2>Policy</h2><p>Real legal text</p><div class="cmplz-cookiebanner"><p>Accept UI</p></div></div><ul><li>Training<img src="/wp-content/uploads/a.jpg" alt="A"></li></ul></main>'
        entry,audit=m.extract(html,'legal',{'legal'},{'/wp-content/uploads/a.jpg':'/media/a.jpg'})
        self.assertIn('Real legal text',str(entry))
        self.assertNotIn('Accept UI',str(entry))
        self.assertTrue(any(b['type']=='image' for b in entry['blocks']))

    def test_loose_inline_links_hidden_duplicates_and_attached_location_widget(self):
        m=importer()
        html='<div data-elementor-type="wp-post"><h1>Clinical</h1><div>Read <a href="/contacto/">contact</a> <strong>care</strong><span>Visible</span><span class="visually-hidden">Visible</span></div><section class="elementor-top-section"><h2>📍Localización "LA MERCED clínica dental"</h2><p>Repeated address</p></section><p>Clinical text after UI</p></div>'
        entry,audit=m.extract(html,'article',{'article','contacto'}, {})
        self.assertIn({'text':'contact','href':'/contacto/'},entry['blocks'][0]['content'])
        self.assertIn({'text':'care','bold':True},entry['blocks'][0]['content'])
        self.assertEqual(str(entry).count('Visible'),1)
        self.assertNotIn('Repeated address',str(entry))
        self.assertIn('Clinical text after UI',str(entry))
        self.assertTrue(audit['exclusions'])

    def test_linked_images_divider_aliases_and_emoji(self):
        m=importer()
        html='<main><h1>Title</h1><a href="/contacto/"><img src="/wp-content/uploads/a.jpg" alt="A"></a><div class="elementor-divider-separator"></div><p>Keep<img src="https://static.xx.fbcdn.net/images/emoji.php/icon.png" alt="✅"> emoji <a href="/Dental/salud-dental/">Blog</a></p></main>'
        entry,audit=m.extract(html,'x',{'x','blog','contacto'}, {'/wp-content/uploads/a.jpg':'/media/a.jpg'})
        self.assertEqual([b['type'] for b in entry['blocks']],['image','divider','paragraph'])
        self.assertIn({'text':'✅'},entry['blocks'][2]['content'])
        self.assertIn({'text':'Blog','href':'/blog/'},entry['blocks'][2]['content'])

    def test_blog_ui_deduplication_does_not_remove_clinical_repetition(self):
        m=importer()
        html='<main><h1>Blog</h1><ul><li><a href="/article/">Article</a></li></ul><ul><li><a href="/article/">Article</a></li></ul><p>Clinical text</p><p>Clinical text</p><div class="elementor-divider"><span class="elementor-divider-separator"></span></div></main>'
        entry,audit=m.extract(html,'blog',{'blog','article'}, {})
        self.assertEqual(sum(b['type']=='list' for b in entry['blocks']),1)
        self.assertEqual(sum(b['type']=='paragraph' for b in entry['blocks']),2)
        self.assertEqual(entry['blocks'][-1]['type'],'divider')
        self.assertTrue(any(v['reason']=='duplicate_blog_query_ui' for v in audit['exclusions']))

    def test_metadata_real_dates_quote_table_and_encoded_email(self):
        m=importer()
        html='<title>SEO</title><meta property="article:published_time" content="2023-07-31T07:53:08+00:00"><main><h1>Title</h1><blockquote>Quotation</blockquote><table><tr><th>Header</th></tr><tr><td>Cell</td></tr></table><p><a href="/cdn-cgi/l/email-protection" data-cfemail="22434e4162475a434f524e470c414d4f">[email protected]</a></p></main>'
        entry,audit=m.extract(html,'x',{'x'}, {})
        self.assertEqual(entry['published'],'2023-07-31T07:53:08+00:00')
        self.assertEqual(entry['blocks'][0]['type'],'quote')
        self.assertEqual(entry['blocks'][1]['rows'],[['Header'],['Cell']])
        self.assertEqual(entry['blocks'][2]['content'],[{'text':'alc@example.com','href':'mailto:alc@example.com'}])

    def test_blog_cards_remove_only_duplicate_heading_and_read_more_ui(self):
        m=importer()
        html='<main><article><h3><a href="/article/">Real title</a></h3><h3><a href="/article/">Real title</a></h3><p>Real clinical excerpt</p><p><a href="/article/">Real title Leer más »</a></p></article></main>'
        entry,audit=m.extract(html,'blog',{'blog','article'}, {})
        self.assertEqual(sum(b['type']=='heading' for b in entry['blocks']),1)
        self.assertIn('Real clinical excerpt',str(entry))
        self.assertNotIn('Leer más',str(entry))
        self.assertEqual(len(audit['exclusions']),2)

    def test_seo_toggle_labels_are_chrome_not_expanded_clinical_content(self):
        m=importer()
        html='''<main><h1>Clinical</h1><div class="seo-content">
        <p>Clinical introduction <strong>retained</strong>.</p>
        <p><label class="seo-btn seo-btn-more" for="seo-t2">LEER MÁS INFORMACIÓN</label></p>
        <div><label class="seo-btn seo-btn-hide" for="seo-t2">OCULTAR CONTENIDO</label></div>
        <p>Before <label class="seo-btn seo-btn-secondary seo-btn-hide" for="seo-t2">OCULTAR CONTENIDO</label><a href="/contacto/">clinical link</a> after.</p>
        <div>Inline <label class="seo-btn seo-btn-more" for="seo-t2">LEER MÁS INFORMACIÓN</label><em>clinical detail</em>.</div>
        <div class="seo-full"><p>Complete expanded clinical treatment.</p></div>
        <p><label class="seo-btn-note">Ordinary label retained</label></p>
        </div></main>'''
        entry,audit=m.extract(html,'',{'','contacto'}, {})
        text=' '.join(i['text'] for b in entry['blocks'] for i in b.get('content',[]))
        self.assertNotIn('LEER MÁS INFORMACIÓN',text)
        self.assertNotIn('OCULTAR CONTENIDO',text)
        self.assertIn('Complete expanded clinical treatment.',text)
        self.assertIn('Ordinary label retained',text)
        self.assertEqual(len(entry['blocks']),5)
        self.assertIn({'text':'clinical link','href':'/contacto/'},entry['blocks'][1]['content'])
        self.assertIn({'text':'clinical detail','italic':True},entry['blocks'][2]['content'])
        self.assertEqual(sum(v['reason']=='seo_toggle_control' for v in audit['exclusions']),4)

    def test_smart_slider_focus_notes_are_ui_but_photos_and_clinical_text_survive(self):
        m=importer()
        slides=''.join('<div class="n2-ss-slide n2-ow" data-title="'+name+'"><div role="note" class="n2-ss-slide--focus" tabindex="-1">'+name+'</div><img src="/wp-content/uploads/a.jpg" alt="Clinical photo"><p>Clinical slide description.</p></div>' for name in ('Imagen3','Imagen2','Imagen4'))
        html='<main><h1>Home</h1>'+slides+'<p>Imagen3</p><div class="n2-ss-slide--focus">Ordinary content outside a slide.</div><div class="n2-ss-slide" data-title="Other slide title"><div role="note" class="n2-ss-slide--focus">Other slide title</div></div></main>'
        entry,audit=m.extract(html,'', {''}, {'/wp-content/uploads/a.jpg':'/media/a.jpg'})
        self.assertEqual(sum(b['type']=='paragraph' and ''.join(i['text'] for i in b['content']) in ('Imagen3','Imagen2','Imagen4') for b in entry['blocks']),1)
        self.assertEqual(sum(b['type']=='image' for b in entry['blocks']),3)
        self.assertEqual(sum(b['type']=='paragraph' and ''.join(i['text'] for i in b['content'])=='Clinical slide description.' for b in entry['blocks']),3)
        self.assertIn('Ordinary content outside a slide.',str(entry))
        self.assertIn('Other slide title',str(entry))
        self.assertEqual(sum(v['reason']=='slider_focus_label' for v in audit['exclusions']),3)

if __name__ == '__main__':
    unittest.main()
