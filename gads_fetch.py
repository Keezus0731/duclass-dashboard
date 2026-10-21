# Google Ads API（サービスアカウント reporting-bot / MCC 522-489-6397 経由）でGAQLを投げる
import json,sys,urllib.request
from google.oauth2 import service_account
import google.auth.transport.requests as gr
SA='/Users/nvf/Desktop/GA4_Claude/credentials/service-account.json'
MCC='5224896397'
def search(cid,q,ver='v24',dev=None):
    c=service_account.Credentials.from_service_account_file(SA,scopes=['https://www.googleapis.com/auth/adwords'])
    c.refresh(gr.Request())
    h={'Authorization':'Bearer '+c.token,'login-customer-id':MCC,'Content-Type':'application/json'}
    if dev: h['developer-token']=dev
    out=[];tok=None
    while True:
        body={'query':q}
        if tok: body['pageToken']=tok
        r=urllib.request.Request(f'https://googleads.googleapis.com/{ver}/customers/{cid}/googleAds:search',data=json.dumps(body).encode(),headers=h)
        d=json.load(urllib.request.urlopen(r))
        out+=d.get('results',[]);tok=d.get('nextPageToken')
        if not tok: return out
if __name__=='__main__':
    print(json.dumps(search(sys.argv[1],sys.argv[2]),ensure_ascii=False)[:3000])
