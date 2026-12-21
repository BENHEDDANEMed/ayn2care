// Caméras des chambres, suivies en même temps. Le serveur détecte et alerte ; cette page ne fait que montrer.
import { ListVideo, LoaderCircle, Play, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { arreterSurveillance, demarrerSurveillance, imageVideo, listeVideos, surveillance } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { ETATS, Personne } from "../composants/Scene.jsx";
import { Carte, Panne, Segment } from "../composants/ui.jsx";
import { visibles } from "../lecture.js";
import { CLASSES, phrase, secondes, SURFACES } from "../textes.js";

const GRAVITE = ["alerte", "verification", "descente", "annule", "calme"];
const TONS = { calme: "", descente: "bg-ambre", verification: "bg-ambre", alerte: "bg-corail", annule: "bg-lavande" };

/** Phrase principale d'une chambre : la personne dans la situation la plus grave. */
export function situation(r) {
  if (!r || r.size === null) return ["calme", "En attente de la première image"];
  // au sol, le squelette se perd souvent : l'alerte reste affichée même sans personne visible
  if (!r.personnes.length && r.alerte) return ["alerte", "Chute détectée", phrase(r.alerte)];
  if (!r.personnes.length) return ["calme", "Aucune personne repérée"];
  const p = [...r.personnes].sort((a, b) => GRAVITE.indexOf(a.etat) - GRAVITE.indexOf(b.etat))[0];
  if (p.etat === "calme" && !r.pret) return ["calme", "Observation : le modèle a besoin de 3 secondes"];
  return [p.etat, { calme: "Rien à signaler", descente: "Descente rapide", verification: "Chute possible, on vérifie", alerte: "Chute détectée", annule: "Pas une chute" }[p.etat], p.raison && phrase(p.raison)];
}

/** Action du modèle quand tout est calme, sinon l'état. */
const etiquette = (p) => `${p.etat === "calme" && p.scores ? CLASSES[Object.keys(CLASSES).reduce((a, b) => (p.scores[b] > p.scores[a] ? b : a))] : ETATS[p.etat][0]}${SURFACES[p.surface] ? ` · ${SURFACES[p.surface][1]}` : ""}`;

const MAX = 12;
const DANGER = ["alerte", "verification", "descente"];
/** Chambres à montrer selon le filtre. Une alerte reste visible même si la personne ne bouge plus. */
export const FILTRES = { toutes: () => true, mouvement: (c) => c.mouvement, chute: (c) => DANGER.includes(situation(c)[0]) };

/** La vidéo est placée exactement à l'instant analysé : le squelette tombe sur la personne. */
function Video({ id, t }) {
  const v = useRef(null);
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let [actif, u] = [true, null];
    imageVideo(id).then((b) => { if (actif) setUrl(u = URL.createObjectURL(b)); }).catch(() => {});
    return () => { actif = false; if (u) URL.revokeObjectURL(u); };
  }, [id]);
  useEffect(() => { if (v.current && url) v.current.currentTime = t + 0.005; }, [t, url]);
  return url && <video ref={v} src={url} muted playsInline preload="auto" className="absolute inset-0 size-full object-contain" aria-hidden />;
}

function Chambre({ c, index }) {
  const [etat, titre, detail] = situation(c);
  const [w, h] = c.size ?? [320, 240];
  return (
    <Carte index={index} className={`carte flex flex-col gap-2 !p-3 ${TONS[etat]}`}>
      <div className="relative min-h-0 overflow-hidden rounded-xl bg-nuit aspect-[4/3]">
        {c.image && <Video id={c.video} t={c.t} />}
        <svg viewBox={`0 0 ${w} ${h}`} className="absolute inset-0 size-full" role="img" aria-label={`Caméra de la chambre ${c.chambre}`}>
          {c.personnes.map((p) => <Personne key={p.id} points={visibles(p.points)} largeur={Math.max(w, h)} etat={p.etat} texte={etiquette(p)} />)}
        </svg>
        <p className="absolute top-2.5 left-2.5 flex items-center gap-2 rounded-full bg-[#101a14]/85 px-3 py-1 text-[0.84rem] font-semibold text-white tabular-nums">
          {!c.fini && <span className="size-2.5 animate-pulse rounded-full bg-corail" />}{c.fini ? "Terminé" : c.size ? `EN DIRECT · ${secondes(c.t)}` : "Connexion…"}</p>
      </div>
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1 leading-tight">
          <p className="text-[0.9rem]">Chambre {c.chambre}{c.mouvement && " · en mouvement"}</p>
          <p className="truncate text-[1.05rem] font-bold tracking-tight">{titre}</p>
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
  const [filtre, setFiltre] = useState("toutes");
  const [videos, setVideos] = useState([]);
  const [choix, setChoix] = useState([]);
  useEffect(() => { listeVideos().then((r) => { setVideos(r.videos ?? []); setChoix(r.defaut ?? []); }).catch(() => {}); }, []);
  const basculer = (id) => setChoix((l) => (l.includes(id) ? l.filter((x) => x !== id) : [...l, id]));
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
  const nombre = (f) => chambres.filter(FILTRES[f]).length;
  const visiblesIci = chambres.filter(FILTRES[filtre]);
  return (
    <>
      <Titre titre="Chambres en direct" sousTitre="Toutes les caméras sont suivies en même temps. L'alerte part dès que la chute est confirmée.">
        <button type="button" className="bouton" disabled={envoi || (!mur?.active && !choix.length)} onClick={() => agir(mur?.active ? arreterSurveillance : () => demarrerSurveillance(choix))}>
          {envoi ? <LoaderCircle className="size-4.5 animate-spin" aria-hidden /> : mur?.active ? <Square className="size-4.5" aria-hidden /> : <Play className="size-4.5" aria-hidden />}
          {mur?.active ? "Arrêter" : chambres.length ? "Recommencer" : "Démarrer"}</button>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {!mur?.active && videos.length > 0 && (
        <details className="carte !py-3 shrink-0">
          <summary className="flex cursor-pointer items-center gap-2 font-semibold"><ListVideo className="size-4.5" aria-hidden />Choisir les vidéos : {choix.length} sur {MAX} au plus</summary>
          <fieldset className="mt-3 grid max-h-56 gap-x-4 gap-y-1.5 overflow-y-auto sm:grid-cols-2 vue:grid-cols-4">
            <legend className="sr-only">Une chambre par vidéo choisie</legend>
            {videos.map((v) => (
              <label key={v.id} className="flex items-center gap-2"><input type="checkbox" className="size-4.5 accent-sapin" checked={choix.includes(v.id)} disabled={!choix.includes(v.id) && choix.length >= MAX} onChange={() => basculer(v.id)} />
                <span className="truncate">{v.nom}{v.image ? "" : " (squelette)"}</span></label>))}
          </fieldset>
        </details>)}
      {chambres.length > 0 && <div className="shrink-0"><Segment nom="Chambres à montrer" options={{ toutes: `Toutes (${chambres.length})`, mouvement: `En mouvement (${nombre("mouvement")})`, chute: `Chute possible (${nombre("chute")})` }} valeur={filtre} onChange={setFiltre} /></div>}
      {chambres.length ? (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 vue:min-h-0 vue:flex-1 vue:auto-rows-max vue:grid-cols-4 vue:gap-3 vue:overflow-y-auto">
          {!visiblesIci.length && <p className="text-gris">Aucune chambre dans ce cas pour l'instant.</p>}
          {visiblesIci.map((c, i) => <Chambre key={c.chambre} c={c} index={i} />)}
        </div>
      ) : (
        <Carte className="carte grid min-h-64 place-content-center text-center text-gris vue:flex-1"><p>Démarrez pour suivre toutes les chambres.</p></Carte>)}
      <p className="px-1 text-[0.86rem] text-gris">Simulation : chaque caméra rejoue une vraie personne filmée (UR Fall, Le2i).{chambres.length > 0 && chambres.every((c) => c.test) && " Vrai test : chaque vidéo est jugée par un modèle qui ne l'a jamais vue. La pièce, elle, peut lui être connue (Le2i)."}</p>
    </>
  );
}
