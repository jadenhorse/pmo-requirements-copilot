"""Runs only when optional official SDKs are installed; no outbound requests."""
import importlib.util
import json
import unittest
from unittest.mock import Mock
from pm_agent.bot_platforms import feishu_event,feishu_reply,dingtalk_event

@unittest.skipUnless(importlib.util.find_spec('lark_oapi'),'optional Feishu SDK not installed')
class FeishuSDKContract(unittest.TestCase):
    def test_real_parser_and_reply_builder(self):
        from lark_oapi.api.im.v1 import P2ImMessageReceiveV1
        raw={'schema':'2.0','header':{'event_id':'synthetic','event_type':'im.message.receive_v1','tenant_key':'t','app_id':'cli_mock'},'event':{'sender':{'sender_id':{'open_id':'u'},'sender_type':'user','tenant_key':'t'},'message':{'message_id':'om_synthetic','chat_id':'c','chat_type':'group','message_type':'text','content':json.dumps({'text':'@_user_1 /prd 采购审批'}),'mentions':[{'key':'@_user_1','id':{'open_id':'robot'}}]}}}
        event=feishu_event(P2ImMessageReceiveV1(raw),'robot');self.assertEqual(event.text,'/prd 采购审批');self.assertTrue(event.mentioned)
        client=Mock();client.im.v1.message.reply.return_value.success.return_value=True
        feishu_reply(client,event.message_id,'合成建议');req=client.im.v1.message.reply.call_args.args[0]
        self.assertEqual(req.message_id,'om_synthetic');self.assertEqual(json.loads(req.request_body.content),{'text':'合成建议'})
        import lark_oapi as lark
        dispatcher=lark.EventDispatcherHandler.builder('','',lark.LogLevel.CRITICAL).register_p2_im_message_receive_v1(lambda data:None).build()
        self.assertIsNotNone(dispatcher)

@unittest.skipUnless(importlib.util.find_spec('dingtalk_stream'),'optional DingTalk SDK not installed')
class DingTalkSDKContract(unittest.TestCase):
    def test_sdk_model_and_registration(self):
        import dingtalk_stream as sdk
        raw={'msgtype':'text','text':{'content':'/ask 采购审批'},'chatbotCorpId':'t','senderCorpId':'t','senderStaffId':'u','conversationId':'c','conversationType':'1','msgId':'m'}
        original=sdk.ChatbotMessage.from_dict(raw);event=dingtalk_event(raw)
        self.assertEqual(event.text,original.text.content);self.assertEqual(event.chat,original.conversation_id)
        client=sdk.DingTalkStreamClient(sdk.Credential('synthetic-client','synthetic-secret'))
        client.register_callback_handler(sdk.chatbot.ChatbotMessage.TOPIC,sdk.ChatbotHandler());self.assertEqual(sdk.AckMessage.STATUS_OK,200)

if __name__=='__main__':unittest.main()
