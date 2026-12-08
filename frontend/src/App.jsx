import { useEffect, useState } from 'react'
import './App.css'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const SEUIL_SEC = 25
async function request(path, options = {}) {
  const r = await fetch(`${API}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  const body = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(body.detail || `${path} : erreur ${r.status}`)
  return body
}
const fmt = (ts) => ts ? new Date(ts).toLocaleString('fr-FR') : '-'
const nb = (v, digits = 1) => v === null || v === undefined ? '-' : Number(v).toFixed(digits)
const localDateTime = (d) => { const x = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return x.toISOString().slice(0, 16) }

export default function App() {
  const [data, setData] = useState({ parcelles: [], alertes: [], conso: [], tours: [], factures: [], adherents: [], previsions: [] })
  const [erreur, setErreur] = useState(null)
  const [message, setMessage] = useState(null)
  const [chargement, setChargement] = useState(true)
  const [vue, setVue] = useState('agriculteur')
  const [tour, setTour] = useState({ parcelle_id: '', debut: localDateTime(new Date()), fin: localDateTime(new Date(Date.now() + 60 * 60 * 1000)), volume_alloue_l: '1000' })
  const [nouvelAdherent, setNouvelAdherent] = useState({ nom: '', email: '' })
  const [facture, setFacture] = useState({ adherent_id: '', periode_debut: new Date().toISOString().slice(0, 10), periode_fin: new Date().toISOString().slice(0, 10), prix_m3: '2.50' })

  async function charger() {
    const paths = ['/parcelles', '/alertes?limit=20', '/consommation', '/tours-eau', '/factures', '/adherents', '/previsions']
    const res = await Promise.allSettled(paths.map((p) => request(p)))
    setData((d) => ({
      parcelles: res[0].status === 'fulfilled' ? res[0].value : d.parcelles,
      alertes: res[1].status === 'fulfilled' ? res[1].value : d.alertes,
      conso: res[2].status === 'fulfilled' ? res[2].value : d.conso,
      tours: res[3].status === 'fulfilled' ? res[3].value : d.tours,
      factures: res[4].status === 'fulfilled' ? res[4].value : d.factures,
      adherents: res[5].status === 'fulfilled' ? res[5].value : d.adherents,
      previsions: res[6].status === 'fulfilled' ? res[6].value : d.previsions,
    }))
    const failures = res.filter((x) => x.status === 'rejected')
    setErreur(failures.length ? failures.map((x) => x.reason.message).join(' ; ') : null)
    setChargement(false)
  }
  useEffect(() => { charger(); const t = setInterval(charger, 30000); return () => clearInterval(t) }, [])

  async function creerTour(e) {
    e.preventDefault(); setMessage(null)
    try {
      await request('/tours-eau', { method: 'POST', body: JSON.stringify({ ...tour, parcelle_id: Number(tour.parcelle_id), volume_alloue_l: Number(tour.volume_alloue_l), debut: new Date(tour.debut).toISOString(), fin: new Date(tour.fin).toISOString() }) })
      setMessage('Tour d’eau enregistré.'); await charger()
    } catch (err) { setMessage(err.message) }
  }
  async function creerAdherent(e) {
    e.preventDefault(); setMessage(null)
    try {
      await request('/adherents', { method: 'POST', body: JSON.stringify({ nom: nouvelAdherent.nom, email: nouvelAdherent.email || null }) })
      setNouvelAdherent({ nom: '', email: '' }); setMessage('Adhérent créé.'); await charger()
    } catch (err) { setMessage(err.message) }
  }
  async function associerParcelle(parcelleId, adherentId) {
    try { await request(`/parcelles/${parcelleId}/adherent?adherent_id=${adherentId}`, { method: 'PATCH' }); setMessage('Parcelle associée à l’adhérent.'); await charger() }
    catch (err) { setMessage(err.message) }
  }
  async function genererFacture(e) {
    e.preventDefault(); setMessage(null)
    try {
      const f = await request('/factures/generer', { method: 'POST', body: JSON.stringify({ ...facture, adherent_id: Number(facture.adherent_id), prix_m3: Number(facture.prix_m3) }) })
      setMessage(`Facture #${f.id} créée : ${nb(f.volume_l / 1000, 3)} m³, ${nb(f.montant, 2)} MAD.`); await charger()
    } catch (err) { setMessage(err.message) }
  }
  async function payerFacture(id) {
    try { await request(`/factures/${id}/statut?statut=payee`, { method: 'PATCH' }); setMessage(`Facture #${id} marquée comme payée.`); await charger() }
    catch (err) { setMessage(err.message) }
  }

  return <div className="page">
    <header><h1>Smart Irrigation</h1><p>Gestion collaborative de l'eau agricole</p>
      <nav>{['agriculteur', 'hydraulicien', 'tresorier'].map((v) => <button key={v} className={vue === v ? 'actif' : ''} onClick={() => { setVue(v); setMessage(null) }}>{v === 'tresorier' ? 'Trésorier' : v[0].toUpperCase() + v.slice(1)}</button>)}</nav>
    </header>
    {chargement && <p className="info">Chargement des données…</p>}
    {erreur && <p className="erreur">Certaines données ne sont pas disponibles : {erreur}</p>}
    {message && <p className="message">{message}</p>}

    {vue === 'agriculteur' && <section><h2>Mes parcelles</h2><div className="cartes">{data.parcelles.map((p) => {
      const sec = p.humidite_sol !== null && Number(p.humidite_sol) < SEUIL_SEC
      const conso = data.conso.find((c) => c.parcelle_id === p.id)
      return <div key={p.id} className={'carte ' + (sec ? 'sec' : 'ok')}><h3>{p.nom}</h3><p className="grand">{nb(p.humidite_sol)} %</p><p>Humidité du sol</p><p>Débit : {nb(p.debit_m3h)} m³/h</p><p>Volume cumulé : {nb(conso?.volume_consomme_m3, 3)} m³</p><p className="etat">{sec ? 'À irriguer' : 'Humidité correcte'}</p><small>Mesure : {fmt(p.derniere_mesure)}</small></div>
    })}</div><h2>Besoins en eau estimés (IA)</h2><table><thead><tr><th>Parcelle</th><th>Humidité (%)</th><th>Température (°C)</th><th>Besoin estimé (L)</th></tr></thead><tbody>{data.previsions.map((v) => <tr key={v.parcelle}><td>{v.parcelle}</td><td>{nb(v.humidite_sol)}</td><td>{nb(v.temperature)}</td><td>{nb(v.besoin_eau_l, 1)}</td></tr>)}{data.previsions.length === 0 && <tr><td colSpan="4">Aucune prévision</td></tr>}</tbody></table><p className="info">Estimation par un modèle entraîné sur des étiquettes synthétiques (démonstration).</p><h2>Planning des tours d'eau</h2><ToursTable tours={data.tours} /></section>}

    {vue === 'hydraulicien' && <section><h2>Alertes récentes</h2><table><thead><tr><th>Date</th><th>Parcelle</th><th>Type</th><th>Détail</th></tr></thead><tbody>{data.alertes.map((a) => <tr key={a.id} className={a.type === 'FUITE_PROBABLE' ? 'fuite' : ''}><td>{fmt(a.ts)}</td><td>{a.parcelle}</td><td>{a.type}</td><td>{typeof a.detail === 'object' ? JSON.stringify(a.detail) : a.detail}</td></tr>)}{data.alertes.length === 0 && <tr><td colSpan="4">Aucune alerte</td></tr>}</tbody></table>
      <h2>Programmer un tour d'eau</h2><form className="formulaire" onSubmit={creerTour}><label>Parcelle<select required value={tour.parcelle_id} onChange={(e) => setTour({ ...tour, parcelle_id: e.target.value })}><option value="">Choisir une parcelle</option>{data.parcelles.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}</select></label><label>Début<input required type="datetime-local" value={tour.debut} onChange={(e) => setTour({ ...tour, debut: e.target.value })}/></label><label>Fin<input required type="datetime-local" value={tour.fin} onChange={(e) => setTour({ ...tour, fin: e.target.value })}/></label><label>Volume alloué (litres)<input required min="0.01" step="0.01" type="number" value={tour.volume_alloue_l} onChange={(e) => setTour({ ...tour, volume_alloue_l: e.target.value })}/></label><button className="action" type="submit">Créer le tour d'eau</button></form><h2>Tous les tours d'eau</h2><ToursTable tours={data.tours}/></section>}

    {vue === 'tresorier' && <section><h2>Consommation réelle par parcelle</h2><table><thead><tr><th>Parcelle</th><th>Mesures</th><th>Débit moyen (m³/h)</th><th>Volume consommé (m³)</th><th>Humidité moyenne (%)</th></tr></thead><tbody>{data.conso.map((c) => <tr key={c.parcelle_id}><td>{c.parcelle}</td><td>{c.nb_mesures}</td><td>{nb(c.debit_moyen_m3h, 2)}</td><td>{nb(c.volume_consomme_m3, 3)}</td><td>{nb(c.humidite_moyenne)}</td></tr>)}</tbody></table>
      <h2>Adhérents et rattachement des parcelles</h2>
      <form className="formulaire" onSubmit={creerAdherent}><label>Nom de l'adhérent<input required minLength="2" value={nouvelAdherent.nom} onChange={(e) => setNouvelAdherent({ ...nouvelAdherent, nom: e.target.value })}/></label><label>E-mail (facultatif)<input type="email" value={nouvelAdherent.email} onChange={(e) => setNouvelAdherent({ ...nouvelAdherent, email: e.target.value })}/></label><button className="action" type="submit">Ajouter l'adhérent</button></form>
      <table><thead><tr><th>Parcelle</th><th>Adhérent associé</th><th>Action</th></tr></thead><tbody>{data.parcelles.map((p) => <tr key={p.id}><td>{p.nom}</td><td><select value={p.adherent_id || ''} onChange={(e) => associerParcelle(p.id, e.target.value)}><option value="" disabled>Choisir un adhérent</option>{data.adherents.map((a) => <option key={a.id} value={a.id}>{a.nom}</option>)}</select></td><td>{p.adherent_id ? 'Associée' : 'Non associée'}</td></tr>)}</tbody></table>
      <h2>Générer une facture</h2><form className="formulaire" onSubmit={genererFacture}><label>Adhérent<select required value={facture.adherent_id} onChange={(e) => setFacture({ ...facture, adherent_id: e.target.value })}><option value="">Choisir un adhérent</option>{data.adherents.map((a) => <option key={a.id} value={a.id}>{a.nom} (#{a.id})</option>)}</select></label><label>Début de période<input required type="date" value={facture.periode_debut} onChange={(e) => setFacture({ ...facture, periode_debut: e.target.value })}/></label><label>Fin de période<input required type="date" value={facture.periode_fin} onChange={(e) => setFacture({ ...facture, periode_fin: e.target.value })}/></label><label>Tarif (MAD/m³)<input required min="0" step="0.0001" type="number" value={facture.prix_m3} onChange={(e) => setFacture({ ...facture, prix_m3: e.target.value })}/></label><button className="action" type="submit">Calculer et créer la facture</button></form>
      <h2>Factures</h2><table><thead><tr><th>N°</th><th>Adhérent</th><th>Période</th><th>Volume (m³)</th><th>Tarif (MAD/m³)</th><th>Montant (MAD)</th><th>Statut</th><th>Action</th></tr></thead><tbody>{data.factures.map((f) => <tr key={f.id}><td>#{f.id}</td><td>{f.adherent}</td><td>{String(f.periode).slice(0,10)} → {String(f.periode_fin).slice(0,10)}</td><td>{nb(f.volume_m3, 3)}</td><td>{nb(f.prix_m3, 4)}</td><td>{nb(f.montant, 2)}</td><td>{f.statut}</td><td>{f.statut === 'emise' && <button onClick={() => payerFacture(f.id)}>Marquer payée</button>}</td></tr>)}{data.factures.length === 0 && <tr><td colSpan="8">Aucune facture générée</td></tr>}</tbody></table>
      <p className="info">Le montant est calculé à partir des volumes intégrés entre deux mesures, au tarif saisi en MAD/m³.</p></section>}
  </div>
}

function ToursTable({ tours }) {
  return <table><thead><tr><th>Parcelle</th><th>Début</th><th>Fin</th><th>Alloué (L)</th><th>Utilisé (L)</th><th>Restant (L)</th></tr></thead><tbody>{tours.map((t) => <tr key={t.id}><td>{t.parcelle}</td><td>{fmt(t.debut)}</td><td>{fmt(t.fin)}</td><td>{nb(t.volume_alloue_l, 2)}</td><td>{nb(t.volume_utilise_l, 2)}</td><td>{nb(t.volume_restant_l, 2)}</td></tr>)}{tours.length === 0 && <tr><td colSpan="6">Aucun tour d'eau planifié</td></tr>}</tbody></table>
}
