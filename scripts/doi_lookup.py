"""Fetch the exact printed DOI from Crossref. This is evidence, NOT a verdict."""
import argparse,json,urllib.parse,urllib.request
import zcommon as Z

def lookup(doi):
 Z.require(Z.extract_doi(doi)==doi.lower().rstrip('.,;'),'Supply only the exact original DOI')
 url='https://api.crossref.org/works/'+urllib.parse.quote(doi,safe='')
 request=urllib.request.Request(url,headers={'User-Agent':'ZoteroWordCitations/1.0','Accept':'application/json'})
 with urllib.request.urlopen(request,timeout=30) as response:data=json.load(response)['message']
 return {'requested_doi':doi,'source':url,'returned_doi':data.get('DOI'),'doi_equal':doi.lower()==data.get('DOI','').lower(),'verification_status':'unreviewed','message':data}
def main():
 p=argparse.ArgumentParser();p.add_argument('--doi',required=True);p.add_argument('--out',required=True);a=p.parse_args()
 result=lookup(a.doi)
 with open(a.out,'x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main()
