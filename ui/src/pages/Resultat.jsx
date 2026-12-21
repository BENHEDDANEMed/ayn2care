// Analyse du mouvement : trois réponses, indicateurs, décision et lecteur, mouvements reconnus et moments à revoir, puis chaque étape et les détails techniques.
import { BedDouble, Circle, CircleCheck, LoaderCircle, Plus } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { analyse as lireAnalyse, chronologie } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import Etapes from "../composants/Etapes.jsx";
import Lecteur from "../composants/Lecteur.jsx";
import { Decision, Indicateurs, Moments, Mouvements } from "../composants/Mouvement.jsx";
import { Carte, Panne } from "../composants/ui.jsx";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { CLASSES, decimal, duree, erreurAnalyse, lieu, pourcent, secondes, troisReponses } from "../textes.js";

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

function Contenu({ id, a, chrono }) {
  const seuil = chrono.seuil_analyse ?? chrono.seuil; // le seuil qui a servi, même s'il a changé depuis
  const [t, setT] = useState(0);
  const [donnees, setDonnees] = useState(null);
  const [cible, setCible] = useState(null); // instant demandé par une carte de la page
  const lecteur = useRef(null);
  const aller = useCallback((s) => { setCible({ t: s }); lecteur.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }); }, []);
  const mesuree = donnees?.mesures && donnees.points.length > 0;
  const questions = ["Que s'est-il passé ?", "Qu'est-ce que cela veut dire ?", "Que faire ?"];
  return (
    <>
      {a.complete_s > 0 && <Panne>Clip très court ({secondes(a.duree_s)}) : le modèle attend 3 s, le début a été complété. Résultat à vérifier.</Panne>}
      {a.couverture_squelette < COUVERTURE_FAIBLE && <Panne>La personne a été peu visible ({pourcent(a.couverture_squelette)} des images), résultat à vérifier.</Panne>}
      <Carte className="carte-sapin halo shrink-0">
        <dl className="grid gap-6 p-2 vue:px-2 vue:py-0.5 md:grid-cols-3 md:pr-28">
          {troisReponses(a, chrono.evenements).map((r, i) => <div key={i}><dt className="text-brume">{questions[i]}</dt><dd className="mt-1 text-[1.4rem] leading-snug vue:text-[1.25rem] font-bold tracking-tight">{r}</dd></div>)}
        </dl>
      </Carte>
      {mesuree && <Indicateurs donnees={donnees} />}
      <div ref={lecteur} className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:h-[34rem] vue:shrink-0 vue:grid-cols-[minmax(0,1fr)_minmax(0,3.2fr)] vue:grid-rows-[minmax(0,1fr)] vue:gap-3">
        <Decision chrono={chrono} seuil={seuil} />
        <Lecteur key={id} id={id} chrono={chrono} seuil={seuil} onInstant={setT} onDonnees={setDonnees} cible={cible} />
      </div>
      <div className="grid shrink-0 grid-cols-[minmax(0,1fr)] gap-4 vue:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] vue:gap-3">
        <Mouvements chrono={chrono} t={t} aller={aller} />
        <Moments chrono={chrono} seuil={seuil} donnees={donnees} t={t} aller={aller} />
      </div>
      {mesuree && <Etapes donnees={donnees} chrono={chrono} seuil={seuil} t={t} />}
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
        if (e.injoignable || e.code === 401) minuteur = setTimeout(lire, 2000);
      }
    };
    lire();
    return () => { actif = false; clearTimeout(minuteur); };
  }, [id]);

  const { a, chrono, erreur } = vue;
  return (
    <>
      <Titre titre={a?.titre || "Résultat"} sousTitre={a ? lieu(a) : ""}>
        {chrono && a.chambre && <Link to={`/analyses/${id}/zones`} className="bouton bouton-clair"><BedDouble className="size-4.5" aria-hidden />{chrono.zones ? "Modifier les zones" : "Dessiner le lit et le sol"}</Link>}
        <Link to="/analyser" className="bouton"><Plus className="size-4.5" aria-hidden />Nouvelle analyse</Link>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {!a && !erreur && <p className="text-gris">Chargement…</p>}
      {a?.etat === "en_cours" && <Attente debut={analyses.find((x) => x.id === id)?.cree_le} />}
      {a?.etat === "erreur" && <Panne>{erreurAnalyse(a.erreur)[0]}<br /><span className="font-normal">{erreurAnalyse(a.erreur)[1]}</span></Panne>}
      {chrono && <Contenu id={id} a={a} chrono={chrono} />}
    </>
  );
}
