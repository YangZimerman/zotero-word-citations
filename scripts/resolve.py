"""Resolve only independently verified references against exported Zotero CSL."""
import argparse,json,pathlib,re
import zcommon as Z
def authors(a):return [(Z.fold(' '.join([x.get('non-dropping-particle',''),x.get('family',x.get('literal',''))])),Z.fold(x.get('given',''))) for x in a]
def same_work(e,a):
 return Z.fold(e.get('title'))==Z.fold(a.get('title')) and authors(e.get('author',[]))==authors(a.get('author',[])) and (e['DOI'].lower()==a.get('DOI','').lower() if e.get('DOI') else e.get('URL','').rstrip('/')==a.get('URL','').rstrip('/'))
def resolve(refs,verified,csl):
 evidence={r['number']:r for r in verified};mapping={};meta={};pending=[]
 Z.require(len(evidence)==len(verified),'Duplicate evidence reference number')
 for n,entry in refs.items():
  v=evidence.get(n)
  if not v or v.get('status')!='verified' or v['entry']!=entry:
   pending.append({'number':n,'reason':'Missing evidence or changed text'});continue
  expected=v['import_csl']
  Z.require(bool(Z.fold(expected.get('title'))) and bool(expected.get('author')),'Verified title/authors required')
  Z.require(bool(expected.get('DOI') or expected.get('URL')),'DOI or verified official URL required')
  if Z.extract_doi(entry):Z.require(Z.extract_doi(entry)==expected.get('DOI','').lower(),'Evidence DOI differs from manuscript; review before proceeding')
  candidates=[c for c in csl if (expected['DOI'].lower()==c.get('DOI','').lower() if expected.get('DOI') else expected.get('URL','').rstrip('/')==c.get('URL','').rstrip('/'))]
  if len(candidates)!=1 or not same_work(expected,candidates[0]):
   pending.append({'number':n,'reason':'Non-unique DOI/URL or title/author conflict','candidates':[c['id'] for c in candidates]});continue
  c=candidates[0];uri=c['id']
  if not Z.URI_RE.fullmatch(uri):raise ValueError('Invalid real Zotero URI')
  key=uri.rsplit('/',1)[-1]
  if key in meta and meta[key]['csl']['id']!=uri:raise ValueError('Key collision between libraries')
  mapping[n]=key;meta[key]={'csl':c}
 return mapping,meta,pending
def main():
 p=argparse.ArgumentParser()
 for key in ['docx','verified-json','csl-json','out-dir']:p.add_argument('--'+key,required=True)
 a=p.parse_args();out=pathlib.Path(a.out_dir);out.mkdir(parents=True,exist_ok=True)
 mapping,meta,pending=resolve(Z.references(a.docx),json.loads(pathlib.Path(a.verified_json).read_text()),json.loads(pathlib.Path(a.csl_json).read_text()))
 for name,value in [('refmap.json',mapping),('itemmeta.json',meta),('unresolved.json',pending)]: (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2))
 (out/'citation-map.md').write_text('# 原编号与 Zotero 条目映射\n\n| 原编号 | Item key | 真实 URI |\n|---|---|---|\n'+'\n'.join(f'| {n} | {k} | {meta[k]["csl"]["id"]} |' for n,k in mapping.items()))
 print(f'Uniquely resolved {len(mapping)}; unresolved {len(pending)}')
 if pending:raise SystemExit(2)
if __name__=='__main__':main()
