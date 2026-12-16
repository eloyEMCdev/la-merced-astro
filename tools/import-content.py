#!/usr/bin/env python3
"""Offline WordPress DOM to native content. Never executes source code."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import unquote, urlsplit

VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
class Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []
    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()
    def text(self):
        return ''.join(c.text() if isinstance(c, Node) else c for c in self.children)
    def has(self, cls):
        return cls in self.attrs.get('class', '').split()

class DOM(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node('document'); self.stack = [self.root]
        self.feed(html)
    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.stack[-1]); self.stack[-1].children.append(n)
        if tag not in VOID: self.stack.append(n)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack = self.stack[:i]; break
    def handle_data(self, data):
        self.stack[-1].children.append(data)

def clean(text):
    return re.sub(r'\s+', ' ', text).strip()

from urllib.parse import urljoin

def link(url, routes, audit, route=''):
    if not url or url == '#': return None
    if url.startswith(('#','mailto:','tel:')): return url
    u = urlsplit(urljoin('/' + route.strip('/') + '/' if route else '/', url))
    if u.scheme in ('javascript','data'): return None
    if u.netloc == 'contacto': return '/contacto/' if 'contacto' in routes else None
    internal = not u.netloc or u.netloc.lower().removeprefix('www.') in {'lamercedclinica.com','lamercedclinicadental.com'}
    if not internal: return url
    path = unicodedata.normalize('NFC', unquote(u.path)).strip('/')
    if path.startswith(('author/','cdn-cgi/')): return None
    path = re.sub(r'^\d{4}/\d{2}/\d{2}/', '', path)
    if path.lower() in {'blog','dental/salud-dental','salud-dental'}: path = 'blog'
    known_aliases={'𝐋𝐀-𝐌𝐄𝐑𝐂𝐄𝐃-𝐜𝐥i𝐧𝐢𝐜𝐚-𝐝𝐞':'salud-dental/𝐋𝐀-𝐌𝐄𝐑𝐂𝐄𝐃-𝐜𝐥i𝐧𝐢𝐜𝐚-𝐝𝐞ntal'}
    if path in known_aliases: path=known_aliases[path]
    if path not in routes:
        matches = [r for r in routes if r.split('/')[-1] == path.split('/')[-1]]
        if len(matches) == 1: path = matches[0]
        else:
            audit['ambiguities'].append({'reason':'unresolved_internal_link_as_text','url':url}); return None
    return ('/' + path + '/' if path else '/') + ('#' + u.fragment if u.fragment else '')

def extract(html, route, routes, assets):
    root = DOM(html).root
    nodes = list(root.walk())
    audit = {'exclusions':[], 'ambiguities':[], 'missing_assets':[]}
    candidates = [n for n in nodes if n.attrs.get('data-elementor-type') in ('wp-page','wp-post')]
    if not candidates: candidates = [n for n in nodes if n.has('entry-content')]
    if not candidates: candidates = [n for n in nodes if n.tag == 'main' or n.attrs.get('id') == 'content']
    main = candidates[0] if candidates else root
    if len(candidates)>1: audit['ambiguities'].append({'reason':'multiple_main_candidates','count':len(candidates)})
    def meta(key):
        return next((n.attrs.get('content','') for n in nodes if n.tag=='meta' and key in (n.attrs.get('name'),n.attrs.get('property'))), '')
    title_node = next((n for n in main.walk() if n.tag=='h1'), None)
    seo = clean(next((n.text() for n in nodes if n.tag=='title'), ''))
    title = clean(title_node.text()) if title_node else seo
    kind = ('home' if not route else 'article' if '/' in route else 'blog' if route=='blog' else 'contact' if route=='contacto' else 'legal' if route.startswith(('politica','aviso-legal')) else 'team' if route=='mar-torrella-girbes' else 'page' if route in {'nuestraclinica','trataminetosdentales'} else 'service')
    entry: dict = dict(route=route,title=title,seoTitle=seo,description=meta('description'),kind=kind,blocks=[])
    published = meta('article:published_time')
    if published and re.match(r'^\d{4}-\d{2}-\d{2}T', published): entry['published'] = published
    cover = assets.get(unicodedata.normalize('NFC',unquote(urlsplit(meta('og:image')).path)))
    if cover: entry['cover'] = cover
    excluded_sections = set()
    excluded_controls = set()
    for node in main.walk():
        if node.tag=='label' and node.has('seo-btn'):
            excluded_controls.add(node)
            audit['exclusions'].append({'reason':'seo_toggle_control','tag':node.tag,'class':node.attrs.get('class',''),'text':clean(node.text())})
        elif node.has('n2-ss-slide--focus') and clean(node.text()) in {'Imagen3','Imagen2','Imagen4'} and node.attrs.get('role')=='note' and node.parent is not None and node.parent.has('n2-ss-slide') and clean(node.text())==node.parent.attrs.get('data-title'):
            excluded_controls.add(node)
            audit['exclusions'].append({'reason':'slider_focus_label','tag':node.tag,'class':node.attrs.get('class',''),'text':clean(node.text()),'evidence':'role=note; direct child of .n2-ss-slide; text equals parent data-title'})
    if route=='blog':
        for card in main.walk():
            if card.tag!='article': continue
            seen_headings=set()
            for node in card.walk():
                if node.tag in ('h2','h3','h4'):
                    signature=clean(node.text())
                    if signature in seen_headings: excluded_sections.add(node)
                    seen_headings.add(signature)
                if node.tag=='p' and clean(node.text()).endswith('Leer más »'):
                    excluded_sections.add(node)
    if main.attrs.get('data-elementor-type')=='wp-post':
        for n in main.walk():
            if n.tag in ('h2','h3') and (clean(n.text()).startswith('📍Localización') or clean(n.text())=='Parking Mercado Central'):
                ancestor=n.parent
                while ancestor is not None and ancestor is not main:
                    if ancestor.has('elementor-top-section'):
                        excluded_sections.add(ancestor); break
                    ancestor=ancestor.parent
        promo={'Nuestro equipo','Variedad de tratamientos de ortodoncia estéticos.','Ortodoncistas especializados.','Blanqueamiento dental.','Rejuvenecimiento facial sin necesidad de cirugía.'}
        for n in main.walk():
            if n.tag in ('h2','h3') and clean(n.text()) in promo:
                audit['ambiguities'].append({'reason':'repeated_attached_promotional_widget_retained_clinical_text_not_deleted','heading':clean(n.text()),'widget_id':n.parent.parent.attrs.get('data-id') if n.parent and n.parent.parent else None})
    def skip(n):
        if n in excluded_sections or n in excluded_controls: return True
        if n.has('visually-hidden') or n.has('screen-reader-text'): return True
        if n.tag in {'header','footer','nav','form','script','style','noscript','iframe','svg','button','input','select','textarea'}: return True
        cls = n.attrs.get('class','').lower()
        return any(s in cls for s in ('related-post','relatedposts','ast-related','post-navigation','entry-meta','cmplz-cookiebanner','cmplz-manage-consent','cmplz-buttons','cookie-notice','wpforms-','elementor-widget-wpforms','elementor-widget-post-info','elementor-widget-share-buttons'))
    def inline(n, attrs=None):
        attrs = dict(attrs or {})
        if isinstance(n,str): return [dict(text=re.sub(r'\s+',' ', n), **attrs)] if n else []
        if skip(n): return []
        if 'data-cfemail' in n.attrs:
            try:
                encoded=bytes.fromhex(n.attrs['data-cfemail'])
                address=bytes(b ^ encoded[0] for b in encoded[1:]).decode('utf-8')
                return [dict(attrs,text=address,href='mailto:'+address)]
            except (ValueError,UnicodeDecodeError,IndexError):
                audit['ambiguities'].append({'reason':'invalid_encoded_email_preserved_as_text'})
        if n.tag in ('b','strong'): attrs['bold']=True
        if n.tag in ('i','em'): attrs['italic']=True
        if n.tag=='a':
            href=link(n.attrs.get('href',''),routes,audit,route)
            if href: attrs['href']=href
        if n.tag=='br': return [{'text':'','break':True}]
        if n.tag=='img' and ('emoji' in n.attrs.get('class','') or 'fbcdn.net/images/emoji' in n.attrs.get('src','')):
            return [{'text':n.attrs.get('alt','')}]
        out=[]
        for c in n.children: out.extend(inline(c,attrs))
        return out
    def image(n):
        src=n.attrs.get('src') or n.attrs.get('data-src','')
        key=unicodedata.normalize('NFC',unquote(urlsplit(src).path))
        if 'licdn.com' in urlsplit(src).netloc:
            key = '/institutions/ceu.ico' if 'CEU' in n.attrs.get('alt','') else '/institutions/uv.ico'
        mapped=assets.get(key)
        if not mapped:
            audit['missing_assets'].append({'src':src,'alt':n.attrs.get('alt','')}); return None
        result=dict(type='image',src=mapped,alt=n.attrs.get('alt',''))
        for dim in ('width','height'):
            if n.attrs.get(dim,'').isdigit(): result[dim]=int(n.attrs[dim])
        return result
    def emit(n):
        if isinstance(n,str):
            if clean(n): entry['blocks'].append({'type':'paragraph','content':[{'text':clean(n)}]})
            return
        if skip(n):
            if n not in excluded_controls and n.tag not in ('script','style','svg'): audit['exclusions'].append({'reason':'chrome_or_form','tag':n.tag,'class':n.attrs.get('class',''),'text':clean(n.text())[:160]})
            return
        if n is title_node: return
        if n.has('elementor-divider-separator'):
            entry['blocks'].append({'type':'divider'}); return
        if n.tag == 'figure' or any(n.has(c) for c in ('elementor-image-carousel','elementor-image-gallery','gallery','wp-block-gallery')):
            images = []
            for img in n.walk():
                if img.tag == 'img':
                    value = image(img)
                    if value and not any(i['src'] == value['src'] for i in images): images.append(value)
            caption = next((clean(c.text()) for c in n.walk() if c.tag=='figcaption'), '')
            if len(images)>1:
                entry['blocks'].append({'type':'gallery','images':images})
            elif images:
                if caption: images[0]['caption']=caption
                entry['blocks'].append(images[0])
            return
        if n.tag in {'h1','h2','h3','h4','h5','h6','p','blockquote'}:
            content=inline(n)
            if clean(''.join(i['text'] for i in content)):
                typ='heading' if n.tag.startswith('h') else 'quote' if n.tag=='blockquote' else 'paragraph'
                b=dict(type=typ,content=content)
                if typ=='heading': b['level']=max(2,min(4,int(n.tag[1])))
                entry['blocks'].append(b)
            for img in n.walk():
                if img.tag=='img': emit(img)
        elif n.tag in ('ul','ol'):
            items=[inline(c) for c in n.children if isinstance(c,Node) and c.tag=='li']
            if items: entry['blocks'].append(dict(type='list',ordered=n.tag=='ol',items=items))
            for child in n.walk():
                if child.tag=='img': emit(child)
        elif n.tag=='img':
            if 'emoji' in n.attrs.get('class','') or 'fbcdn.net/images/emoji' in n.attrs.get('src',''): return
            if n.attrs.get('alt','').lower() in {'previous arrow','next arrow','shadow'}:
                audit['exclusions'].append({'reason':'slider_control_image','alt':n.attrs.get('alt','')}); return
            b=image(n)
            if b: entry['blocks'].append(b)
        elif n.tag=='hr': entry['blocks'].append({'type':'divider'})
        elif n.tag=='table':
            rows=[[clean(''.join(' ' if part.get('break') else part['text'] for part in inline(c))) for c in tr.children if isinstance(c,Node) and c.tag in ('td','th')] for tr in n.walk() if tr.tag=='tr']
            if rows: entry['blocks'].append(dict(type='table',rows=rows))
        else:
            pending=[]
            inline_tags={'a','span','b','strong','i','em','u','s','small','br','sup','sub','time','label'}
            def flush():
                if clean(''.join(i['text'] for i in pending)):
                    entry['blocks'].append({'type':'paragraph','content':list(pending)})
                pending.clear()
            for c in n.children:
                if isinstance(c,str) or (c.tag in inline_tags and not c.has('elementor-divider-separator') and not any(d.tag=='img' and not ('emoji' in d.attrs.get('class','') or 'fbcdn.net/images/emoji' in d.attrs.get('src','')) for d in c.walk())):
                    pending.extend(inline(c))
                else:
                    flush(); emit(c)
            flush()
    emit(main)
    if route=='blog':
        seen=set(); retained=[]
        for b in entry['blocks']:
            signature=json.dumps(b,ensure_ascii=False,sort_keys=True)
            if b['type']=='list' and signature in seen:
                audit['exclusions'].append({'reason':'duplicate_blog_query_ui','block_type':'list'}); continue
            seen.add(signature); retained.append(b)
        entry['blocks']=retained
    return entry,audit


def run_import(source, destination, report_path, expected_count=140):
    source, destination, report_path = Path(source), Path(destination), Path(report_path)
    files = sorted((source/'src/snapshot').rglob('index.html'))
    routes = {unicodedata.normalize('NFC',str(p.parent.relative_to(source/'src/snapshot'))).replace('\\\\','/').removeprefix('.') for p in files}
    if len(files)!=expected_count or len(routes)!=expected_count:
        raise ValueError(f'Expected {expected_count} unique routes, got {len(files)} files / {len(routes)} routes')
    assets: dict = {}; copied: dict = {}; source_media = []
    extensions={'.webp','.jpg','.jpeg','.png','.svg','.gif','.ico','.avif'}
    uploads=source/'public/wp-content/uploads'
    media_files=sorted(p for p in uploads.rglob('*') if p.is_file() and p.suffix.lower() in extensions)
    institution_root=source/'public/institutions'
    media_files += sorted(institution_root.glob('*.ico'))
    media_dir=destination/'public/media'; media_dir.mkdir(parents=True,exist_ok=True)
    for p in media_files:
        payload=p.read_bytes(); digest=hashlib.sha256(payload).hexdigest()
        if digest not in copied:
            name=digest+p.suffix.lower(); (media_dir/name).write_bytes(payload)
            copied[digest]={'path':'/media/'+name,'bytes':len(payload)}
        key=unicodedata.normalize('NFC','/'+p.relative_to(source/'public').as_posix())
        assets[key]=copied[digest]['path']
        source_media.append({'source':key,'sha256':digest,'target':assets[key]})
    data=destination/'src/data'; data.mkdir(parents=True,exist_ok=True)
    (data/'asset-map.json').write_text(json.dumps(assets,ensure_ascii=False,indent=2)+'\n')
    entries_dir=destination/'src/content/entries'; entries_dir.mkdir(parents=True,exist_ok=True)
    report: dict = {'route_count':len(routes),'kind_counts':{},'sources':[], 'block_counts':{},'copied_media_count':len(copied),'total_bytes':sum(v['bytes'] for v in copied.values()),'source_media_count':len(media_files),'media_sources':source_media,'exclusions':[],'ambiguities':[],'missing_assets':[],'empty_pages':[]}
    kinds=Counter(); blocks=Counter()
    for p in files:
        route=unicodedata.normalize('NFC',p.parent.relative_to(source/'src/snapshot').as_posix())
        if route=='.': route=''
        payload=p.read_bytes(); entry,audit=extract(payload.decode('utf-8'),route,routes,assets)
        filename=hashlib.sha256(route.encode()).hexdigest()[:20]+'.json'
        (entries_dir/filename).write_text(json.dumps(entry,ensure_ascii=False,indent=2)+'\n')
        kinds[entry['kind']]+=1; blocks.update(b['type'] for b in entry['blocks'])
        record={'source':p.relative_to(source).as_posix(),'sha256':hashlib.sha256(payload).hexdigest(),'route':route,'entry':'src/content/entries/'+filename,'block_count':len(entry['blocks'])}
        report['sources'].append(record)
        for field in ('exclusions','ambiguities','missing_assets'):
            report[field].extend(dict(route=route,**v) for v in audit[field])
        if not entry['blocks']: report['empty_pages'].append({'route':route,'reason':'No supported editorial blocks in selected main container; see exclusions and ambiguities'})
    report['kind_counts']=dict(kinds); report['block_counts']=dict(blocks)
    written=[json.loads(p.read_text()) for p in sorted(entries_dir.glob('*.json'))]
    if len(written)!=expected_count or {e['route'] for e in written}!=routes:
        raise ValueError('Persisted entry count/routes do not match source routes')
    verification: dict = {'entry_count':len(written),'internal_link_errors':[],'media_hash_errors':[],'source_hash_errors':[],'schema_errors':[]}
    def inspect(value, route):
        if isinstance(value,dict):
            if any(k in value for k in ('rawHTML','html','raw','markup')):
                verification['schema_errors'].append({'route':route,'reason':'serialized_html_field'})
            if 'href' in value and value['href'].startswith('/'):
                target=unquote(urlsplit(value['href']).path).strip('/')
                if target not in routes: verification['internal_link_errors'].append({'route':route,'href':value['href']})
            for k,v in value.items():
                if k in ('src','cover') and isinstance(v,str) and not (destination/'public'/v.lstrip('/')).is_file():
                    verification['schema_errors'].append({'route':route,'reason':'missing_output_image','src':v})
                inspect(v,route)
        elif isinstance(value,list):
            for v in value: inspect(v,route)
        elif isinstance(value,str) and re.search(r'</?(?:script|style|div|span|section|p)(?:\s|>)',value):
            verification['schema_errors'].append({'route':route,'reason':'serialized_html_tag'})
    for e in written: inspect(e,e['route'])
    for digest, asset in copied.items():
        if hashlib.sha256((destination/'public'/asset['path'].lstrip('/')).read_bytes()).hexdigest()!=digest:
            verification['media_hash_errors'].append(asset['path'])
    for record in report['sources']:
        if hashlib.sha256((source/record['source']).read_bytes()).hexdigest()!=record['sha256']:
            verification['source_hash_errors'].append(record['source'])
    report['verification']=verification
    report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True,type=Path)
    parser.add_argument('--destination',required=True,type=Path)
    parser.add_argument('--report',required=True,type=Path)
    parser.add_argument('--expected-count',type=int,default=140)
    args=parser.parse_args()
    result=run_import(args.source,args.destination,args.report,args.expected_count)
    print(json.dumps({k:result[k] for k in ('route_count','kind_counts','block_counts','copied_media_count','total_bytes')}))
