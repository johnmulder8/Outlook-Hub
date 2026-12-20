"""Metadata-only backup. Never copy credentials, browser profiles or mail."""
import json, tempfile
from pathlib import Path
from workspace import Workspace, atomic_json

def export_backup(ws, path):
    if ws.warning: raise ValueError(ws.warning)
    target=Path(path)
    if target.resolve()==ws.path.resolve(): raise ValueError('Choose a separate backup file.')
    with tempfile.TemporaryDirectory() as folder:
        temp=Path(folder)/'workspace.json'
        atomic_json(temp,ws.data)
        clean=Workspace(temp)
        if clean.warning: raise ValueError(clean.warning)
        atomic_json(target,{'format':'outlook-hub-workspace','version':1,'workspace':clean.data})

def restore_backup(ws,path):
    if ws.warning: raise ValueError(ws.warning)
    source=Path(path)
    if source.stat().st_size>5*1024*1024: raise ValueError('Backup is too large.')
    doc=json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(doc,dict) or doc.get('format')!='outlook-hub-workspace' or doc.get('version')!=1 or not isinstance(doc.get('workspace'),dict): raise ValueError('Unsupported backup.')
    with tempfile.TemporaryDirectory() as folder:
        temp=Path(folder)/'workspace.json'
        atomic_json(temp,doc['workspace'])
        clean=Workspace(temp)
        if clean.warning: raise ValueError(clean.warning)
    # Restore only into an empty workspace; regenerate IDs to avoid binding
    # restored identities to any existing browser profiles or OAuth tokens.
    if ws.accounts or ws.groups: raise ValueError('Restore requires an empty workspace. Existing accounts are not overwritten.')
    import uuid
    for account in clean.accounts: account['id']=str(uuid.uuid4())
    clean.data['last']=None
    clean.data['startup']=ws.data['startup']
    ws.commit(**clean.data)
