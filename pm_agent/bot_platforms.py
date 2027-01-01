"""Optional official SDK persistent connection/Stream transports. No credentials required for unit tests."""
import json
import logging
import os
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
from .bot import BotService, Incoming, config
from .live_connectors import NoRedirect


def feishu_event(data, bot_id=''):
    try:
        sender,msg=data.event.sender,data.event.message
        if sender.sender_type!='user' or sender.is_agent or msg.message_type!='text':return None
        tenant=sender.tenant_key
        if not tenant or data.header.tenant_key!=tenant:return None
        kind={'p2p':'direct','group':'group'}.get(msg.chat_type)
        if not kind:return None
        text=json.loads(msg.content).get('text')
        if not isinstance(text,str):return None
        mentions=[m.key for m in (msg.mentions or []) if m.id and m.id.open_id==bot_id and m.key]
        for key in mentions:text=text.replace(key,' ')
        return Incoming('feishu',tenant,msg.chat_id,sender.sender_id.open_id,kind,msg.message_id,text.strip(),bool(mentions))
    except (AttributeError,TypeError,ValueError):return None


def dingtalk_event(raw):
    try:
        if raw.get('msgtype')!='text':return None
        tenant=raw.get('chatbotCorpId')
        if not tenant or raw.get('senderCorpId')!=tenant:return None
        kind={'1':'direct','2':'group'}.get(str(raw.get('conversationType')))
        text=raw['text']['content']
        if not kind or not isinstance(text,str):return None
        return Incoming('dingtalk',tenant,raw.get('conversationId'),raw.get('senderStaffId'),kind,raw.get('msgId'),text.strip(),raw.get('isInAtList') is True)
    except (AttributeError,TypeError,KeyError):return None


def feishu_reply(client, message_id, text):
    from lark_oapi.api.im.v1 import ReplyMessageRequest, ReplyMessageRequestBody
    body=ReplyMessageRequestBody.builder().msg_type('text').content(json.dumps({'text':text},ensure_ascii=False)).build()
    req=ReplyMessageRequest.builder().message_id(message_id).request_body(body).build()
    response=client.im.v1.message.reply(req)
    if not response.success():raise RuntimeError('Feishu reply failed')


def dingtalk_reply(raw,text,*, opener=None,clock=time.time):
    # The session URL is supplied by the authenticated Stream event; never take it
    # from a user prompt. Refuse unknown hosts/paths, expired sessions and redirects.
    url=raw.get('sessionWebhook','');parts=urlsplit(url)
    if parts.scheme!='https' or parts.netloc!='oapi.dingtalk.com' or parts.path!='/robot/sendBySession' or not parts.query or parts.fragment or int(raw.get('sessionWebhookExpiredTime',0))<=int(clock()*1000):
        raise RuntimeError('invalid or expired DingTalk reply route')
    req=Request(url,data=json.dumps({'msgtype':'text','text':{'content':text}},ensure_ascii=False).encode('utf-8'),headers={'Content-Type':'application/json'},method='POST')
    with (opener or build_opener(NoRedirect())).open(req,timeout=10) as response:
        result=json.loads(response.read(65536))
    if result.get('errcode')!=0:raise RuntimeError('DingTalk reply failed')


def run_feishu(agent,allowed,robot_id,ledger):
    import lark_oapi as lark
    app_id,secret=os.environ['FEISHU_APP_ID'],os.environ['FEISHU_APP_SECRET']
    if not app_id or not secret:raise ValueError('Feishu app credentials required')
    service=BotService(agent,allowed,ledger)
    api=lark.Client.builder().app_id(app_id).app_secret(secret).log_level(lark.LogLevel.CRITICAL).build()
    def receive(data):
        event=feishu_event(data,robot_id)
        if event:service.accept(event,lambda text:feishu_reply(api,event.message_id,text))
    handler=lark.EventDispatcherHandler.builder('','',lark.LogLevel.CRITICAL).register_p2_im_message_receive_v1(receive).build()
    lark.ws.Client(app_id,secret,event_handler=handler,log_level=lark.LogLevel.CRITICAL).start()


def run_dingtalk(agent,allowed,ledger):
    import dingtalk_stream as sdk
    app_id,secret=os.environ['DINGTALK_CLIENT_ID'],os.environ['DINGTALK_CLIENT_SECRET']
    if not app_id or not secret:raise ValueError('DingTalk app credentials required')
    service=BotService(agent,allowed,ledger)
    class Handler(sdk.ChatbotHandler):
        async def process(self,callback):
            raw=callback.data;event=dingtalk_event(raw)
            state=service.accept(event,lambda text:dingtalk_reply(raw,text)) if event else 'ignored'
            if state=='busy':return 500,'busy'
            return sdk.AckMessage.STATUS_OK,'OK'
    logger=logging.getLogger('pmo.dingtalk.transport');logger.setLevel(logging.CRITICAL)
    client=sdk.DingTalkStreamClient(sdk.Credential(app_id,secret),logger=logger)
    client.register_callback_handler(sdk.chatbot.ChatbotMessage.TOPIC,Handler())
    client.start_forever()


def main(argv=None):
    import argparse
    from .__main__ import build
    p=argparse.ArgumentParser(description='Opt-in enterprise chatbot stream gateway')
    p.add_argument('platform',choices=['feishu','dingtalk']);p.add_argument('--config',required=True)
    p.add_argument('--wiki',required=True);p.add_argument('--workspace',required=True)
    p.add_argument('--feishu');p.add_argument('--dingtalk');p.add_argument('--ledger',required=True)
    args=p.parse_args(argv)
    allowed,robot_id=config(args.config);allowed={v for v in allowed if v[0]==args.platform}
    if not allowed:p.error('no allowlisted routes for selected platform')
    # Ledger stores hashes only. Keep it outside the Git checkout in an operator-owned directory.
    ledger=Path(args.ledger);ledger.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if ledger.is_symlink():p.error('ledger symlink refused')
    fd=os.open(ledger,os.O_CREAT|os.O_RDWR,0o600);os.close(fd)
    agent=build(args.wiki,args.workspace,args.feishu,args.dingtalk)
    if args.platform=='feishu':run_feishu(agent,allowed,robot_id,ledger)
    else:run_dingtalk(agent,allowed,ledger)

if __name__=='__main__':main()
