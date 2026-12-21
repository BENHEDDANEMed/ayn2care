// Caméras des chambres, suivies en même temps. Le serveur détecte et alerte ; cette page ne fait que montrer.
import { LoaderCircle, Play, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { arreterSurveillance, demarrerSurveillance, surveillance } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { ETATS, Personne } from "../composants/Scene.jsx";
import { Carte, Panne } from "../composants/ui.jsx";
import { visibles } from "../lecture.js";
import { CLASSES, phrase, secondes, SURFACES } from "../textes.js";

const GRAVITE = ["alerte", "verification", "descente", "annule", "calme"];
const TONS = { calme: "", descente: "bg-ambre", verification: "bg-ambre", alerte: "bg-corail", annule: "bg-lavande" };

/** Phrase principale d'une chambre : la personne dans la situation la plus grave. */
export function situation(r) {
  if (!r) return ["calme", "En attente de la première image"];
  if (!r.personnes.length) return ["calme", "Personne dans l'image"];
  const p = [...r.personnes].sort((a, b) => GRAVITE.indexOf(a.etat) - GRAVITE.indexOf(b.etat))[0];
  if (p.etat === "calme" && !r.pret) return ["calme", "Observation : le modèle a besoin de 3 secondes"];
  return [p.etat, { calme: "Rien à signaler", descente: "Descente rapide", verification: "Chute possible, on vérifie", alerte: "Chute détectée", annule: "Pas une chute" }[p.etat], p.raison && phrase(p.raison)];
}

/** Action du modèle quand tout est calme, sinon l'état. */
const etiquette = (p) => `${p.etat === "calme" && p.scores ? CLASSES[Object.keys(CLASSES).reduce((a, b) => (p.scores[b] > p.scores[a] ? b : a))] : ETATS[p.etat][0]}${SURFACES[p.surface] ? ` · ${SURFACES[p.surface][1]}` : ""}`;

function Chambre({ c, index }) {
  const [etat, titre, detail] = situation(c);
  const [w, h] = c.size ?? [320, 240];
  return (
    <Carte index={index} className={`carte flex flex-col gap-2 vue:min-h-0 ${TONS[etat]}`}>
      <div className="relative min-h-0 overflow-hidden rounded-xl bg-nuit pile:aspect-[4/3] vue:flex-1">
        <svg viewBox={`0 0 ${w} ${h}`} className="absolute inset-0 size-full" role="img" aria-label={`Caméra de la chambre ${c.chambre}`}>
          {c.personnes.map((p) => <Personne key={p.id} points={visibles(p.points)} largeur={Math.max(w, h)} etat={p.etat} texte={etiquette(p)} />)}
        </svg>
        <p className="absolute top-2.5 left-2.5 flex items-center gap-2 rounded-full bg-[#101a14]/85 px-3 py-1 text-[0.84rem] font-semibold text-white tabular-nums">
          {!c.fini && <span className="size-2.5 animate-pulse rounded-full bg-corail" />}{c.fini ? "Fin de l'enregistrement" : `EN DIRECT · ${secondes(c.t)}`}</p>
      </div>
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1 leading-tight">
          <p className="text-[0.9rem]">Chambre {c.chambre}</p>
          <p className="truncate text-[1.15rem] font-bold tracking-tight">{titre}</p>
          {detail && <p className="truncate text-[0.9rem]">{detail}</p>}
        </div>
        {c.fini && <Link to={`/analyses/${c.analysis_id}`} className="bouton bouton-clair !px-4">Revoir</Link>}
      </div>
    </Carte>
  );
}

export default function Direct() {
  const [mur, setMur] = useState(null);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState(null);
  useEffect(() => {
    let [actif, minuterie] = [true, null];
    // la demande suivante part après la réponse : aucune file ne se forme
    const lire = async () => {
      let pause = 1000;
      try {
        const m = await surveillance();
        if (!actif) return;
        setMur(m);
        if (m.active) pause = 100;
      } catch { /* la barre du haut dit déjà que l'API ne répond pas */ }
      if (actif) minuterie = setTimeout(lire, pause);
    };
    lire();
    return () => { actif = false; clearTimeout(minuterie); };
  }, []);
  const agir = async (action) => {
    setEnvoi(true); setErreur(null);
    try { setMur(await action()); } catch (e) { setErreur(e.message); }
    setEnvoi(false);
  };
  const chambres = mur?.chambres ?? [];
  return (
    <>
      <Titre titre="Chambres en direct" sousTitre="Toutes les caméras sont suivies en même temps. L'alerte part dès que la chute est confirmée.">
        <button type="button" className="bouton" disabled={envoi} onClick={() => agir(mur?.active ? arreterSurveillance : demarrerSurveillance)}>
          {envoi ? <LoaderCircle className="size-4.5 animate-spin" aria-hidden /> : mur?.active ? <Square className="size-4.5" aria-hidden /> : <Play className="size-4.5" aria-hidden />}
          {mur?.active ? "Arrêter" : chambres.length ? "Recommencer" : "Démarrer"}</button>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {chambres.length ? (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 vue:min-h-0 vue:flex-1 vue:auto-rows-fr vue:gap-3">
          {chambres.map((c, i) => <Chambre key={c.chambre} c={c} index={i} />)}
        </div>
      ) : (
        <Carte className="carte grid min-h-64 place-content-center text-center text-gris vue:flex-1"><p>Démarrez pour suivre les quatre chambres.</p></Carte>)}
      <p className="px-1 text-[0.86rem] text-gris">Simulation : chaque caméra rejoue une vraie personne filmée (Le2i). L'image n'est pas montrée, seul le squelette l'est.</p>
    </>
  );
}
