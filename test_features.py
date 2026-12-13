import unittest
from unittest.mock import patch, MagicMock
from features import *

class FeaturesTests(unittest.TestCase):
    def setUp(self):self.d=DemoPlus();self.a,self.b,_=self.d.accounts();self.m=self.d.page(self.a,'Inbox')[0][0]
    def test_counts(self):
        self.assertEqual(self.d.unread_count(self.a),3);self.d.mark(self.a,self.m,True);self.assertEqual(self.d.unread_count(self.a),2);self.assertEqual(self.d.unread_count(self.b),3)
    def test_new_mail(self):
        self.d.new_mail();self.assertEqual(self.d.unread_count(self.a),4)
    def test_bulk(self):
        rows=[]
        for a in [self.a,self.b]:
            m=self.d.page(a,'Inbox')[0][0];m.update(_obj=a,_account=a['username']);rows.append(m)
        self.assertEqual(bulk_apply(self.d,rows,'archive'),(2,[]));self.assertEqual(len(self.d.page(self.a,'Archive')[0]),1);self.assertEqual(len(self.d.page(self.b,'Archive')[0]),1)
    def test_bulk_partial(self):
        self.m.update(_obj=self.a);bad=dict(self.m,id='missing');ok,errors=bulk_apply(self.d,[bad,self.m],'read');self.assertEqual(ok,1);self.assertEqual(len(errors),1)
    def test_attachment(self):
        att=self.d.attachments(self.a,self.m)[0];self.assertEqual(att['name'],'demo-note.txt');self.assertIn(b'Fictional',self.d.attachment_bytes(self.a,self.m,att))
    def test_rules(self):self.assertEqual(category({'subject':'Invoice for December'},DEFAULT_RULES),'Finance');self.assertEqual(category({},DEFAULT_RULES),'Other')
    def test_summary(self):self.assertIn('First.',local_summary('First. Second.'));self.assertEqual(local_summary(''),'No text to summarize.')
    def test_calendar(self):
        p=event_payload('Lunch','2026-12-11 17:00','2026-12-11 18:00','Office');self.d.save_record(self.a,'Calendar',p);row=self.d.records(self.a,'Calendar')[0];self.assertEqual(row['start']['timeZone'],'UTC');self.d.save_record(self.a,'Calendar',dict(p,subject='Updated'),row['id']);self.assertEqual(self.d.records(self.a,'Calendar')[0]['subject'],'Updated');self.d.delete_record(self.a,'Calendar',row['id']);self.assertEqual(self.d.records(self.a,'Calendar'),[])
    def test_bad_event(self):self.assertRaises(ValueError,event_payload,'Bad','2026-12-11 18:00','2026-12-11 17:00','')
    def test_contact(self):
        p=contact_payload('Taylor','t@example.test','123');self.d.save_record(self.a,'Contacts',p);self.assertEqual(self.d.records(self.b,'Contacts'),[]);row=self.d.records(self.a,'Contacts')[0];self.assertEqual(row['emailAddresses'][0]['address'],'t@example.test');self.d.delete_record(self.a,'Contacts',row['id']);self.assertEqual(self.d.records(self.a,'Contacts'),[])
    def test_live_paths(self):
        g=Live.__new__(Live);g.call=MagicMock(return_value={'unreadItemCount':12});self.assertEqual(g.unread_count(self.a),12);g.call.assert_called_with(self.a,'GET','/me/mailFolders/inbox',params={'$select':'unreadItemCount'});g.save_record(self.a,'Contacts',{'givenName':'X'},'a/b');g.call.assert_called_with(self.a,'PATCH','/me/contacts/a%2Fb',json={'givenName':'X'})
    def test_pagination(self):
        g=Live.__new__(Live);g.call=MagicMock(side_effect=[{'value':[1],'@odata.nextLink':'https://graph.microsoft.com/v1.0/next'},{'value':[2]}]);self.assertEqual(g.collection(self.a,'/me/contacts'),[1,2]);self.assertEqual(g.call.call_count,2)
    def test_live_file(self):
        g=Live.__new__(Live);g.call=MagicMock(return_value={'@odata.type':'#microsoft.graph.fileAttachment','contentBytes':'aGk='});self.assertEqual(g.attachment_bytes(self.a,self.m,{'id':'x','size':2}),b'hi');self.assertRaises(ValueError,g.attachment_bytes,self.a,self.m,{'id':'x','size':30*1024*1024})
    def test_ai_mock(self):
        with patch('requests.Session') as session:
            s=session.return_value.__enter__.return_value;s.post.return_value.status_code=200;s.post.return_value.json.return_value={'response':'Summary'};self.assertEqual(ai_summary('Email body','llama3.2'),'Summary');self.assertEqual(s.post.call_args.args[0],'http://127.0.0.1:11434/api/generate');self.assertFalse(s.post.call_args.kwargs['allow_redirects']);self.assertFalse(s.trust_env)
        self.assertRaises(ValueError,ai_summary,'text','cloud-model')
if __name__=='__main__':unittest.main()
