"""Baseline pédagogique Vertex AI: entraîne une régression de besoin en eau.
Les données doivent contenir humidite_sol, temperature, pluie_mm, besoin_eau_l.
Ce script ne déploie pas automatiquement un endpoint payant.
"""
import argparse
import pandas as pd
from google.cloud import bigquery
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error
import joblib

def main():
    p=argparse.ArgumentParser(); p.add_argument('--project',required=True); p.add_argument('--table',default='irrigation.training_water_need'); p.add_argument('--output',default='water_need_model.joblib'); a=p.parse_args()
    df=bigquery.Client(project=a.project).query(f'SELECT humidite_sol, temperature, pluie_mm, besoin_eau_l FROM `{a.project}.{a.table}` WHERE besoin_eau_l IS NOT NULL').to_dataframe()
    if len(df)<30: raise SystemExit('Au moins 30 lignes labellisées sont recommandées pour ce prototype.')
    X=df[['humidite_sol','temperature','pluie_mm']].fillna(0); y=df['besoin_eau_l']
    Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=.2,random_state=42)
    model=RandomForestRegressor(n_estimators=200,random_state=42); model.fit(Xtr,ytr)
    print('MAE:',mean_absolute_error(yte,model.predict(Xte)))
    joblib.dump(model,a.output); print('Modèle local sauvegardé:',a.output)
if __name__=='__main__': main()
