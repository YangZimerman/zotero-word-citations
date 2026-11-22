"""Zotero local API export/import/patch. Stdlib only; no credentials persisted.
All writes require --apply and Zotero's own authorization; never retry mutations.
"""
import argparse,copy,json,re,urllib.request,urllib.parse,uuid,os
from pathlib import Path
import zcommon as Z
from resolve import same_work

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self, req, fp, code, msg, headers, newurl):
  return None


class Client:
 def __init__(self,base,library):
  u=urllib.parse.urlsplit(base)
  Z.require(u.scheme=='http' and u.hostname in ('127.0.0.1','localhost','::1') and not u.username and not u.query and not u.fragment,'Local API must use a loopback HTTP URL')
  Z.require(u.path.rstrip('/')=='/api','Local API path must be /api/')
  kind,ident=library.split(':',1);Z.require(kind in ('user','group') and ident.isdigit(),'Library must be user:<id> or group:<id>')
  self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
  self.base=base.rstrip('/')+'/';self.prefix=('users/' if kind=='user' else 'groups/')+ident;self.server=None
 def request(self,path,method='GET',data=None,headers=None,timeout=30):
  Z.require(not urllib.parse.urlsplit(path).scheme and not path.startswith('/') and '..' not in path.split('/'),'Only API-relative paths allowed')
  h={'Zotero-API-Version':'3','User-Agent':'ZoteroWordCitations/1.0'}
  if self.server:h['Zotero-Server-ID']=self.server
  if data is not None:h['Content-Type']='application/json'
  h.update(headers or {})
  req=urllib.request.Request(self.base+path,data=json.dumps(data).encode() if data is not None else None,headers=h,method=method)
  with self.opener.open(req,timeout=timeout) as f:
   server=f.headers.get('Zotero-Server-ID')
   if self.server:Z.require(server==self.server,'Server ID changed; stop and discard cached versions')
   else:self.server=server
   raw=f.read();return json.loads(raw) if raw else None,dict(f.headers)
 def export(self):
  # Explicit bounded pagination works on pre-10 read APIs too.
  items=[];csl=[];offset=0
  while True:
   page,_=self.request(f'{self.prefix}/items/top?format=json&limit=100&start={offset}')
   Z.require(isinstance(page,list),'Unexpected items response')
   if not page:break
   for item in page:
    if item.get('data',{}).get('itemType') in ('attachment','note','annotation'):continue
    key=item['key'];Z.require(bool(re.fullmatch('[A-Z0-9]{8}',key)),'Invalid API item key')
    converted,_=self.request(f'{self.prefix}/items/{key}?format=csljson')
    if isinstance(converted,list):Z.require(len(converted)==1,'Expected one CSL item');converted=converted[0]
    Z.require(bool(Z.URI_RE.fullmatch(converted.get('id',''))),'API must supply real item URI')
    items.append(item);csl.append(converted)
   offset+=len(page)
  Z.require(len({i['id'] for i in csl})==len(csl),'Duplicate API export items')
  return {'server_id':self.server,'library':self.prefix,'items':items,'csl':csl}
 def write(self,path,method,data,version=None):
  Z.require(bool(self.server),'Read current object/server before authorization')
  print('Zotero will request write authorization. Choose Allow for this operation; no token will be saved.',flush=True)
  auth,_=self.request('local/authorize','POST',{'appName':'Zotero Word Citations'},timeout=180)
  Z.require(bool(auth and auth.get('key')),'Authorization denied; no mutation attempted')
  headers={'Zotero-API-Key':auth['key']}
  if version is not None:headers['If-Unmodified-Since-Version']=str(version)
  else:headers['Zotero-Write-Token']=uuid.uuid4().hex
  try:return self.request(path,method,data,headers)
  finally:auth.clear();headers.clear()

def to_item(c):
 types={'article-journal':'journalArticle','chapter':'bookSection','webpage':'webpage'}
 Z.require(c.get('type') in types,'Import supports verified journal articles, book chapters and webpages only')
 Z.require(bool(c.get('title')) and '<' not in c['title'] and bool(c.get('author')),'Plain verified title and authors required')
 data={'itemType':types[c['type']],'title':c['title'],'creators':[],'tags':[]}
 for a in c['author']:
  if a.get('literal'):creator={'creatorType':'author','name':a['literal']}
  else:
   Z.require(bool(a.get('family')),'Empty author not allowed')
   creator={'creatorType':'author','firstName':a.get('given',''),'lastName':' '.join(x for x in [a.get('non-dropping-particle'),a['family']] if x)}
  data['creators'].append(creator)
 pairs={'DOI':'DOI','URL':'url','page':'pages','volume':'volume','issue':'issue','publisher':'publisher','container-title-short':'journalAbbreviation'}
 pairs['container-title']={'journalArticle':'publicationTitle','bookSection':'bookTitle','webpage':'websiteTitle'}[data['itemType']]
 for source,target in pairs.items():
  if c.get(source):data[target]=str(c[source])
 # Book sections/webpages have no native DOI/volume/issue fields: use API Extra.
 extras=[]
 for key in ('DOI','volume','issue','journalAbbreviation'):
  if key in data and data['itemType']!='journalArticle':extras.append(f'{key}: {data.pop(key)}')
 if extras:data['extra']='\n'.join(extras)
 for field,target in [('issued','date'),('accessed','accessDate')]:
  parts=c.get(field,{}).get('date-parts',[[]])[0]
  if parts:data[target]='-'.join(str(int(v)).zfill(4 if i==0 else 2) for i,v in enumerate(parts))
 return data

def plan_import(records,snapshot):
 planned=[];pending=[];identities=set()
 for r in records:
  Z.require(r.get('status')=='verified' and bool(r.get('source')) and bool(r.get('entry')),'Every import needs independently verified source and original entry')
  c=r['import_csl'];doi=c.get('DOI','').lower();url=c.get('URL','').rstrip('/')
  Z.require(bool(doi or url),'No DOI/verified official URL')
  if Z.extract_doi(r['entry']):Z.require(Z.extract_doi(r['entry'])==doi,'Evidence DOI differs from original')
  ident=('doi',doi) if doi else ('url',url)
  Z.require(ident not in identities,'Duplicate identity in import plan');identities.add(ident)
  candidates=[x for x in snapshot['csl'] if (x.get('DOI','').lower()==doi if doi else x.get('URL','').rstrip('/')==url)]
  if len(candidates)>1 or (candidates and not same_work(c,candidates[0])):pending.append({'number':r['number'],'reason':'Ambiguous existing item or metadata conflict'});continue
  if not candidates:planned.append({'reference':r['number'],'item':to_item(c)})
 Z.require(not pending,'Ambiguous import candidates: '+json.dumps(pending,ensure_ascii=False))
 return planned

PATCH_TEXT_FIELDS = {
 'title', 'shortTitle', 'abstractNote', 'publicationTitle', 'journalAbbreviation',
 'bookTitle', 'websiteTitle', 'websiteType', 'series', 'seriesTitle', 'seriesNumber',
 'volume', 'issue', 'edition', 'pages', 'publisher', 'place', 'date', 'accessDate',
 'DOI', 'ISBN', 'ISSN', 'url', 'language', 'rights', 'extra',
}
PATCH_CREATOR_FIELDS = ({'creatorType', 'name'}, {'creatorType', 'firstName', 'lastName'})


def validate_patch(plan):
 Z.require(isinstance(plan,dict) and bool(plan),'Patch must be a non-empty JSON object')
 for field,value in plan.items():
  Z.require(field in PATCH_TEXT_FIELDS or field=='creators','Unsupported bibliographic patch field: '+field)
  if field!='creators':
   Z.require(isinstance(value,str),'Patch field must be a string: '+field)
   continue
  Z.require(isinstance(value,list),'Patch creators must be an array')
  for creator in value:
   Z.require(isinstance(creator,dict) and set(creator) in PATCH_CREATOR_FIELDS,
             'Each creator needs creatorType and either name or firstName/lastName')
   Z.require(all(isinstance(v,str) for v in creator.values()),'Creator fields must be strings')
   Z.require(bool(creator['creatorType'].strip()),'creatorType must be non-empty')
   name=creator.get('name') if 'name' in creator else creator['firstName']+' '+creator['lastName']
   Z.require(bool(name.strip()),'Creator name must be non-empty')


def save_new(path,value):
 with open(path,'x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

class Journal:
 """Reserve a new, writable journal before any mutation; retain the open handle."""
 def __init__(self,path):
  self.file=open(path,'x+',encoding='utf-8');self.store({'status':'preparing'})
 def store(self,value):
  self.file.seek(0);json.dump(value,self.file,ensure_ascii=False,indent=2);self.file.truncate();self.file.flush();os.fsync(self.file.fileno())
 def close(self):self.file.close()

def main():
 p=argparse.ArgumentParser();p.add_argument('--base-url',default='http://127.0.0.1:23119/api/');p.add_argument('--library',required=True)
 sub=p.add_subparsers(dest='command',required=True)
 e=sub.add_parser('export');e.add_argument('--out',required=True)
 i=sub.add_parser('import');i.add_argument('--verified-json',required=True);i.add_argument('--report',required=True);i.add_argument('--apply',action='store_true')
 u=sub.add_parser('patch');u.add_argument('--item-key',required=True);u.add_argument('--patch-json',required=True);u.add_argument('--report',required=True);u.add_argument('--apply',action='store_true')
 a=p.parse_args();client=Client(a.base_url,a.library)
 if a.command=='export':save_new(a.out,client.export());return
 journal=Journal(a.report)  # fail before any API mutation if destination is unwritable
 results=[];plan=None;before=None
 try:
  if a.command=='import':
   records=json.loads(Path(a.verified_json).read_text());before=client.export();plan=plan_import(records,before)
   journal.store({'status':'ready_to_apply' if a.apply else 'dry_run','plan':plan,'before':before})
   if not a.apply:return
   for offset in range(0,len(plan),50):
    batch=plan[offset:offset+50]
    journal.store({'status':'write_in_flight_reconcile_if_interrupted','plan':plan,'results':results,'batch_offset':offset})
    response,_=client.write(client.prefix+'/items','POST',[r['item'] for r in batch]);results.append(response)
    journal.store({'status':'checking_write_result','plan':plan,'results':results})
    Z.require(not response.get('failed') and len(response.get('successful',{}))+len(response.get('unchanged',{}))==len(batch),'Partial/failed import; stop, export and reconcile, never blind retry')
   after=client.export();remaining=plan_import(records,after);Z.require(not remaining,'Imported metadata failed readback')
   journal.store({'status':'readback_verified','created':len(plan),'results':results,'snapshot':after})
  else:
   Z.require(bool(re.fullmatch('[A-Z0-9]{8}',a.item_key)),'Invalid item key')
   plan=json.loads(Path(a.patch_json).read_text());validate_patch(plan)
   before,_=client.request(client.prefix+'/items/'+a.item_key)
   journal.store({'status':'ready_to_apply' if a.apply else 'dry_run','before':before,'patch':plan})
   if not a.apply:return
   journal.store({'status':'write_in_flight_reconcile_if_interrupted','before':before,'patch':plan})
   client.write(client.prefix+'/items/'+a.item_key,'PATCH',plan,before['version'])
   after,_=client.request(client.prefix+'/items/'+a.item_key)
   for k,v in plan.items():Z.require(after['data'].get(k)==v,'Patch readback mismatch')
   for k,v in before['data'].items():
    if k not in set(plan)|{'version','dateModified'}:Z.require(after['data'].get(k)==v,'Unrelated field changed')
   journal.store({'status':'readback_verified','before':before,'after':after})
 except Exception as error:
  journal.store({'status':'stopped_reconcile_before_retry','results':results,'plan':plan,'before':before,'error':str(error)});raise
 finally:journal.close()
if __name__=='__main__':main()
