import os
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
if os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor()
app = FastAPI(title="Smart Irrigation API", version="2.0.0",
              description="API de suivi, tours d'eau et facturation au volume réellement consommé.")

origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PATCH"], allow_headers=["*"])


def connect():
    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"), port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "smart_irrigation"), user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", ""), sslmode=os.getenv("PGSSLMODE", "prefer"),
        connect_timeout=10, row_factory=dict_row,
    )


def requete(sql, params=()):
    try:
        with connect() as conn:
            return conn.execute(sql, params).fetchall()
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Base de donnees indisponible")


class AdherentCreate(BaseModel):
    nom: str = Field(min_length=2, max_length=200)
    email: Optional[str] = Field(default=None, max_length=320)


class TourCreate(BaseModel):
    parcelle_id: int = Field(gt=0)
    debut: datetime
    fin: datetime
    volume_alloue_l: Decimal = Field(gt=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def dates_valides(self):
        if self.fin <= self.debut:
            raise ValueError("La date de fin doit être postérieure à la date de début")
        return self


class FactureCreate(BaseModel):
    adherent_id: int = Field(gt=0)
    periode_debut: date
    periode_fin: date
    prix_m3: Decimal = Field(ge=0, max_digits=10, decimal_places=4)

    @model_validator(mode="after")
    def periode_valide(self):
        if self.periode_fin <= self.periode_debut:
            raise ValueError("La fin de période doit être postérieure au début")
        return self


@app.get("/health")
def health():
    requete("SELECT 1")
    return {"status": "ok"}


@app.get("/adherents")
def adherents():
    return requete("SELECT id, nom, email FROM adherents ORDER BY nom")


@app.post("/adherents", status_code=201)
def creer_adherent(payload: AdherentCreate):
    try:
        with connect() as conn:
            return conn.execute(
                "INSERT INTO adherents (nom, email) VALUES (%s, %s) RETURNING id, nom, email",
                (payload.nom.strip(), payload.email.strip() if payload.email else None),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Cet e-mail est déjà utilisé")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Impossible de créer l'adhérent")


@app.patch("/parcelles/{parcelle_id}/adherent")
def affecter_parcelle(parcelle_id: int, adherent_id: int = Query(..., gt=0)):
    try:
        with connect() as conn:
            row = conn.execute(
                "UPDATE parcelles SET adherent_id=%s WHERE id=%s RETURNING id, nom, adherent_id",
                (adherent_id, parcelle_id),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Parcelle introuvable")
            return row
    except HTTPException:
        raise
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Impossible d'affecter la parcelle")


@app.get("/parcelles")
def parcelles():
    return requete("""
        SELECT p.id, p.nom, p.culture, p.surface_ha, p.adherent_id,
               d.ts AS derniere_mesure, d.humidite_sol, d.debit_m3h
        FROM parcelles p
        LEFT JOIN LATERAL (
            SELECT ts, humidite_sol, debit_m3h FROM mesures
            WHERE parcelle_id = p.id ORDER BY ts DESC LIMIT 1
        ) d ON true ORDER BY p.nom""")


@app.get("/mesures")
def mesures(parcelle: Optional[str] = None, limit: int = Query(100, ge=1, le=1000)):
    return requete("""
        SELECT m.id, p.nom AS parcelle, m.ts, m.humidite_sol, m.debit_m3h,
               m.volume_l, m.temperature
        FROM mesures m JOIN parcelles p ON p.id = m.parcelle_id
        WHERE (%s::text IS NULL OR p.nom = %s)
        ORDER BY m.ts DESC LIMIT %s""", (parcelle, parcelle, limit))


@app.get("/alertes")
def alertes(limit: int = Query(100, ge=1, le=1000)):
    return requete("""
        SELECT a.id, p.nom AS parcelle, a.ts, a.type, a.detail
        FROM alertes a JOIN parcelles p ON p.id = a.parcelle_id
        ORDER BY a.ts DESC LIMIT %s""", (limit,))


@app.get("/consommation")
def consommation():
    return requete("""
        SELECT p.id AS parcelle_id, p.nom AS parcelle, count(m.id) AS nb_mesures,
               round(avg(m.debit_m3h), 2) AS debit_moyen_m3h,
               round(avg(m.humidite_sol), 1) AS humidite_moyenne,
               round((coalesce(sum(m.volume_l), 0) / 1000.0)::numeric, 3) AS volume_consomme_m3,
               round(coalesce(sum(m.volume_l), 0)::numeric, 2) AS volume_consomme_l
        FROM parcelles p LEFT JOIN mesures m ON m.parcelle_id = p.id
        GROUP BY p.id, p.nom ORDER BY p.nom""")


@app.get("/tours-eau")
def liste_tours(parcelle_id: Optional[int] = None, limit: int = Query(100, ge=1, le=500)):
    return requete("""
        SELECT t.id, t.parcelle_id, p.nom AS parcelle, t.debut, t.fin,
               t.volume_alloue_l,
               round(coalesce((SELECT sum(m.volume_l) FROM mesures m
                    WHERE m.parcelle_id=t.parcelle_id AND m.ts >= t.debut AND m.ts < t.fin),0)::numeric,2) AS volume_utilise_l,
               round((t.volume_alloue_l - coalesce((SELECT sum(m.volume_l) FROM mesures m
                    WHERE m.parcelle_id=t.parcelle_id AND m.ts >= t.debut AND m.ts < t.fin),0))::numeric,2) AS volume_restant_l
        FROM tours_eau t JOIN parcelles p ON p.id=t.parcelle_id
        WHERE (%s::int IS NULL OR t.parcelle_id=%s)
        ORDER BY t.debut DESC LIMIT %s""", (parcelle_id, parcelle_id, limit))


@app.post("/tours-eau", status_code=201)
def creer_tour(tour: TourCreate):
    try:
        with connect() as conn:
            if not conn.execute("SELECT 1 FROM parcelles WHERE id=%s", (tour.parcelle_id,)).fetchone():
                raise HTTPException(status_code=404, detail="Parcelle introuvable")
            overlap = conn.execute("""
                SELECT id FROM tours_eau WHERE parcelle_id=%s
                  AND debut < %s AND fin > %s LIMIT 1
            """, (tour.parcelle_id, tour.fin, tour.debut)).fetchone()
            if overlap:
                raise HTTPException(status_code=409, detail=f"Chevauchement avec le tour d'eau {overlap['id']}")
            row = conn.execute("""
                INSERT INTO tours_eau (parcelle_id, debut, fin, volume_alloue_l)
                VALUES (%s,%s,%s,%s)
                RETURNING id, parcelle_id, debut, fin, volume_alloue_l
            """, (tour.parcelle_id, tour.debut, tour.fin, tour.volume_alloue_l)).fetchone()
            return row
    except HTTPException:
        raise
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Impossible d'enregistrer le tour d'eau")


@app.get("/factures")
def liste_factures(adherent_id: Optional[int] = None, limit: int = Query(100, ge=1, le=500)):
    return requete("""
        SELECT f.id, f.adherent_id, a.nom AS adherent, f.periode, f.periode_fin,
               f.volume_l, round((f.volume_l/1000.0)::numeric,3) AS volume_m3,
               f.prix_m3, f.montant, f.statut, f.created_at
        FROM factures f JOIN adherents a ON a.id=f.adherent_id
        WHERE (%s::int IS NULL OR f.adherent_id=%s)
        ORDER BY f.periode DESC, f.id DESC LIMIT %s""", (adherent_id, adherent_id, limit))


@app.post("/factures/generer", status_code=201)
def generer_facture(payload: FactureCreate):
    try:
        with connect() as conn:
            if not conn.execute("SELECT 1 FROM adherents WHERE id=%s", (payload.adherent_id,)).fetchone():
                raise HTTPException(status_code=404, detail="Adhérent introuvable")
            existing = conn.execute("""
                SELECT id FROM factures WHERE adherent_id=%s AND periode=%s AND periode_fin=%s
            """, (payload.adherent_id, payload.periode_debut, payload.periode_fin)).fetchone()
            if existing:
                raise HTTPException(status_code=409, detail=f"Une facture existe déjà pour cette période (#{existing['id']})")
            volume = conn.execute("""
                SELECT coalesce(sum(m.volume_l),0) AS volume_l
                FROM mesures m JOIN parcelles p ON p.id=m.parcelle_id
                WHERE p.adherent_id=%s AND m.ts >= %s::date
                  AND m.ts < (%s::date + INTERVAL '1 day')
            """, (payload.adherent_id, payload.periode_debut, payload.periode_fin)).fetchone()["volume_l"]
            volume = Decimal(volume or 0)
            montant = ((volume / Decimal(1000)) * payload.prix_m3).quantize(Decimal("0.01"))
            row = conn.execute("""
                INSERT INTO factures (adherent_id, periode, periode_fin, volume_l, prix_m3, montant, statut)
                VALUES (%s,%s,%s,%s,%s,%s,'emise')
                RETURNING id, adherent_id, periode, periode_fin, volume_l, prix_m3, montant, statut, created_at
            """, (payload.adherent_id, payload.periode_debut, payload.periode_fin,
                  volume, payload.prix_m3, montant)).fetchone()
            return row
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Une facture existe déjà pour cette période")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Impossible de générer la facture")


@app.patch("/factures/{facture_id}/statut")
def changer_statut_facture(facture_id: int, statut: str = Query(..., pattern="^(emise|payee|annulee)$")):
    try:
        with connect() as conn:
            row = conn.execute("UPDATE factures SET statut=%s WHERE id=%s RETURNING id, statut", (statut, facture_id)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Facture introuvable")
            return row
    except HTTPException:
        raise
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Impossible de modifier la facture")


@app.get("/previsions")
def previsions():
    return requete("""
        SELECT p.nom AS parcelle, v.humidite_sol, v.temperature, v.pluie_mm,
               v.besoin_eau_l, v.ts, v.modele
        FROM previsions_eau v JOIN parcelles p ON p.id = v.parcelle_id
        ORDER BY p.nom""")
