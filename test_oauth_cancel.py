import threading
import unittest
from unittest.mock import patch
from gmail_api import get_code, GmailError

class OAuthCancelTests(unittest.TestCase):
    def test_already_canceled_does_not_open_browser(self):
        cancel=threading.Event();cancel.set()
        with patch('gmail_api.webbrowser.open') as browser:
            with self.assertRaisesRegex(GmailError,'canceled'):
                get_code({},'',cancel)
            browser.assert_not_called()

    def test_cancel_after_browser_opens(self):
        cancel=threading.Event()
        def opened(*args):
            cancel.set();return True
        with patch('gmail_api.oauth_url',return_value='https://example.invalid'), patch('gmail_api.webbrowser.open',side_effect=opened):
            with self.assertRaisesRegex(GmailError,'canceled'):
                get_code({},'',cancel)

    def test_timeout_allows_retry(self):
        with patch('gmail_api.oauth_url',return_value='https://example.invalid'), patch('gmail_api.webbrowser.open',return_value=True):
            with self.assertRaisesRegex(GmailError,'timed out'):
                get_code({},'',threading.Event(),timeout=0)

if __name__=='__main__':unittest.main()
