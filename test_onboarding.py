import os,tempfile,unittest
from unittest.mock import patch
from onboarding import provider_for,developer_client
from gmail_api import ProtectedStore
class OnboardingTests(unittest.TestCase):
    def test_google(self):
        self.assertEqual(provider_for('A@GMAIL.COM'),('Gmail','Personal'))
        self.assertEqual(provider_for('a@googlemail.com'),('Gmail','Personal'))
    def test_microsoft(self):
        self.assertEqual(provider_for('a@hotmail.com'),('Outlook','Personal'))
    def test_custom_domain_not_guessed(self):
        self.assertEqual(provider_for('a@company.test'),(None,None))
        self.assertEqual(provider_for('gmail.com'),(None,None))
    def test_no_config(self):
        with patch.dict(os.environ,{},clear=True),tempfile.TemporaryDirectory() as d:
            self.assertIsNone(developer_client());self.assertFalse(ProtectedStore(d).exists())
    def test_provisioned_config(self):
        with patch.dict(os.environ,{'OUTLOOK_HUB_GOOGLE_CLIENT_ID':'test.apps.googleusercontent.com','OUTLOOK_HUB_GOOGLE_CLIENT_SECRET':'test'},clear=True),tempfile.TemporaryDirectory() as d:
            s=ProtectedStore(d);self.assertTrue(s.exists());self.assertEqual(s.load(),developer_client());self.assertFalse(s.path().exists())
