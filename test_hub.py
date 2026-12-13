import unittest
from hub import Demo, Graph, matches, msg_path, valid_id

class HubTests(unittest.TestCase):
    def setUp(self): self.d=Demo(); self.a=self.d.accounts()[0]; self.m=self.d.page(self.a,'Inbox')[0][0]
    def test_accounts(self):
        self.assertEqual(len(self.d.accounts()),3);self.assertEqual(len(self.d.add()),4);self.d.remove(self.a);self.assertEqual(len(self.d.accounts()),3)
    def test_search(self):
        self.assertTrue(matches(self.m,'weekend alex',True));self.assertFalse(matches(self.m,'missing',False))
    def test_mark(self):
        self.d.mark(self.a,self.m,True);self.assertTrue(self.d.read(self.a,self.m)['isRead']);self.assertFalse(matches(self.d.read(self.a,self.m),'',True))
    def test_move(self):
        self.d.move(self.a,self.m,'archive');self.assertEqual(len(self.d.page(self.a,'Archive')[0]),1);self.assertEqual(len(self.d.page(self.a,'Inbox')[0]),4);self.assertEqual(len(self.d.page(self.d.accounts()[1],'Inbox')[0]),5)
    def test_send_reply(self):
        self.d.send(self.a,['demo@example.test'],'Hi','Hello');self.d.reply(self.a,self.m,'OK');self.assertEqual(len(self.d.page(self.a,'Sent')[0]),2)
    def test_paths(self):
        self.assertEqual(msg_path('a/b+c='),'/me/messages/a%2Fb%2Bc%3D');self.assertRaises(ValueError,valid_id,'bad')
    def test_graph_routing(self):
        g=Graph.__new__(Graph); calls=[]
        def mock(a,method,path,**kw):
            calls.append((a,method,path,kw));return {'value':[], '@odata.nextLink':'https://graph.microsoft.com/v1.0/test'}
        g.call=mock;g.page(self.a,'Inbox');g.move(self.a,self.m,'deleteditems');g.send(self.a,['x@example.test'],'Hi','Hello');g.reply(self.a,self.m,'OK');self.assertEqual(calls[0][2],'/me/mailFolders/inbox/messages');self.assertEqual(calls[1][3]['json']['destinationId'],'deleteditems');self.assertEqual(calls[2][2],'/me/sendMail');self.assertEqual(calls[3][3]['json']['comment'],'OK');self.assertTrue(all(c[0] is self.a for c in calls))
    def test_reject_external_graph_url(self):
        g=Graph.__new__(Graph);self.assertRaises(ValueError,g.call,self.a,'GET','https://example.com/v1.0/me')
if __name__=='__main__':unittest.main()
