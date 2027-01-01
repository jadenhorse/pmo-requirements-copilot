"""Optional, explicit, read-only import adapters. No connection occurs on import.

Use only on a user-authorized workspace and document allowlist; local exports
are the default. Real credentials and provider responses have not been tested.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .sources import _workspace

_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')
LIMIT = 512 * 1024

class ConnectorError(RuntimeError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ConnectorError('redirect refused; credential never forwarded')


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value) or value.startswith('-'):
        raise ValueError('explicit stable document ID required')
    return value


def _body(result):
    if not isinstance(result, str) or not result.strip() or len(result.encode('utf-8')) > LIMIT:
        raise ConnectorError('empty, invalid, or oversized content')
    return result


def _record(provider, workspace, doc_id, title, text, version):
    return {'workspace': _workspace(workspace), 'provider': provider, 'documents': [
        {'id':_id(doc_id),'title':_body(title),'text':_body(text),'locator':f'{provider}://document/{doc_id}',
         'version':str(version or 'revision-unavailable')}]}


def _feishu_get(url, token):
    # Exact fixed provider domain, only GET; redirects disabled to protect bearer.
    if not url.startswith('https://open.feishu.cn/open-apis/docx/v1/documents/'):
        raise ConnectorError('unexpected host or endpoint')
    try:
        req=Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/json'},method='GET')
        with build_opener(NoRedirect()).open(req,timeout=12) as response:
            data=response.read(LIMIT+1)
        if len(data)>LIMIT: raise ConnectorError('response too large')
        return json.loads(data.decode('utf-8'))
    except Exception as e:
        # Never surface provider error bodies or headers containing secrets.
        raise ConnectorError('Feishu read failed; verify document access, token and scope') from None


def fetch_feishu_doc(workspace, doc_id, title, access_token, *, allowlisted_ids, transport=None):
    """Read raw text of one previously resolved docx ID, not an arbitrary URL.
    Wiki nodes must first be resolved to an authorized docx obj_token.
    """
    _workspace(workspace); doc_id=_id(doc_id)
    if doc_id not in allowlisted_ids: raise ConnectorError('document not allowlisted')
    if not access_token or not isinstance(access_token,str) or any(x in access_token for x in '\r\n'):
        raise ConnectorError('valid Feishu token required via protected environment')
    getter=transport or _feishu_get
    base=f'https://open.feishu.cn/open-apis/docx/v1/documents/{doc_id}'
    obj=getter(base+'/raw_content',access_token)
    if not isinstance(obj,dict) or obj.get('code') != 0 or not isinstance(obj.get('data'),dict):
        raise ConnectorError('provider denied or returned unexpected response')
    data=obj['data']
    return _record('feishu',workspace,doc_id,title,data.get('content'),data.get('document_revision_id'))


def _dws_run(args):
    if args[:3] != ['dws','doc','+fetch']: raise ConnectorError('read-only command required')
    try:
        result=subprocess.run(args, capture_output=True, text=True, check=True, timeout=25)
        if len(result.stdout.encode('utf-8'))>LIMIT: raise ConnectorError('response too large')
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ConnectorError('DingTalk read failed; check authenticated dws CLI and doc access') from None


def fetch_dingtalk_doc(workspace, doc_id, title, *, allowlisted_ids, runner=None):
    """Use the vendor's documented +fetch read route with an already-authorized CLI.
    Expected normalized text response must be explicit; fail closed on schema changes.
    No auth/setup/update commands are run.
    """
    _workspace(workspace); doc_id=_id(doc_id)
    if doc_id not in allowlisted_ids: raise ConnectorError('document not allowlisted')
    obj=(runner or _dws_run)(['dws','doc','+fetch','--node',doc_id,'--format','json'])
    if not isinstance(obj,dict) or obj.get('success') is False or obj.get('error') or obj.get('code') not in (None,0):
        raise ConnectorError('provider denied or returned unexpected response')
    data=obj.get('data',obj)
    if not isinstance(data,dict): raise ConnectorError('unexpected document schema')
    # Only known textual fields; never scrape arbitrary nested data.
    text=data.get('markdown',data.get('content'))
    return _record('dingtalk',workspace,doc_id,title,text,data.get('revision') or data.get('version'))


def main(argv=None):
    p=argparse.ArgumentParser(description='Explicitly import one authorized document to a normalized local JSON export')
    p.add_argument('provider',choices=['feishu','dingtalk']);p.add_argument('--workspace',required=True)
    p.add_argument('--doc-id',required=True);p.add_argument('--allow-id',action='append',required=True)
    p.add_argument('--title',required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args(argv)
    if args.output.exists() or args.output.is_symlink(): p.error('output already exists; choose a new pathname')
    if args.provider=='feishu':
        obj=fetch_feishu_doc(args.workspace,args.doc_id,args.title,os.environ.get('FEISHU_READ_TOKEN'),allowlisted_ids=args.allow_id)
    else:
        obj=fetch_dingtalk_doc(args.workspace,args.doc_id,args.title,allowlisted_ids=args.allow_id)
    fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2)
    print('Saved one normalized export; no write-back performed.')

if __name__=='__main__': main()
