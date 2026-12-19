// Résultat d'une analyse : trois réponses, puis les deux regards, puis la courbe et les détails techniques.
import { Circle, CircleCheck, Eye, ListChecks, LoaderCircle, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { analyse as lireAnalyse, chronologie } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { Carte, EnTete, InfoBulle, Panne, Pastille } from "../composants/ui.jsx";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { CLASSES, decideSeul, decimal, duree, erreurAnalyse, lieu, phrase, pourcent, secondes, troisReponses } from "../textes.js";

// Choix d'AFFICHAGE, pas une mesure : sous 60 % d'images avec une personne visible, on demande de vérifier.
const COUVERTURE_FAIBLE = 0.6;

/** L'API ne dit pas où elle en est : on montre le temps écoulé, jamais un faux pourcentage. */
function Attente({ debut }) {
  const maintenant = useMaintenant();
  return (
    <Carte>
      <h2 className="text-xl font-bold">Analyse en cours{debut && ` depuis ${duree(maintenant - debut)}`}</h2>
      <ul className="mt-4 grid gap-3">
        <li className="flex gap-3"><CircleCheck className="size-6" aria-hidden />Fichier reçu</li>
        <li className="flex gap-3 font-semibold"><LoaderCircle className="size-6 animate-spin" aria-hidden />Analyse du squelette et du mouvement</li>
        <li className="flex gap-3 text-gris"><Circle className="size-6" aria-hidden />Résultat</li>
      </ul>
    </Carte>
  );
}

/** L'idée du projet : le modèle s'inquiète, puis les règles vérifient. Les deux cartes sont côte à côte. */
function DeuxRegards({ chrono, seuil }) {
  const p = chrono.courbe.length ? Math.max(...chrono.courbe.map((c) => c.probas.chute)) : null;
  return (
    <div className="grid gap-4 md:max-vue:grid-cols-2 vue:gap-3">
      <Carte index={1}>
        <EnTete titre={<span className="flex items-center gap-2"><Eye className="size-5" aria-hidden />Premier regard : le modèle</span>} />
        {p === null ? <p className="mt-3">Vidéo trop courte ou personne trop peu visible : le modèle n'a rien pu analyser.</p> : (
          <>
            <p className="chiffres mt-1 text-[2.3rem] leading-tight font-bold">{pourcent(p)}</p>
            <p className="text-gris">P(chute) la plus haute · seuil {pourcent(seuil)}</p>
            <p className="mt-2">{p >= seuil ? "La descente ressemble à une chute." : "Le modèle n'a rien signalé."}</p>
          </>)}
      </Carte>
      <Carte index={2}>
        <EnTete titre={<span className="flex items-center gap-2"><ListChecks className="size-5" aria-hidden />Second regard : les règles</span>} />
        {!chrono.evenements.length && <p className="mt-3">Aucune descente à vérifier.</p>}
        {chrono.evenements.map((e) => (
          <div key={e.id} className="mt-3">
            {/* ici c'est la décision qui compte ; le suivi de l'alerte est sur la page Alertes */}
            <Pastille etat={e.statut} />
            <p className="mt-2">{decideSeul(e) && <b>Décidé par le second regard. </b>}{phrase(e.raison)}</p>
            <p className="text-gris">Décidé à {secondes(e.t_alerte_s)} dans la vidéo</p>
          </div>
        ))}
      </Carte>
    </div>
  );
}

/** Traits droits entre les points réels : pas de lissage, donc rien d'inventé entre deux fenêtres. */
function CourbeChute({ chrono, seuil }) {
  return (
    <Carte index={3} className="carte flex min-w-0 flex-col">
      <EnTete titre="Ce que le modèle a vu, seconde par seconde" sousTitre="P(chute) par fenêtre · zone colorée : la descente · trait : la décision" />
      <div className="mt-3 h-72 vue:h-auto vue:min-h-44 vue:flex-1" role="img" aria-label={`Probabilité de chute pendant la vidéo, seuil ${pourcent(seuil)}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chrono.courbe.map((c) => ({ t: c.t, p: c.probas.chute }))} margin={{ top: 22, right: 20, left: 0, bottom: 4 }}>
            <CartesianGrid vertical={false} stroke="#e6e9de" />
            {chrono.evenements.map((e) => (
              // une descente d'une seule fenêtre reste visible
              <ReferenceArea key={`z${e.id}`} x1={e.debut_s} x2={Math.max(e.fin_s, e.debut_s + 0.3)} fill={e.statut === "annule" ? "#b6a8fc" : "#c5f037"} fillOpacity={0.5} />))}
            <XAxis dataKey="t" type="number" domain={[0, chrono.duree_s]} tickFormatter={(v) => `${decimal(v, 0)} s`} tickCount={9} axisLine={false} tickLine={false} />
            <YAxis domain={[0, 1]} ticks={[0, 0.5, 1]} tickFormatter={pourcent} axisLine={false} tickLine={false} />
            <ReferenceLine y={seuil} stroke="#5c655f" strokeDasharray="6 5" label={{ value: `seuil ${pourcent(seuil)}`, position: "insideBottomRight", fill: "#5c655f", fontSize: 14 }} />
            {chrono.evenements.map((e) => (
              <ReferenceLine key={`d${e.id}`} x={e.t_alerte_s} stroke="#0d392a" strokeWidth={2}
                label={{ value: e.statut === "annule" ? "alerte annulée" : "alerte décidée", position: "top", fill: "#0d392a", fontSize: 14, fontWeight: 700 }} />))}
            <Tooltip content={<InfoBulle rendu={(c) => <>{secondes(c.t)} · P(chute) <b>{pourcent(c.p)}</b></>} />} />
            <Line dataKey="p" type="linear" stroke="#0d392a" strokeWidth={3} dot={{ r: 3.5, fill: "#0d392a" }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Carte>
  );
}

function Details({ a, chrono }) {
  const absent = "pas encore disponible";
  const lignes = [
    ["Moteur", a.modele?.version ?? absent], ["Empreinte SHA-256", a.modele?.sha256 ?? absent],
    ["Seuil utilisé pour cette analyse", chrono.seuil_analyse == null ? "non enregistré (analyse ancienne)" : decimal(chrono.seuil_analyse)],
    ["Seuil actuel", decimal(chrono.seuil)], ["Couverture du squelette", pourcent(a.couverture_squelette)], ["Durée analysée", secondes(a.duree_s)],
    ["Si ce n'était pas une chute, ce serait", CLASSES[a.classe_la_plus_proche_sinon] ?? "sans objet"], ["Raison technique", a.explication.join(" ; ")],
  ];
  return (
    <details className="carte shrink-0 p-5 vue:px-4 vue:py-3">
      <summary className="min-h-6 font-bold">Détails pour l'évaluateur</summary>
      <dl className="mt-3 divide-y divide-ligne">
        {lignes.map(([nom, v]) => <div key={nom} className="grid gap-x-4 py-2 sm:grid-cols-[20rem_1fr]"><dt className="text-gris">{nom}</dt><dd className="break-words">{v}</dd></div>)}
      </dl>
    </details>
  );
}

function Contenu({ a, chrono }) {
  const seuil = chrono.seuil_analyse ?? chrono.seuil; // le seuil qui a servi, même s'il a changé depuis
  const questions = ["Que s'est-il passé ?", "Qu'est-ce que cela veut dire ?", "Que faire ?"];
  return (
    <>
      {a.couverture_squelette < COUVERTURE_FAIBLE && <Panne>La personne a été peu visible ({pourcent(a.couverture_squelette)} des images), résultat à vérifier.</Panne>}
      <Carte className="carte-sapin halo shrink-0">
        <dl className="grid gap-6 p-2 vue:px-2 vue:py-0.5 md:grid-cols-3 md:pr-28">
          {troisReponses(a, chrono.evenements).map((r, i) => <div key={i}><dt className="text-brume">{questions[i]}</dt><dd className="mt-1 text-[1.4rem] leading-snug vue:text-[1.25rem] font-bold tracking-tight">{r}</dd></div>)}
        </dl>
      </Carte>
      <div className={`grid grid-cols-[minmax(0,1fr)] gap-4 vue:flex-1 vue:gap-3 ${chrono.courbe.length ? "vue:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]" : ""}`}>
        <DeuxRegards chrono={chrono} seuil={seuil} />
        {chrono.courbe.length > 0 && <CourbeChute chrono={chrono} seuil={seuil} />}
      </div>
      <Details a={a} chrono={chrono} />
    </>
  );
}

export default function Resultat() {
  const { id } = useParams();
  const { analyses } = useDonnees();
  const [vue, setVue] = useState({ a: null, chrono: null, erreur: null });

  // interroge l'API chaque seconde tant que l'analyse tourne, puis lit la chronologie une seule fois
  useEffect(() => {
    let minuteur;
    let actif = true;
    setVue({ a: null, chrono: null, erreur: null });
    const lire = async () => {
      try {
        const a = await lireAnalyse(id);
        const chrono = a.etat === "termine" ? await chronologie(id) : null;
        if (!actif) return;
        setVue({ a, chrono, erreur: null });
        if (a.etat === "en_cours") minuteur = setTimeout(lire, 1000);
      } catch (e) {
        if (!actif) return;
        setVue((v) => ({ ...v, erreur: e.code === 404 ? "Cette analyse n'existe pas." : e.message }));
        if (e.injoignable) minuteur = setTimeout(lire, 2000);
      }
    };
    lire();
    return () => { actif = false; clearTimeout(minuteur); };
  }, [id]);

  const { a, chrono, erreur } = vue;
  return (
    <>
      <Titre titre={a?.titre || "Résultat"} sousTitre={a ? lieu(a) : ""}>
        <Link to="/analyser" className="bouton"><Plus className="size-4.5" aria-hidden />Nouvelle analyse</Link>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {!a && !erreur && <p className="text-gris">Chargement…</p>}
      {a?.etat === "en_cours" && <Attente debut={analyses.find((x) => x.id === id)?.cree_le} />}
      {a?.etat === "erreur" && <Panne>{erreurAnalyse(a.erreur)[0]}<br /><span className="font-normal">{erreurAnalyse(a.erreur)[1]}</span></Panne>}
      {chrono && <Contenu a={a} chrono={chrono} />}
    </>
  );
}
