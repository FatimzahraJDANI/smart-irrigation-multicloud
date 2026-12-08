"""Notification SMS optionnelle via Twilio. Aucun envoi si les secrets ne sont pas configurés."""
import os, sys
from twilio.rest import Client

def send(message):
    required=['TWILIO_ACCOUNT_SID','TWILIO_AUTH_TOKEN','TWILIO_FROM_NUMBER','SMS_TO_NUMBER']
    missing=[k for k in required if not os.getenv(k)]
    if missing: raise RuntimeError('Variables SMS manquantes: '+', '.join(missing))
    client=Client(os.environ['TWILIO_ACCOUNT_SID'],os.environ['TWILIO_AUTH_TOKEN'])
    return client.messages.create(body=message,from_=os.environ['TWILIO_FROM_NUMBER'],to=os.environ['SMS_TO_NUMBER'])
if __name__=='__main__':
    if len(sys.argv)<2: raise SystemExit('Usage: python scripts/send_sms.py "Message"')
    msg=send(' '.join(sys.argv[1:])); print('SMS envoyé, SID:',msg.sid)
