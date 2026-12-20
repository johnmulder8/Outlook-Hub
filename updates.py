"""Check published release metadata without sending mailbox information."""
import re
import requests
from commercial import VERSION, RELEASES_URL
from PySide6.QtCore import QObject, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

def version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,6}\.[0-9]{1,6}(?:\.[0-9]{1,6})?',value):
        raise ValueError('Invalid release version')
    return tuple(int(x) for x in (value+'.0' if value.count('.')==1 else value).split('.'))

def newer(value,current=VERSION):
    return version_tuple(value)>version_tuple(current)

class ReleaseThread(QThread):
    result=Signal(str,str)
    def run(self):
        try:
            response=requests.get('https://outlook-hub.ohub.workers.dev/download/version',timeout=(5,10),allow_redirects=False)
            response.raise_for_status()
            value=response.json()['version'];version_tuple(value)
            self.result.emit(value,'')
        except Exception:
            self.result.emit('','Release information is unavailable. Try again later.')

class UpdateChecker(QObject):
    def __init__(self,parent,offline=False):
        super().__init__(parent);self.offline=offline;self.thread=None;self.manual=False
    def check(self,manual=False):
        if self.offline:return
        if self.thread is not None:
            self.manual=self.manual or manual;return
        self.manual=manual;self.thread=ReleaseThread();self.thread.result.connect(self.show_result)
        self.thread.finished.connect(self.finished);self.thread.start()
    def finished(self):
        self.thread.deleteLater();self.thread=None
    def show_result(self,value,error):
        if error:
            if self.manual:QMessageBox.information(self.parent(),'Updates',error)
        elif newer(value):
            if QMessageBox.question(self.parent(),'Update available','Outlook Hub '+value+' is available. Open the official download page?')==QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(RELEASES_URL))
        elif self.manual:QMessageBox.information(self.parent(),'Updates','You have the latest available version.')
    def close(self):
        if self.thread is not None:self.thread.wait()
