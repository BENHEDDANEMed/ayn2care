// Résultat d'une analyse : la vidéo et sa frise, le verdict à droite, puis cinq onglets qui expliquent l'instant affiché.
import { BedDouble, Check, Circle, CircleCheck, LoaderCircle, Plus, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ordonner } from "../analyse.js";
import { analyse as lireAnalyse, chronologie } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import Lecteur from "../composants/Lecteur.jsx";
import Onglets from "../composants/Onglets.jsx";
import { Carte, Panne, Pastille } from "../composants/ui.jsx";
import Verdict from "../composants/Verdict.jsx";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { duree, erreurAnalyse, estOuverte, etatEvenement, heure, lieu, pourcent, secondes } from "../textes.js";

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

function Contenu({ id, a, chrono: brut }) {
  const chrono = useMemo(() => ({ ...brut, evenements: ordonner(brut.evenements) }), [brut]);
  const { evenements } = useDonnees();
  const seuil = chrono.seuil_analyse ?? chrono.seuil; // le seuil qui a servi, même s'il a changé depuis
  const [t, setT] = useState(0);
  const [donnees, setDonnees] = useState(null);
  const vivants = chrono.evenements.map((e) => evenements?.find((x) => x.id === e.id) ?? e); // l'état de l'alerte change, pas l'analyse
  return (
    <>
      {a.complete_s > 0 && <Panne>Clip très court ({secondes(a.duree_s)}) : le modèle attend 3 s, le début a été complété. Résultat à vérifier.</Panne>}
      {a.couverture_squelette < COUVERTURE_FAIBLE && <Panne>La personne a été peu visible ({pourcent(a.couverture_squelette)} des images), résultat à vérifier.</Panne>}
      {/* vue unique : la vidéo (4:3) remplit sa colonne, tout le reste tient à côté. Trop basse, la page défile plutôt que d'écraser la vidéo. */}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-[38rem] bas:min-h-[31rem] vue:flex-1 vue:grid-cols-[minmax(0,46fr)_minmax(0,54fr)] vue:grid-rows-[minmax(0,1fr)] vue:gap-3">
        <Lecteur key={id} id={id} chrono={chrono} seuil={seuil} onInstant={setT} onDonnees={setDonnees} />
        <div className="min-w-0 pile:contents vue:flex vue:min-h-0 vue:flex-col vue:gap-3">
          <Verdict a={a} chrono={chrono} seuil={seuil} evenements={vivants} />
          <Onglets a={a} chrono={chrono} donnees={donnees} seuil={seuil} t={t} />
        </div>
      </div>
    </>
  );
}

/** Chambre, état de l'alerte et heure réelle. */
function EnTetePage({ a, chrono, debut }) {
  const { evenements } = useDonnees();
  const alerte = evenements?.filter((e) => e.analyse_id === a.analysis_id).sort((x, y) => estOuverte(y) - estOuverte(x) || y.id - x.id)[0] ?? chrono?.evenements[0];
  const heures = alerte?.alerte_le ? `alerte à ${heure(alerte.alerte_le, true)}` : debut ? `analysée à ${heure(debut, true)}` : null;
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {alerte ? <Pastille etat={etatEvenement(alerte)} /> : a.verdict === "pas_de_chute" ? <span className="puce"><Check className="size-3.5" aria-hidden />Pas de chute</span>
        : a.verdict === "analyse_impossible" && <span className="puce !bg-ambre !text-encre"><TriangleAlert className="size-3.5" aria-hidden />Non analysée</span>}
      <span>{[a.chambre && a.titre, heures].filter(Boolean).join(" · ")}</span>
    </span>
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
  const debut = analyses.find((x) => x.id === id)?.cree_le;
  return (
    <>
      <Titre titre={(a?.chambre ? lieu(a) : a?.titre) || "Résultat"} sousTitre={a ? <EnTetePage a={a} chrono={chrono} debut={debut} /> : ""}>
        {chrono && a.chambre && <Link to={`/analyses/${id}/zones`} className="bouton bouton-clair"><BedDouble className="size-4.5" aria-hidden />{chrono.zones ? "Modifier les zones" : "Dessiner le lit et le sol"}</Link>}
        <Link to="/analyser" className="bouton"><Plus className="size-4.5" aria-hidden />Nouvelle analyse</Link>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {!a && !erreur && <p className="text-gris">Chargement…</p>}
      {a?.etat === "en_cours" && <Attente debut={debut} />}
      {a?.etat === "erreur" && <Panne>{erreurAnalyse(a.erreur)[0]}<br /><span className="font-normal">{erreurAnalyse(a.erreur)[1]}</span></Panne>}
      {chrono && <Contenu id={id} a={a} chrono={chrono} />}
    </>
  );
}
