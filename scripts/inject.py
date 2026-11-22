"""Offline field wrapping, preserving original visible runs and bibliography results.
Reject unsupported syntax and contexts. Never overwrite any existing output.
"""
import argparse,html,json,pathlib,re,uuid,zipfile,tempfile,os
from xml.etree import ElementTree as E
from xml.sax.saxutils import escape,quoteattr
import zcommon as Z
SCHEMA='https://github.com/citation-style-language/schema/raw/master/csl-citation.json'
BIBL_INSTR=' ADDIN ZOTERO_BIBL {"uncited":[],"omitted":[],"custom":[]} CSL_BIBLIOGRAPHY '
END='<w:r><w:fldChar w:fldCharType="end"/></w:r>'
def start(instr):return '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve">'+escape(instr)+'</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
def citation(nums,mapping,meta,note=0):
 items=[]
 for n in nums:
  if n not in mapping:raise ValueError(f'Unresolved citation [{n}]')
  key=mapping[n];c=meta[key]['csl'];uri=c['id']
  if not Z.URI_RE.fullmatch(uri) or uri.rsplit('/',1)[-1]!=key:raise ValueError('Key/URI mismatch')
  items.append({'id':uri,'uris':[uri],'itemData':c})
 data={'citationID':uuid.uuid4().hex[:12],'properties':{'noteIndex':note},'citationItems':items,'schema':SCHEMA}
 return start(' ADDIN ZOTERO_ITEM CSL_CITATION '+json.dumps(data,ensure_ascii=False,separators=(',',':'))+' ')
def inject_paragraph(p,mapping,meta,note=0):
 toks=Z.supported_tokens(p)
 if not toks:return p,0
 if re.search(r'<w:(?:hyperlink|sdt|ins|del|fldChar|instrText|fldSimple)\b',p):raise ValueError('Citation intersects hyperlink/control/revision/existing field')
 runs=[];pos=0
 for m in Z.RUN_RE.finditer(p):
  run=m[0];texts=list(Z.TEXT_RE.finditer(run))
  if not texts:continue
  if len(texts)!=1:raise ValueError('Multiple text nodes per run require explicit handling')
  tm=texts[0];txt=html.unescape(tm[2]);runs.append((m,run,tm,txt,pos));pos+=len(txt)
 if ''.join(r[3] for r in runs)!=Z.para_text(p):raise ValueError('Unsupported text container')
 edits=[]
 for m,run,tm,txt,rs in runs:
  events={}
  for s,e,nums,token in toks:
   if rs<=s<rs+len(txt):events.setdefault(s-rs,[]).append(citation(nums,mapping,meta,note))
   if rs<e<=rs+len(txt):events.setdefault(e-rs,[]).insert(0,END)
  if not events:continue
  boundaries=sorted({0,len(txt),*events})
  if any(0<b<len(txt) for b in events):
   inner=re.sub(r'^<w:r(?:\s[^>]*)?>|</w:r>$','',run)
   if Z.RPR_RE.sub('',Z.TEXT_RE.sub('',inner)).strip():raise ValueError('Citation boundary splits a run with non-text children')
  pieces=[]
  for j,b in enumerate(boundaries):
   pieces.extend(events.get(b,[]))
   if j+1<len(boundaries) and boundaries[j+1]>b:
    e=boundaries[j+1]
    if b==0 and e==len(txt):pieces.append(run)
    else:
     opening=tm[1]
     if 'xml:space=' not in opening:opening=opening[:-1]+' xml:space="preserve">'
     pieces.append(run[:tm.start()]+opening+escape(txt[b:e])+tm[3]+run[tm.end():])
  edits.append((m.start(),m.end(),''.join(pieces)))
 for s,e,value in reversed(edits):p=p[:s]+value+p[e:]
 return p,len(toks)
def build_prefs(style,existing=None):
 ns='http://schemas.openxmlformats.org/officeDocument/2006/custom-properties';vt='http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes'
 data=f'<data data-version="3" zotero-version="6.0"><session id="{uuid.uuid4().hex[:12]}"/><style id={quoteattr(style)} hasBibliography="1" bibliographyStyleHasBeenSet="1"/><prefs><pref name="fieldType" value="Field"/><pref name="automaticJournalAbbreviations" value="true"/></prefs></data>'
 existing=existing or f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="{ns}" xmlns:vt="{vt}"></Properties>'
 root=E.fromstring(existing);pids=[]
 if root.tag!='{'+ns+'}Properties':raise ValueError('Unexpected property namespace')
 for c in root:
  if c.get('name','').startswith('ZOTERO_PREF_'):continue
  pids.append(int(c.get('pid','1')))
 # convert() already rejects existing live Zotero fields. Replace only stale
 # Zotero preference chunks to apply the explicitly chosen citation style.
 def keep_property(m):
  name=re.search(r'\bname="([^"]*)"',m[0])
  return '' if name and name[1].startswith('ZOTERO_PREF_') else m[0]
 existing=re.sub(r'<(?:\w+:)?property\b[^>]*>.*?</(?:\w+:)?property>|<(?:\w+:)?property\b[^>]*/>',keep_property,existing,flags=re.S)
 closing=re.search(r'</((?:\w+:)?Properties)>\s*$',existing)
 if not closing:
  if not existing.rstrip().endswith('/>'):raise ValueError('Unsupported custom property serialization')
  tag=re.search(r'<((?:\w+:)?Properties)\b',existing)[1]
  existing=re.sub(r'/>(\s*)$',f'></{tag}>',existing);closing=re.search(r'</((?:\w+:)?Properties)>\s*$',existing)
 chunks=[data[i:i+255] for i in range(0,len(data),255)];pid=max([1]+pids)+1
 props=''.join(f'<property xmlns="{ns}" fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{pid+i}" name="ZOTERO_PREF_{i+1}"><vt:lpwstr xmlns:vt="{vt}">{escape(c)}</vt:lpwstr></property>' for i,c in enumerate(chunks))
 return existing[:closing.start()]+props+existing[closing.start():]
def transform(doc,mapping,meta):
 if 'ZOTERO_ITEM' in doc or 'ZOTERO_BIBL' in doc:raise ValueError('Existing Zotero fields require preservation workflow')
 h,indices,refs=Z.reference_section(doc)
 for p in Z.paragraphs(doc)[h+1:]:
  if re.search(r'<w:(?:hyperlink|sdt|ins|del|fldChar|instrText|fldSimple)\b',p) and Z.REF_RE.fullmatch(Z.para_text(p).strip()):raise ValueError('Complex reference-list paragraph unsupported')
 if set(refs)!=set(mapping):raise ValueError('Reference list and mapping must have identical complete numbering')
 ps=list(Z.PARA_RE.finditer(doc));edits=[];total=0
 for p in Z.paragraphs(doc)[indices[-1]+1:]:
  Z.require(not Z.supported_tokens(p),'Citations after References require separate handling')
 for m in ps[:h]:
  p,n=inject_paragraph(m[0],mapping,meta)
  if n:edits.append((m.start(),m.end(),p));total+=n
 for idx in sorted({indices[0],indices[-1]}):
  m=ps[idx];p=m[0]
  if idx==indices[0]:
   opening=re.match(r'<w:p(?:\s[^>]*)?>',p);at=opening.end()
   pr=re.match(r'<w:pPr(?:\s[^>]*)?>.*?</w:pPr>|<w:pPr\s*/>',p[at:],re.S)
   if pr:at+=pr.end()
   p=p[:at]+start(BIBL_INSTR)+p[at:]
  if idx==indices[-1]:p=p[:-6]+END+p[-6:]
  edits.append((m.start(),m.end(),p))
 for s,e,p in sorted(edits,reverse=True):doc=doc[:s]+p+doc[e:]
 Z.require(total>0,'No supported body citations found; author-date/unbracketed citations require another workflow')
 E.fromstring(doc);return doc,total

def convert(source,output,mapping,meta,style):
 source=pathlib.Path(source);output=pathlib.Path(output)
 if source.resolve()==output.resolve() or output.exists():raise ValueError('Output must be a new path')
 with zipfile.ZipFile(source) as z:
  Z.validate_package(z)
  Z.require(source.suffix.lower()=='.docx' and output.suffix.lower()=='.docx','Use DOCX input and output')
  Z.require(bool(re.fullmatch(r'https?://www.zotero.org/styles/[a-z0-9-]+',style)),'Explicit valid Zotero style URL required')
  for name in z.namelist():
   if name.startswith('word/') and name.endswith('.xml') and name!='word/document.xml':
    other=z.read(name).decode()
    Z.require('ZOTERO_ITEM' not in other and 'ZOTERO_BIBL' not in other,'Existing live fields in another story')
    if list(E.fromstring(other).iter(Z.W+'p')):
     for p in Z.paragraphs(other):
      Z.require(not Z.supported_tokens(p),'Citations outside main document require separate handling')
  doc,total=transform(z.read('word/document.xml').decode(),mapping,meta);changes={'word/document.xml':doc.encode()}
  old=z.read('docProps/custom.xml').decode() if 'docProps/custom.xml' in z.namelist() else None
  changes['docProps/custom.xml']=build_prefs(style,old).encode()
  ct=z.read('[Content_Types].xml').decode();rels=z.read('_rels/.rels').decode()
  if 'custom-properties' not in ct:
   Z.require('</Types>' in ct,'Unsupported content-types namespace prefix');ct=ct.replace('</Types>','<Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/></Types>')
  if 'custom-properties' not in rels:
   Z.require('</Relationships>' in rels,'Unsupported package relationship namespace prefix');rels=rels.replace('</Relationships>',f'<Relationship Id="rIdZotero{uuid.uuid4().hex[:10]}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" Target="docProps/custom.xml"/></Relationships>')
  changes['[Content_Types].xml']=ct.encode();changes['_rels/.rels']=rels.encode()
  for value in changes.values():E.fromstring(value)
  output.parent.mkdir(parents=True,exist_ok=True)
  fd,tmp=tempfile.mkstemp(prefix='.zotero-candidate-',suffix='.docx',dir=output.parent);os.close(fd)
  try:
   with zipfile.ZipFile(tmp,'w') as out:
    out.comment=z.comment
    for info in z.infolist():out.writestr(info,changes.pop(info.filename,z.read(info.filename)))
    for name,value in changes.items():out.writestr(name,value,compress_type=zipfile.ZIP_DEFLATED)
   from verify import verify
   verify(source,tmp,mapping,meta)
   os.link(tmp,output)  # atomic publication, fails if any output already exists
  finally:
   pathlib.Path(tmp).unlink(missing_ok=True)
 return total

def main():
 p=argparse.ArgumentParser()
 for key in ['docx','out','refmap','itemmeta','style']:p.add_argument('--'+key,required=True)
 a=p.parse_args();n=convert(a.docx,a.out,{int(k):v for k,v in json.loads(pathlib.Path(a.refmap).read_text()).items()},json.loads(pathlib.Path(a.itemmeta).read_text()),a.style)
 print(f'Inserted {n} citations and 1 bibliography; original visible text and formatting retained until Refresh.')
if __name__=='__main__':main()
