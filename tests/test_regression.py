"""Offline fixtures only. Never contact or modify a real Zotero library/Word."""
import copy,io,json,os,re,sys,tempfile,unittest,uuid,zipfile
from pathlib import Path
from unittest.mock import patch
from email.message import Message
from urllib.error import HTTPError
from urllib.request import HTTPHandler
from urllib.response import addinfourl
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import zcommon as Z,inject,resolve,verify,workflow,zotero_api as api

NS=Z.W[1:-1]
def paragraph(text):return '<w:p><w:r><w:t>'+__import__('html').escape(text)+'</w:t></w:r></w:p>'
def doc(body):return f'<w:document xmlns:w="{NS}"><w:body>{body}<w:sectPr/></w:body></w:document>'
def signature(p):return verify.style_signature(doc(p))

class Fixture(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.mapping={};self.meta={};self.evidence=[];self.csl=[]
  namespace=uuid.uuid4().hex[:12]
  for n in (1,2):
   key=uuid.uuid4().hex[:8].upper();uri=f'http://zotero.org/users/local/{namespace}/items/{key}'
   c={'id':uri,'type':'article-journal','title':f'Synthetic title {n}','author':[{'family':'Example','given':f'Author {n}'}],'DOI':f'10.0000/synthetic-{n}'}
   entry=f'Example A. Synthetic title {n}. Journal. 2000. doi:{c["DOI"]}'
   self.mapping[n]=key;self.meta[key]={'csl':c};self.csl.append(c)
   self.evidence.append({'number':n,'entry':entry,'status':'verified','source':'https://example.invalid/metadata','import_csl':{k:v for k,v in c.items() if k!='id'}})
  self.body=paragraph('Body [1] and [1,2].')
  self.refs=paragraph('References')+''.join(paragraph(str(r['number'])+'.'+r['entry']) for r in self.evidence)
  self.xml=doc(self.body+self.refs+paragraph('Appendix must remain'))
 def tearDown(self):self.tmp.cleanup()
 def package(self,name='input.docx',xml=None,extra=None,custom=None):
  path=self.root/name
  ct='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
  rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
  parts={'word/document.xml':xml or self.xml,'[Content_Types].xml':ct,'_rels/.rels':rels,'word/styles.xml':f'<w:styles xmlns:w="{NS}"/>','word/media/synthetic.bin':b'fixture-only-object'}
  if custom:parts['docProps/custom.xml']=custom
  parts.update(extra or {})
  with zipfile.ZipFile(path,'x') as z:
   for k,v in parts.items():z.writestr(k,v)
  return path
 def convert(self,source=None):
  source=source or self.package();out=self.root/'result.docx'
  inject.convert(source,out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver');return source,out

class SyntaxTests(Fixture):
 def test_supported_single_multi_spaces_adjacent_repeated(self):
  for token,count in [('[1]',1),('[1,2]',1),('[1, 2]',1),('[1] [2] [1]',3),('[1][2]',2)]:
   with self.subTest(token=token):
    p=paragraph(token);new,n=inject.inject_paragraph(p,self.mapping,self.meta)
    self.assertEqual(n,count);self.assertEqual(signature(p),signature(new));self.assertEqual(len(verify.citations(doc(new))),count)
 def test_split_runs_styles_entities_and_color(self):
  p='<w:p><w:pPr><w:jc w:val="both"/></w:pPr><w:r><w:rPr><w:color w:val="FF0000"/><w:highlight w:val="yellow"/></w:rPr><w:t>A &amp; B &lt; C [1</w:t></w:r><w:r><w:rPr><w:b/><w:i/></w:rPr><w:t>,2] end.</w:t></w:r></w:p>'
  out,n=inject.inject_paragraph(p,self.mapping,self.meta);self.assertEqual(n,1);self.assertEqual(signature(p),signature(out));self.assertNotIn('&amp;amp;',out)
 def test_rejected_syntax(self):
  for token in ['[1–2]','[1-2]','[1—2]','[1;2]','[1，2]','[1,]','[1,','[0]','[01]','[1000]','[1,1]','[999]']:
   with self.subTest(token=token),self.assertRaises(ValueError):inject.inject_paragraph(paragraph(token),self.mapping,self.meta)
 def test_rejected_contexts(self):
  for tag in ['hyperlink','sdt','ins','del','fldSimple']:
   with self.subTest(tag=tag),self.assertRaises(ValueError):inject.inject_paragraph(f'<w:p><w:{tag}><w:r><w:t>[1]</w:t></w:r></w:{tag}></w:p>',self.mapping,self.meta)
  p='<w:p><w:r><w:tab/><w:t>text [1]</w:t></w:r></w:p>'
  with self.assertRaises(ValueError):inject.inject_paragraph(p,self.mapping,self.meta)
 def test_reference_and_doi_forms(self):
  self.assertEqual(len(Z.reference_section(self.xml)[2]),2)
  self.assertEqual(Z.extract_doi('doi:10.0000/synthetic-1.'),'10.0000/synthetic-1')
  self.assertEqual(Z.extract_doi('https://doi.org/10.0000/synthetic-1'),'10.0000/synthetic-1')
  with self.assertRaises(ValueError):Z.extract_doi('10.0000/a 10.0000/b')
  bad=self.xml.replace('2.Example','1.Example')
  with self.assertRaises(ValueError):Z.reference_section(bad)
 def test_unicode_titles_not_erased(self):self.assertNotEqual(Z.fold('铁代谢研究'),Z.fold('神经研究'))

class ResolutionTests(Fixture):
 def test_unique_doi_then_full_title_and_authors(self):
  m,_,pending=resolve.resolve({r['number']:r['entry'] for r in self.evidence},self.evidence,self.csl)
  self.assertEqual(m,self.mapping);self.assertEqual(pending,[])
 def test_ambiguity_conflict_unverified_and_changed_evidence(self):
  for kind in ['duplicate','title','author','unverified','entry']:
   rows=copy.deepcopy(self.evidence);items=copy.deepcopy(self.csl)
   if kind=='duplicate':items.append(items[0])
   if kind=='title':items[0]['title']='Different work'
   if kind=='author':items[0]['author'][0]['family']='Different person'
   if kind=='unverified':rows[0]['status']='unverified'
   if kind=='entry':rows[0]['entry']+=' changed'
   with self.subTest(kind=kind):self.assertTrue(resolve.resolve({r['number']:r['entry'] for r in self.evidence},rows,items)[2])
 def test_evidence_doi_disagreement(self):
  rows=copy.deepcopy(self.evidence);rows[0]['import_csl']['DOI']='10.0000/wrong'
  with self.assertRaises(ValueError):resolve.resolve({1:rows[0]['entry']},rows,self.csl)
 def test_wrong_uri_and_group_namespace_collision(self):
  items=copy.deepcopy(self.csl);items[0]['id']='https://example.invalid/not-zotero'
  with self.assertRaises(ValueError):resolve.resolve({1:self.evidence[0]['entry']},self.evidence,items)
 def test_particle_and_literal_authors(self):
  self.assertEqual(resolve.authors([{'family':'van Example','given':'A'}]),resolve.authors([{'family':'Example','non-dropping-particle':'van','given':'A'}]))
  item=api.to_item({'type':'article-journal','title':'Synthetic consortium study','author':[{'literal':'Synthetic Consortium'}]})
  self.assertEqual(item['creators'][0]['name'],'Synthetic Consortium')

class PackageTests(Fixture):
 def test_roundtrip_preserves_source_styles_objects_and_appendix(self):
  source=self.package();before=source.read_bytes();_,out=self.convert(source)
  r=verify.verify(source,out,self.mapping,self.meta)
  self.assertEqual(r['citation_fields'],2);self.assertEqual(r['citation_item_occurrences'],3);self.assertEqual(r['word_refresh_validation'],'not_run');self.assertEqual(before,source.read_bytes());self.assertTrue(r['document_objects_preserved'])
 def test_preserve_table_and_notes_without_citations(self):
  table='<w:tbl><w:tr><w:tc>'+paragraph('Preserved cell')+'</w:tc></w:tr></w:tbl>'
  xml=self.xml.replace('<w:sectPr/>',table+'<w:sectPr/>')
  notes=f'<w:footnotes xmlns:w="{NS}"><w:footnote w:id="1">'+paragraph('A preserved note')+'</w:footnote></w:footnotes>'
  source=self.package(xml=xml,extra={'word/footnotes.xml':notes});_,out=self.convert(source)
  self.assertTrue(verify.verify(source,out,self.mapping,self.meta)['document_objects_preserved'])
  with zipfile.ZipFile(out) as z:self.assertEqual(z.read('word/footnotes.xml').decode(),notes)
 def test_reject_story_citations_and_existing_fields_without_output(self):
  for kind in ['header','footnotes','comments']:
   extra={f'word/{kind}.xml':f'<w:root xmlns:w="{NS}">'+paragraph('[1]')+'</w:root>'}
   source=self.package(name=kind+'.docx',extra=extra);out=self.root/(kind+'-out.docx')
   with self.subTest(kind=kind),self.assertRaises(ValueError):inject.convert(source,out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
   self.assertFalse(out.exists())
  source=self.package(name='existing.docx',xml=self.xml.replace('Body','ADDIN ZOTERO_ITEM Body'))
  with self.assertRaises(ValueError):self.convert(source)
 def test_no_overwrite_alias_and_existing(self):
  source=self.package()
  with self.assertRaises(ValueError):inject.convert(source,source,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
  _,out=self.convert(source);saved=out.read_bytes()
  with self.assertRaises(ValueError):inject.convert(source,out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
  self.assertEqual(saved,out.read_bytes())
 def test_custom_properties_and_stale_preferences(self):
  ns='http://schemas.openxmlformats.org/officeDocument/2006/custom-properties';vt='http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes'
  prop='<property fmtid="fixture" pid="7" name="Keep"><vt:lpwstr>untouched</vt:lpwstr></property>'
  old=f'<Properties xmlns="{ns}" xmlns:vt="{vt}">{prop}<property pid="8" name="ZOTERO_PREF_1"><vt:lpwstr>stale</vt:lpwstr></property></Properties>'
  new=inject.build_prefs('http://www.zotero.org/styles/vancouver',old);self.assertIn(prop,new);self.assertNotIn('>stale<',new)
 def test_namespace_nested_textbox_and_no_supported_citation(self):
  for xml in [self.xml.replace('w:','x:').replace('xmlns:w','xmlns:x'),self.xml.replace(self.body,'<w:p><w:r><w:p>'+paragraph('[1]')+'</w:p></w:r></w:p>'),self.xml.replace(self.body,paragraph('(Example, 2000)'))]:
   with self.subTest(xml=xml[:70]),self.assertRaises(ValueError):inject.transform(xml,self.mapping,self.meta)
 def test_tampered_result_is_detected(self):
  source,out=self.convert();bad=self.root/'tampered.docx'
  with zipfile.ZipFile(out) as z,zipfile.ZipFile(bad,'x') as d:
   for n in z.namelist():d.writestr(n,z.read(n).replace(b'Appendix',b'Changed') if n=='word/document.xml' else z.read(n))
  with self.assertRaises(ValueError):verify.verify(source,bad,self.mapping,self.meta)
 def test_workflow_stops_ambiguity_and_tracks_code_only(self):
  source=self.package();rows=copy.deepcopy(self.evidence);rows[0]['status']='unverified';out=self.root/'blocked.docx'
  with self.assertRaises(ValueError):workflow.run(source,out,rows,self.csl,'http://www.zotero.org/styles/vancouver',self.root/'blocked-work')
  self.assertFalse(out.exists());self.assertEqual(json.loads((self.root/'blocked-work/validation.json').read_text())['word_refresh_validation'],'not_run')
  result=workflow.run(source,self.root/'valid.docx',self.evidence,self.csl,'http://www.zotero.org/styles/vancouver',self.root/'valid-work')
  self.assertEqual(result['code_validation'],'passed');self.assertEqual(result['word_refresh_validation'],'not_run')
 def test_failed_verification_publishes_no_docx(self):
  source=self.package();out=self.root/'rejected.docx'
  with patch('verify.verify',side_effect=ValueError('synthetic validation failure')):
   with self.assertRaises(ValueError):inject.convert(source,out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
  self.assertFalse(out.exists());self.assertEqual(list(self.root.glob('.zotero-candidate-*')),[])

class ForwardReviewTests(Fixture):
 def test_paragraph_attributes_keep_root_namespaces(self):
  xml=self.xml.replace(f'xmlns:w="{NS}"',f'xmlns:w="{NS}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"').replace('<w:p>','<w:p w14:paraId="12345678">',1)
  source=self.package(xml=xml);_,out=self.convert(source)
  self.assertEqual(verify.verify(source,out,self.mapping,self.meta)['code_validation'],'passed')
 def test_drawingml_theme_preserved(self):
  theme='<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Synthetic theme"/>'
  source=self.package(extra={'word/theme/theme1.xml':theme});_,out=self.convert(source)
  with zipfile.ZipFile(out) as z:self.assertEqual(z.read('word/theme/theme1.xml').decode(),theme)
 def test_post_reference_cross_run_citation_rejected(self):
  tail='<w:p><w:r><w:t>Appendix [</w:t></w:r><w:r><w:t>1]</w:t></w:r></w:p>'
  source=self.package(xml=self.xml.replace(paragraph('Appendix must remain'),tail));out=self.root/'reject-tail.docx'
  with self.assertRaises(ValueError):inject.convert(source,out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
  self.assertFalse(out.exists())
  self.assertTrue(verify.fields(doc(tail))[1])
 def test_word_record_bound_to_same_conversion(self):
  source,out=self.convert();baseline=verify.verify(source,out,self.mapping,self.meta);validation=self.root/'validation.json';validation.write_text(json.dumps(baseline))
  record=self.root/'word-check.json'
  command=['workflow.py','record-word-check','--validation-json',str(validation),'--checked-docx',str(out),'--evidence','Synthetic human report for offline test only','--refresh','--edit','--reopen-edit','--bibliography-update','--out',str(record)]
  with patch.object(sys,'argv',command):workflow.main()
  self.assertEqual(json.loads(record.read_text())['word_refresh_validation'],'passed_user_reported')
  self.assertEqual(json.loads(validation.read_text())['word_refresh_validation'],'not_run')
  other_source=self.package(name='different.docx',xml=self.xml.replace('Body','Different manuscript body'))
  other_out=self.root/'different-out.docx';inject.convert(other_source,other_out,self.mapping,self.meta,'http://www.zotero.org/styles/vancouver')
  command[command.index('--checked-docx')+1]=str(other_out);command[-1]=str(self.root/'wrong-record.json')
  with patch.object(sys,'argv',command),self.assertRaises(ValueError):workflow.main()
  self.assertFalse((self.root/'wrong-record.json').exists())
 def test_zip_duplicate_and_traversal_parts_rejected(self):
  for name in ['../outside.xml','/absolute.xml']:
   source=self.package(name=__import__('uuid').uuid4().hex+'.docx',extra={name:'<unsafe/>'})
   with self.assertRaises(ValueError):Z.read_docx(source)

class APITests(Fixture):
 def test_localhost_only(self):
  for host in ['https://example.invalid/api/','http://user:pass@localhost:23119/api/','http://localhost:23119/not-api/']:
   with self.subTest(host=host),self.assertRaises(ValueError):api.Client(host,'user:0')
 def test_local_api_ignores_environment_proxy(self):
  def reply(request):
   self.assertEqual(request.host,'127.0.0.1:23119')
   self.assertFalse(request.has_proxy())
   response=addinfourl(io.BytesIO(b'{}'),Message(),request.full_url,200)
   response.msg='OK'
   return response
  proxy={'http_proxy':'http://example.invalid:8080','no_proxy':''}
  with patch.dict(os.environ,proxy,clear=True),patch.object(HTTPHandler,'http_open',side_effect=reply) as opened:
   client=api.Client('http://127.0.0.1:23119/api/','user:0')
   self.assertEqual(client.request('users/0/items')[0],{})
   opened.assert_called_once()

 def test_local_api_does_not_follow_redirects(self):
  for method in ('GET','POST','PATCH'):
   for status in (301,302,303,307,308):
    with self.subTest(method=method,status=status):
     headers=Message();headers['Location']='http://example.invalid/api/destination'
     url='http://127.0.0.1:23119/api/users/0/items'
     response=addinfourl(io.BytesIO(b''),headers,url,status)
     response.msg='Redirect'
     with patch.object(HTTPHandler,'http_open',return_value=response) as opened:
      client=api.Client('http://127.0.0.1:23119/api/','user:0')
      with self.assertRaises(HTTPError) as error:
       client.request('users/0/items',method,headers={'Zotero-API-Key':'synthetic-token'})
      self.assertEqual(error.exception.code,status)
      error.exception.close()
      opened.assert_called_once()

 def test_patch_accepts_bibliographic_strings_and_creator_shapes(self):
  api.validate_patch({'title':'Example','volume':'12','DOI':'','creators':[
   {'creatorType':'author','name':'Example Institute'},
   {'creatorType':'editor','firstName':'A','lastName':'Example'},
  ]})
  api.validate_patch({'creators':[]})

 def test_invalid_patch_stops_before_any_api_request(self):
  cases=[None,[],{},'title',{'tags':[]},{'unknown':'x'},{'deleted':True},
         {'title':None},{'volume':1},{'creators':'author'},
         {'creators':[{'creatorType':'author','name':1}]},
         {'creators':[{'creatorType':'author','name':'  '}]},
         {'creators':[{'creatorType':'','name':'Example'}]},
         {'creators':[{'creatorType':'author','firstName':'A'}]},
         {'creators':[{'creatorType':'author','name':'Example','extra':'x'}]}]
  patchfile=self.root/'patch.json'
  for index,plan in enumerate(cases):
   with self.subTest(plan=plan):
    patchfile.write_text(json.dumps(plan))
    command=['zotero_api.py','--library','user:0','patch','--item-key','TEST0001',
             '--patch-json',str(patchfile),'--report',str(self.root/f'report-{index}.json'),'--apply']
    with patch.object(api.Client,'request') as request,patch.object(sys,'argv',command):
     with self.assertRaises(ValueError):api.main()
     request.assert_not_called()

 def test_import_duplicate_conflict_and_dry_plan(self):
  snapshot={'csl':self.csl};self.assertEqual(api.plan_import(self.evidence,snapshot),[])
  self.assertEqual(len(api.plan_import(self.evidence,{'csl':[]})),2)
  with self.assertRaises(ValueError):api.plan_import(self.evidence,{'csl':self.csl+[self.csl[0]]})
 def test_denied_authorization_never_writes(self):
  client=api.Client('http://localhost:23119/api/','user:0');client.server='synthetic-server'
  with patch.object(client,'request',return_value=({'denied':True},{})) as req:
   with self.assertRaises(ValueError):client.write('users/0/items','POST',[])
   self.assertEqual(req.call_count,1)
 def test_write_requires_server_and_passes_version_without_retry(self):
  client=api.Client('http://localhost:23119/api/','group:123')
  with self.assertRaises(ValueError):client.write('groups/123/items','POST',[])
  client.server='synthetic-server';calls=[]
  def request(path,method='GET',data=None,headers=None,timeout=30):
   calls.append((path,method,copy.deepcopy(headers)))
   if path=='local/authorize':return {'key':'synthetic-ephemeral-token'},{}
   raise HTTPError('http://localhost/',412,'synthetic conflict',{},None)
  with patch.object(client,'request',side_effect=request):
   with self.assertRaises(HTTPError):client.write('groups/123/items/'+uuid.uuid4().hex[:8].upper(),'PATCH',{'title':'synthetic'},7)
  self.assertEqual(len(calls),2);self.assertEqual(calls[1][2]['If-Unmodified-Since-Version'],'7')

class APIJournalTests(Fixture):
 def test_unwritable_report_prevents_import_mutation(self):
  evidence=self.root/'evidence.json';evidence.write_text(json.dumps(self.evidence));report=self.root/'missing-parent/report.json'
  command=['zotero_api.py','--library','user:0','import','--verified-json',str(evidence),'--report',str(report),'--apply']
  with patch.object(api.Client,'export',return_value={'csl':[]}),patch.object(api.Client,'write') as write,patch.object(sys,'argv',command):
   with self.assertRaises(FileNotFoundError):api.main()
   self.assertEqual(write.call_count,0)
 def test_patch_readback_failure_keeps_reconciliation_journal(self):
  key=next(iter(self.mapping.values()));patchfile=self.root/'patch.json';patchfile.write_text(json.dumps({'title':'Changed synthetic title'}))
  before={'version':3,'data':{'title':'Original synthetic title','DOI':'10.0000/synthetic','version':3}}
  for failure in ['timeout','mismatch']:
   report=self.root/(failure+'.json');command=['zotero_api.py','--library','user:0','patch','--item-key',key,'--patch-json',str(patchfile),'--report',str(report),'--apply']
   calls=[(before,{})]
   if failure=='timeout':calls.append(TimeoutError('synthetic readback timeout'))
   else:calls.append((before,{}))
   with self.subTest(failure=failure),patch.object(api.Client,'request',side_effect=calls),patch.object(api.Client,'write',return_value=(None,{})) as write,patch.object(sys,'argv',command):
    with self.assertRaises((ValueError,TimeoutError)):api.main()
    self.assertEqual(write.call_count,1);record=json.loads(report.read_text());self.assertEqual(record['status'],'stopped_reconcile_before_retry');self.assertEqual(record['before'],before)
 def test_import_partial_success_is_journaled_without_retry(self):
  evidence=self.root/'evidence.json';evidence.write_text(json.dumps(self.evidence));report=self.root/'partial.json'
  command=['zotero_api.py','--library','user:0','import','--verified-json',str(evidence),'--report',str(report),'--apply']
  response={'successful':{'0':{}},'failed':{'1':{'code':400}}}
  with patch.object(api.Client,'export',return_value={'csl':[]}),patch.object(api.Client,'write',return_value=(response,{})) as write,patch.object(sys,'argv',command):
   with self.assertRaises(ValueError):api.main()
   self.assertEqual(write.call_count,1);record=json.loads(report.read_text());self.assertEqual(record['status'],'stopped_reconcile_before_retry');self.assertEqual(record['results'],[response])

if __name__=='__main__':unittest.main()
