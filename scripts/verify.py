"""Independent pre-Refresh structural, semantic and preservation checks."""
import argparse,hashlib,html,json,re,zipfile
from pathlib import Path
from xml.etree import ElementTree as E
import zcommon as Z

def style_signature(xml):
 result=[]
 for p in E.fromstring(xml).iter(Z.W+'p'):
  pr=p.find(Z.W+'pPr');chars=[]
  for run in p.iter(Z.W+'r'):
   rpr=run.find(Z.W+'rPr');style=E.tostring(rpr) if rpr is not None else b''
   for t in run.findall(Z.W+'t'):chars.extend((c,style) for c in (t.text or ''))
  result.append((E.tostring(pr) if pr is not None else b'',chars))
 return result

def object_signature(xml):
 # Text/runs are compared separately. Compare all other objects, nesting and
 # attributes, including tables, drawings, section/page breaks and note anchors.
 skip={Z.W+x for x in ['r','t','rPr','instrText','fldChar']}
 def walk(e):
  if e.tag==Z.W+'rPr':return []
  children=[v for child in e for v in walk(child)]
  if e.tag in skip:return children
  return [(e.tag,sorted(e.attrib.items()),e.text or '',children)]
 return walk(E.fromstring(xml))

def fields(xml):
 stack=[];found=[];outside=[];plain=[]
 def check_plain():
  text=''.join(plain)
  if Z.CITE_RE.search(text):outside.append(text)
 for e in E.fromstring(xml).iter():
  if e.tag==Z.W+'p':check_plain();plain=[]
  if e.tag==Z.W+'fldSimple' and 'ZOTERO_' in e.get(Z.W+'instr',''):raise ValueError('Simple Zotero fields unsupported')
  if e.tag==Z.W+'fldChar':
   kind=e.get(Z.W+'fldCharType')
   if kind=='begin':stack.append({'instr':'','separated':False,'visible':''})
   elif kind=='separate':
    Z.require(bool(stack) and not stack[-1]['separated'],'Unbalanced field separator');stack[-1]['separated']=True
   elif kind=='end':
    Z.require(bool(stack),'Unbalanced field end');f=stack.pop()
    if 'ZOTERO_' in f['instr']:
     Z.require(f['separated'],'Missing field separator');found.append(f)
  elif e.tag==Z.W+'instrText':
   Z.require(bool(stack),'Instruction outside complex field');stack[-1]['instr']+=e.text or ''
  elif e.tag==Z.W+'t':
   if stack:
    for f in stack:f['visible']+=e.text or ''
   plain.append('\0' if any('ZOTERO_ITEM' in f['instr'] for f in stack) else (e.text or ''))
 check_plain()
 Z.require(not stack,'Unclosed complex field')
 return found,outside

def citations(xml):
 return [json.loads(f['instr'].split('CSL_CITATION',1)[1].strip()) for f in fields(xml)[0] if 'ADDIN ZOTERO_ITEM CSL_CITATION' in f['instr']]

def verify(original,output,mapping,meta):
 with zipfile.ZipFile(original) as a,zipfile.ZipFile(output) as b:
  Z.validate_package(a);Z.validate_package(b)
  allowed={'word/document.xml','docProps/custom.xml','[Content_Types].xml','_rels/.rels'}
  Z.require(set(b.namelist())-set(a.namelist())<= {'docProps/custom.xml'},'Unexpected new ZIP parts')
  unchanged=[]
  for n in a.namelist():
   Z.require(n in b.namelist(),'Missing part: '+n)
   if n not in allowed:Z.require(a.read(n)==b.read(n),'Unrelated part changed: '+n)
   if a.read(n)==b.read(n):unchanged.append(n)
  oa=a.read('word/document.xml').decode();ob=b.read('word/document.xml').decode()
  h,idx,refs=Z.reference_section(oa);pa=Z.paragraphs(oa);pb=Z.paragraphs(ob)
  Z.require(set(refs)==set(mapping),'Incomplete reference mapping')
  Z.require(len(pa)==len(pb),'Paragraph loss')
  Z.require(style_signature(oa)==style_signature(ob),'Visible text/run formatting/paragraph properties changed')
  Z.require(object_signature(oa)==object_signature(ob),'Document objects or structure changed')
  expected=[(i,[meta[mapping[n]]['csl']['id'] for n in nums]) for i,p in enumerate(pa[:h]) for _,_,nums,_ in Z.supported_tokens(p)]
  root_open=re.search(r'<w:document\b[^>]*>',ob)[0]
  actual=[(i,[it['uris'][0] for it in c['citationItems']]) for i,p in enumerate(pb[:h]) for c in citations(root_open+p+'</w:document>')]
  Z.require(expected==actual and bool(expected),'Citation position/URI mismatch or no citations')
  for n,entry in refs.items():
   c=meta[mapping[n]]['csl'];doi=Z.extract_doi(entry)
   if doi:Z.require(doi==c.get('DOI','').lower(),f'Reference {n} DOI mismatch')
   else:Z.require(bool(c.get('URL')) and c['URL'].rstrip('/') in entry.rstrip('/'),f'Reference {n} URL mismatch')
   Z.require(bool(Z.fold(c.get('title'))) and Z.fold(c['title']) in Z.fold(entry),f'Reference {n} title mismatch')
  fs,outside=fields(ob);cs=citations(ob)
  Z.require(not outside,'Plain bracket citations outside Zotero fields')
  Z.require(sum('ADDIN ZOTERO_BIBL ' in f['instr'] for f in fs)==1,'Expected one bibliography field')
  Z.require(len({c['citationID'] for c in cs})==len(cs),'Duplicate citationID')
  for c in cs:
   Z.require(c.get('schema') and c.get('properties',{}).get('noteIndex')==0,'Invalid main-text field schema/noteIndex')
   Z.require(bool(c.get('citationItems')),'Empty citation')
   for it in c['citationItems']:
    uri=it['uris'][0];Z.require(bool(Z.URI_RE.fullmatch(uri)),'Invalid library URI');key=uri.rsplit('/',1)[-1]
    Z.require(it['itemData']==meta[key]['csl'] and it['itemData']['id']==uri,'Embedded data/URI drift')
  # Verify non-Zotero custom properties by XML value and attributes.
  def props(z):
   if 'docProps/custom.xml' not in z.namelist():return []
   return [E.tostring(e) for e in E.fromstring(z.read('docProps/custom.xml')) if not e.get('name','').startswith('ZOTERO_PREF_')]
  Z.require(props(a)==props(b),'Unrelated custom properties changed')
  custom=E.fromstring(b.read('docProps/custom.xml'));chunks=sorted([(int(e.get('name').rsplit('_',1)[1]),''.join(e.itertext())) for e in custom if e.get('name','').startswith('ZOTERO_PREF_')])
  preferences=E.fromstring(''.join(s for _,s in chunks));style=preferences.find('style').get('id')
  return {'code_validation':'passed','word_refresh_validation':'not_run','citation_ids':sorted(c['citationID'] for c in cs),'citation_fields':len(cs),'citation_item_occurrences':sum(len(c['citationItems']) for c in cs),'distinct_items':len({i['uris'][0] for c in cs for i in c['citationItems']}),'bibliography_fields':1,'paragraphs':len(pa),'style':style,'visible_text_and_formatting_identical':True,'document_objects_preserved':True,'unrelated_parts_byte_identical':True,'unchanged_parts':unchanged,'plain_citations_outside_fields':0,'source_sha256':hashlib.sha256(Path(original).read_bytes()).hexdigest(),'output_sha256':hashlib.sha256(Path(output).read_bytes()).hexdigest()}

def main():
 p=argparse.ArgumentParser()
 for k in ['original','output','refmap','itemmeta']:p.add_argument('--'+k,required=True)
 p.add_argument('--report');a=p.parse_args()
 r=verify(a.original,a.output,{int(k):v for k,v in json.loads(Path(a.refmap).read_text()).items()},json.loads(Path(a.itemmeta).read_text()))
 print(json.dumps(r,ensure_ascii=False,indent=2))
 if a.report:
  with open(a.report,'x') as f:json.dump(r,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main()
