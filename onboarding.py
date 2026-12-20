"""Provider suggestions and developer-provisioned desktop OAuth configuration."""
import os

def provider_for(email):
    if email.count('@') != 1 or not email.split('@')[0].strip():return None,None
    domain=email.strip().lower().rpartition('@')[2]
    if domain in ('gmail.com','googlemail.com'):return 'Gmail','Personal'
    if domain in ('outlook.com','hotmail.com','live.com','msn.com'):return 'Outlook','Personal'
    return None,None

def developer_client():
    cid=os.environ.get('OUTLOOK_HUB_GOOGLE_CLIENT_ID','').strip()
    secret=os.environ.get('OUTLOOK_HUB_GOOGLE_CLIENT_SECRET','').strip()
    if cid.endswith('.apps.googleusercontent.com') and secret:return {'client_id':cid,'client_secret':secret}
    return None
