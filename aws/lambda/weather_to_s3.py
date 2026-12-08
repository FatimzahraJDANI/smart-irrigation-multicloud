"""Lambda planifiée: récupère météo Open-Meteo et archive le JSON dans S3."""
import json, os, urllib.request
from datetime import datetime, timezone
import boto3

s3=boto3.client('s3')
def lambda_handler(event, context):
    lat=os.getenv('WEATHER_LATITUDE','34.0331'); lon=os.getenv('WEATHER_LONGITUDE','-5.0003')
    tz=os.getenv('WEATHER_TIMEZONE','Africa/Casablanca')
    url=(f'https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}'
         f'&current=temperature_2m,relative_humidity_2m,precipitation,rain,wind_speed_10m'
         f'&hourly=precipitation_probability,precipitation&forecast_days=2&timezone={tz}')
    with urllib.request.urlopen(url, timeout=20) as r: data=json.loads(r.read())
    data['collected_at']=datetime.now(timezone.utc).isoformat()
    bucket=os.environ['WEATHER_BUCKET']
    key='weather/'+datetime.now(timezone.utc).strftime('%Y/%m/%d/%H%M%S')+'.json'
    s3.put_object(Bucket=bucket,Key=key,Body=json.dumps(data).encode(),ContentType='application/json',ServerSideEncryption='AES256')
    return {'statusCode':200,'body':json.dumps({'bucket':bucket,'key':key,'current':data.get('current',{})})}
