import tempfile,unittest
from pathlib import Path
from workspace import Workspace,new_account,COLORS
from workspace_backup import export_backup,restore_backup
class BackupTests(unittest.TestCase):
    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);source=Workspace(p/'source.json')
            account=new_account('Mail','a@example.test','Gmail',COLORS[0])
            source.add(account);export_backup(source,p/'backup.json')
            target=Workspace(p/'target.json');restore_backup(target,p/'backup.json')
            self.assertEqual(target.accounts[0]['email'],account['email'])
            self.assertNotEqual(target.accounts[0]['id'],account['id'])
            with self.assertRaises(ValueError):restore_backup(target,p/'backup.json')
