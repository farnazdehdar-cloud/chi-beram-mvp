"""Regression checks for local LLM ping and the report UI data contract."""
import json
import sys
import unittest
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from report_engine import apply_review, generate

ROOT=Path(__file__).resolve().parents[1]

class V05Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=Thread(target=cls.http.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join(timeout=3)
    def post(self,path,obj):
        req=Request(f'http://127.0.0.1:{self.http.server_port}'+path,
                    data=json.dumps(obj).encode(),headers={'Content-Type':'application/json'},method='POST')
        try:
            with urlopen(req,timeout=4) as response:return response.status,json.load(response)
        except HTTPError as exc:return exc.code,json.loads(exc.read())
    def test_llm_check_rejects_missing_consent_without_calling_model(self):
        with patch.object(server,'generate') as model:
            status,data=self.post('/api/llm/check',{})
            self.assertEqual(status,400)
            model.assert_not_called()
    def test_llm_check_is_a_real_provider_call_when_configured(self):
        with patch.object(server,'configured',return_value=True),patch.object(server,'generate',return_value='آماده') as model:
            status,data=self.post('/api/llm/check',{'consent':True})
            self.assertEqual(status,200)
            self.assertTrue(data['success'])
            self.assertEqual(data['reply'],'آماده')
            model.assert_called_once()
    def test_no_api_key_gives_clean_error(self):
        with patch.object(server,'configured',return_value=False),patch.object(server,'generate') as model:
            status,data=self.post('/api/llm/check',{'consent':True})
            self.assertEqual(status,503)
            self.assertIn('error',data)
            model.assert_not_called()
    def test_report_ui_contract_and_export_wiring(self):
        original=json.loads((ROOT/'AI_Major_Clarity_Coach_Test03_Profile_v0.1.json').read_text(encoding='utf8'))
        item_id=original['profile']['interests'][0]['id']
        result=generate(apply_review(original,{item_id:{'review_status':'confirmed'}}))
        self.assertEqual(result['status'],'ready')
        self.assertEqual(len(result['report']['sections']),6)
        js=(ROOT/'static/ai.js').read_text(encoding='utf8')
        html=(ROOT/'static/index.html').read_text(encoding='utf8')
        self.assertIn('renderReport(data.report.report);',js)
        self.assertIn('data.report.headline',js)
        self.assertIn('window.latestCoachResult=data;',js)
        self.assertIn('id="ai-download"',html)
        self.assertIn('id="ai-check-llm"',html)

if __name__=='__main__':unittest.main()
