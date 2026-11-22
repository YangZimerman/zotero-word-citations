"""Offline helpers for conservative, format-preserving DOCX conversion."""
import html,re,unicodedata,zipfile
from pathlib import PurePosixPath
from xml.etree import ElementTree as E
PARA_RE=re.compile(r'<w:p(?:\s[^>]*)?>.*?</w:p>|<w:p(?:\s[^>]*)?/>',re.S)
RUN_RE=re.compile(r'<w:r(?:\s[^>]*)?>.*?</w:r>|<w:r(?:\s[^>]*)?/>',re.S)
TEXT_RE=re.compile(r'(<w:t(?:\s[^>]*)?>)(.*?)(</w:t>)',re.S)
RPR_RE=re.compile(r'<w:rPr(?:\s[^>]*)?>.*?</w:rPr>',re.S)
INSTR_RE=re.compile(r'<w:instrText[^>]*>(.*?)</w:instrText>',re.S)
CITE_RE=re.compile(r'\[([1-9]\d{0,2}(?:\s*,\s*[1-9]\d{0,2})*)\]')
REF_RE=re.compile(r'^\s*([1-9]\d{0,2})[.)]\s*(.{10,})$')
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
URI_RE=re.compile(r'https?://zotero.org/(?:users/(?:local/)?[^/]+|groups/\d+)/items/[A-Z0-9]{8}')
def require(condition,message):
 if not condition:raise ValueError(message)
def fold(t):
 t=re.sub(r'<[^>]+>','',html.unescape(t or ''))
 return ''.join(c for c in unicodedata.normalize('NFKD',t).casefold() if c.isalnum())
def extract_doi(t):
 ms=re.findall(r'10\.\d{4,9}/[^\s<>]+',html.unescape(t or ''),re.I)
 ds={d.rstrip('.,;').lower() for d in ms}
 require(len(ds)<=1,'Multiple distinct DOIs in one reference need review')
 return next(iter(ds),None)
def validate_package(z):
 names=z.namelist()
 require(len(names)==len(set(names)),'Duplicate ZIP parts')
 for n in names:
  p=PurePosixPath(n)
  require(not p.is_absolute() and '..' not in p.parts and '\\' not in n,'Unsafe ZIP part name')
 require(z.testzip() is None,'Corrupt ZIP')
 for n in names:
  if n.endswith(('.xml','.rels')):
   raw=z.read(n);require(b'<!DOCTYPE' not in raw.upper(),'DOCTYPE not supported');E.fromstring(raw)
 require('word/document.xml' in names,'Missing document.xml')
def read_docx(path):
 with zipfile.ZipFile(path) as z:
  validate_package(z);return z.read('word/document.xml').decode('utf-8')
def paragraphs(xml):
 require(bool(re.search(r'xmlns:w=[\"\x27]http://schemas.openxmlformats.org/wordprocessingml/2006/main',xml)) or xml.startswith('<w:p'),'Requires standard w: namespace serialization')
 ps=PARA_RE.findall(xml)
 require(all(len(re.findall(r'<w:p(?:\s|>)',p))==1 for p in ps),'Nested text-box paragraphs unsupported')
 return ps
def para_text(p):return ''.join(html.unescape(m[1]) for m in TEXT_RE.findall(p))
def reference_section(xml):
 ps=paragraphs(xml);ts=list(map(para_text,ps));hs=[i for i,t in enumerate(ts) if t.strip().casefold() in ('references','reference','bibliography')]
 require(len(hs)==1,'Expected one References heading');h=hs[0];indices=[];refs={}
 for i in range(h+1,len(ps)):
  t=ts[i].strip()
  if not t:continue
  m=REF_RE.fullmatch(t)
  if not m:break
  n=int(m[1]);require(n not in refs,'Duplicate reference number')
  require(n==len(refs)+1,'References must be sequential from 1')
  refs[n]=m[2];indices.append(i)
 require(bool(refs),'No contiguous numbered References')
 return h,indices,refs
def references(path):return reference_section(read_docx(path))[2]
def supported_tokens(p):
 t=para_text(p)
 # Reject complete and unclosed digit-containing brackets, including ranges.
 for m in re.finditer(r'\[[^\[\]\r\n]*(?:\]|$)',t):
  if re.search(r'\d',m[0]):require(bool(CITE_RE.fullmatch(m[0])),'Unsupported bracket syntax: '+m[0])
 out=[]
 for m in CITE_RE.finditer(t):
  nums=[int(n) for n in m[1].split(',')]
  require(len(nums)==len(set(nums)),'Duplicate item within citation: '+m[0]);out.append((m.start(),m.end(),nums,m[0]))
 return out
