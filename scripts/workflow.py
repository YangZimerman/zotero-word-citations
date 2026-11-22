"""Audit, gated conversion and distinct user-reported Word verification states."""
import argparse,hashlib,json,tempfile,os
from pathlib import Path
from xml.etree import ElementTree as E
import zcommon as Z
from resolve import resolve
from inject import convert
from verify import verify

def save_new(path,value):
 with open(path,'x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def audit(docx):
 xml=Z.read_docx(docx);h,idx,refs=Z.reference_section(xml);tokens=[]
 for i,p in enumerate(Z.paragraphs(xml)[:h]):
  for s,e,nums,t in Z.supported_tokens(p):tokens.append({'paragraph':i,'text':t,'numbers':nums})
 missing=sorted({n for c in tokens for n in c['numbers']}-set(refs))
 return {'source_sha256':digest(docx),'references':[{'number':n,'entry':entry,'doi':Z.extract_doi(entry),'status':'unverified'} for n,entry in refs.items()],'citations':tokens,'unknown_numbers':missing,'existing_zotero_fields':('ZOTERO_ITEM' in xml or 'ZOTERO_BIBL' in xml)}
def run(source,output,evidence,snapshot,style,work):
 source=Path(source).resolve();output=Path(output).resolve();work=Path(work)
 Z.require(source!=output and not output.exists(),'Output must be new and distinct')
 Z.require(not work.exists(),'Use a new work directory for each run')
 work.mkdir(parents=True);baseline=digest(source)
 state={'code_validation':'not_run','word_refresh_validation':'not_run','input_sha256':baseline,'output':str(output)}
 try:
  inventory=audit(source);save_new(work/'audit.json',inventory)
  Z.require(not inventory['existing_zotero_fields'],'Existing fields require preservation/relinking workflow')
  Z.require(not inventory['unknown_numbers'],'Unknown reference numbers')
  csl=snapshot['csl'] if isinstance(snapshot,dict) else snapshot
  mapping,meta,pending=resolve(Z.references(source),evidence,csl)
  save_new(work/'refmap.json',mapping);save_new(work/'itemmeta.json',meta);save_new(work/'unresolved.json',pending)
  Z.require(not pending,'Unresolved/ambiguous references; no DOCX produced')
  Z.require(digest(source)==baseline,'Source changed during preparation')
  convert(source,output,mapping,meta,style)
  state.update(verify(source,output,mapping,meta))
  Z.require(digest(source)==baseline,'Source changed during conversion')
  state['input_sha256']=baseline
  save_new(work/'validation.json',state)
 except Exception as e:
  state.update(code_validation='failed',error=str(e));save_new(work/'validation.json',state);raise
 return state

def main():
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
 a=s.add_parser('audit');a.add_argument('--docx',required=True);a.add_argument('--out',required=True)
 c=s.add_parser('convert')
 for k in ['docx','out','verified-json','snapshot-json','style','work-dir']:c.add_argument('--'+k,required=True)
 w=s.add_parser('record-word-check')
 for k in ['validation-json','checked-docx','evidence','out']:w.add_argument('--'+k,required=True)
 for flag in ['refresh','edit','reopen-edit','bibliography-update']:w.add_argument('--'+flag,action='store_true',required=True)
 args=p.parse_args()
 if args.command=='audit':save_new(args.out,audit(args.docx))
 elif args.command=='convert':
  report=run(args.docx,args.out,json.loads(Path(args.verified_json).read_text()),json.loads(Path(args.snapshot_json).read_text()),args.style,args.work_dir);print(json.dumps(report,ensure_ascii=False,indent=2))
 else:
  baseline=json.loads(Path(args.validation_json).read_text());Z.require(baseline.get('code_validation')=='passed','Code validation must pass first')
  Z.require(bool(args.evidence.strip()),'User verification evidence required')
  with __import__('zipfile').ZipFile(args.checked_docx) as z:
   Z.validate_package(z);xml=z.read('word/document.xml').decode()
   from verify import fields
   fs,_=fields(xml);Z.require(any('ZOTERO_ITEM' in f['instr'] for f in fs) and any('ZOTERO_BIBL' in f['instr'] for f in fs),'Refreshed document lost live fields')
  from verify import citations
  original_ids=set(baseline.get('citation_ids',[]));checked_ids={c['citationID'] for c in citations(xml)}
  Z.require(bool(original_ids) and original_ids<=checked_ids,'Checked document is not bound to this conversion: original citation IDs missing; audit lineage manually')
  save_new(args.out,{'code_validation':'passed_on_pre_refresh_output','pre_refresh_validation':baseline,'word_refresh_validation':'passed_user_reported','checked_docx_sha256':digest(args.checked_docx),'evidence':args.evidence,'checks':{'refresh':True,'edit':True,'reopen_edit':True,'bibliography_update':True},'post_refresh_semantic_audit':'not_run'})
if __name__=='__main__':main()
