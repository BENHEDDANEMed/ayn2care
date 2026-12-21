// Lecteur synchronisé : vidéo, squelette et frise du score commandés par une seule tête de lecture.
import { Eye, EyeOff, Film, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { reperes as momentsCles, voisins } from "../analyse.js";
import { imageVideo, squelette as lireSquelette, versMp4 } from "../api.js";
import { actionA, cadre, etape, garderVideo, pose, videoDe } from "../lecture.js";
import { CLASSES, secondes } from "../textes.js";
import { parProfondeur, Zone } from "./Plan.jsx";
import Frise from "./Frise.jsx";
import { ETATS, Personne } from "./Scene.jsx";
import { Carte, Segment } from "./ui.jsx";

const PAS_CLAVIER = 0.5; // secondes par appui sur une flèche
const DANS_L_IMAGE = 0.005; // au bord exact d'une image, le navigateur montrerait parfois la précédente
const COULEURS = { calme: "bg-piste text-encre", suspect: "bg-ambre text-encre", confirme: "bg-corail text-encre", annule: "bg-lavande text-encre" };

/** L'instant affiché. Avec une vidéo, c'est elle qui donne l'heure ; sinon, l'horloge du navigateur. */
function useLecture(duree, fps, depart, vitesse) {
  const video = useRef(null);
  const exact = useRef(depart);
  const [t, setT] = useState(depart);
  const [joue, setJoue] = useState(false);
  const [rejoue, setRejoue] = useState(false); // false : résultat complet ; true : on revit la scène, sans montrer la suite

  const placer = useCallback((v) => {
    exact.current = Math.min(duree, Math.max(0, v));
    setT(Math.floor(exact.current * fps + 1e-6) / fps); // une mise à jour par image du squelette suffit
  }, [duree, fps]);
  const aller = useCallback((v) => {
    placer(v);
    if (video.current) video.current.currentTime = exact.current + DANS_L_IMAGE;
    setRejoue(true);
  }, [placer]);
  const basculer = useCallback(() => {
    if (!joue) aller(!rejoue || exact.current >= duree - 1 / fps ? 0 : exact.current);
    setJoue(!joue);
  }, [joue, rejoue, duree, fps, aller]);

  useEffect(() => {
    if (!joue) return undefined;
    const v = video.current;
    v?.play()?.catch(() => {});
    let avant = performance.now();
    let id = requestAnimationFrame(function suivre(maintenant) {
      const ecart = Math.min(0.25, Math.max(0, maintenant - avant) / 1000); // onglet mis de côté : pas de saut au retour
      avant = maintenant;
      // vidéo arrivée après le départ : l'horloge du navigateur garde l'heure jusqu'à ce qu'elle joue
      placer(video.current && !video.current.paused ? video.current.currentTime : exact.current + ecart * vitesse);
      if (exact.current >= duree || video.current?.ended) { placer(duree); setJoue(false); } else id = requestAnimationFrame(suivre);
    });
    return () => { cancelAnimationFrame(id); v?.pause(); };
  }, [joue, duree, placer, vitesse]);
  useEffect(() => { if (video.current) video.current.playbackRate = vitesse; }, [vitesse]);

  return { video, t, joue, rejoue, aller, basculer };
}

/** Le squelette est dessiné SUR la vidéo ; sans vidéo, sur un fond bleu nuit. `raison` : pourquoi il n'y a pas de vidéo, ou ce qu'il faut vérifier. */
function Scene({ donnees, chrono, etat, t, raison, children }) {
  const boite = useMemo(() => cadre(donnees), [donnees]);
  const points = pose(donnees, t);
  const perdu = points.every((p) => !p);
  const largeur = Math.max(boite[2], boite[3]);
  const [mot, teinte] = ETATS[etat.etat];
  const action = etat.etat === "calme" ? CLASSES[actionA(chrono.courbe, t)] : mot;
  return (
    <div className="relative min-h-0 min-w-0 overflow-hidden rounded-xl bg-nuit pile:aspect-[4/3] vue:flex-1">
      {children}
      <svg viewBox={boite.join(" ")} className="absolute inset-0 size-full" role="img" aria-label={perdu ? "Squelette perdu" : `Squelette de la personne à ${secondes(t)}`}>
        {parProfondeur(chrono.zones ?? []).map((s) => <Zone key={s.i} s={s} unite={largeur / 100} />)}
        <Personne points={points} largeur={largeur} etat={etat.etat} cadre={false} />
      </svg>
      <div className="absolute inset-x-2.5 top-2.5 flex flex-wrap items-start justify-between gap-2">
        <p className="flex items-center gap-2 rounded-full bg-sapin px-3.5 py-1.5 font-bold text-white"><span className="size-2.5 rounded-full" style={{ background: teinte }} aria-hidden />{action ?? "Pas encore de score"}</p>
        <p role="status" className={`rounded-full px-3.5 py-1.5 font-semibold ${COULEURS[etat.etat]}`}>{etat.texte}</p>
      </div>
      {(perdu || raison) && (
        <div className="absolute inset-x-2.5 bottom-2.5 flex flex-col items-center gap-2 text-center">
          {perdu && <p className="rounded-full bg-[#101a14]/85 px-4 py-1.5 font-bold text-white">Squelette perdu</p>}
          {raison && <p className="rounded-xl bg-[#101a14]/85 px-4 py-1.5 text-[0.92rem] text-white">{raison}</p>}
        </div>)}
    </div>
  );
}

function Commandes({ id, donnees, chrono, seuil, onInstant }) {
  const [video, setVideo] = useState(() => videoDe(id));
  const duree = chrono.duree_s;
  const alerte = chrono.evenements[0]?.t_alerte_s;
  const [vitesse, setVitesse] = useState(1);
  const l = useLecture(duree, donnees.fps, alerte ?? duree, vitesse); // au repos : l'instant de la décision, ou la fin s'il n'y en a pas
  const [duProjet, setDuProjet] = useState(false); // enregistrement déjà rangé sur ce poste, pas une vidéo envoyée
  useEffect(() => {
    let actif = true;
    if (!videoDe(id) && donnees.video)
      imageVideo(donnees.video).then((f) => { if (actif) { setDuProjet(true); setVideo((v) => v ?? f); } }).catch(() => {}); // sans elle : squelette seul
    return () => { actif = false; };
  }, [id, donnees.video]);
  const [masquee, setMasquee] = useState(false);
  const [illisible, setIllisible] = useState(false);
  const [autre, setAutre] = useState(false); // la durée ne correspond pas : sans doute une autre vidéo
  const choisir = (f) => { garderVideo(id, f); setIllisible(false); setAutre(false); setMasquee(false); setDuProjet(false); setVideo(f); };
  // beaucoup d'AVI ne se lisent pas dans un navigateur : le serveur en renvoie une copie MP4, une seule tentative
  const [conversion, setConversion] = useState(false);
  const refuser = async () => {
    if (conversion || video.type === "video/mp4") { setIllisible(true); return; }
    setConversion(true);
    try { choisir(await versMp4(video)); } catch { setIllisible(true); }
    setConversion(false);
  };
  // lue depuis le disque, pas chargée en entier. Créée dans l'effet qui la libère : en développement, React lance
  // les effets deux fois, et une adresse créée une seule fois (useMemo) serait libérée avant d'être lue.
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!video) return undefined;
    const u = URL.createObjectURL(video);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [video]);
  const avecVideo = url && !illisible && !conversion;
  const e = etape(chrono, seuil, l.t);

  // espace et flèches partout sur la page, sauf dans un champ ou sur un bouton qui ont déjà leur usage
  const { aller, basculer, t } = l;
  useEffect(() => { onInstant?.(t); }, [onInstant, t]);
  useEffect(() => {
    const touche = (ev) => {
      if (ev.ctrlKey || ev.altKey || ev.metaKey) return;
      const curseur = ev.target.type === "range";
      if (!curseur && ev.target.closest?.("input, textarea, select, button, a, summary")) return;
      const action = { " ": basculer, ArrowLeft: () => aller(t - PAS_CLAVIER), ArrowRight: () => aller(t + PAS_CLAVIER) }[ev.key];
      if (action) { ev.preventDefault(); action(); }
    };
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [aller, basculer, t]);

  const reperes = useMemo(() => momentsCles(chrono, seuil), [chrono, seuil]);
  const { avant, apres } = voisins(reperes, t);
  const raison = conversion ? "Préparation de la vidéo pour ce navigateur…"
    : autre ? "La durée est différente : est-ce bien la vidéo analysée ?"
      : illisible ? "Vidéo illisible dans ce navigateur : squelette seul."
        : !avecVideo ? "Squelette seul : la vidéo n'est jamais conservée." : null;
  return (
    <>
      <h2 className="sr-only">Revoir la scène</h2>
      <Scene donnees={donnees} chrono={chrono} etat={e} t={t} raison={raison}>
        {avecVideo && <video ref={l.video} src={url} muted playsInline preload="auto" onError={refuser} aria-label="Vidéo de la scène"
          onLoadedMetadata={(ev) => { const v = ev.currentTarget; setAutre(Math.abs(v.duration - duree) > 1); v.playbackRate = vitesse; v.currentTime = t + DANS_L_IMAGE; if (l.joue) v.play()?.catch(() => {}); }}
          className={`absolute inset-0 size-full object-contain ${masquee ? "opacity-0" : ""}`} />}
      </Scene>
      <Frise chrono={chrono} seuil={seuil} reperes={reperes} t={t} pas={1 / donnees.fps} aller={aller} />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button type="button" className="bouton bouton-clair size-11 !p-0" disabled={avant === null} onClick={() => aller(avant)} aria-label="Moment clé précédent" title="Moment clé précédent"><SkipBack className="size-4.5" aria-hidden /></button>
        <button type="button" className="bouton" onClick={basculer}>{l.joue ? <Pause className="size-4.5" aria-hidden /> : <Play className="size-4.5" aria-hidden />}{l.joue ? "Pause" : "Lire"}</button>
        <button type="button" className="bouton bouton-clair size-11 !p-0" disabled={apres === null} onClick={() => aller(apres)} aria-label="Moment clé suivant" title="Moment clé suivant"><SkipForward className="size-4.5" aria-hidden /></button>
        <Segment nom="Vitesse de lecture" options={{ lente: "0,5×", normale: "1×" }} valeur={vitesse === 1 ? "normale" : "lente"} onChange={(v) => setVitesse(v === "lente" ? 0.5 : 1)} />
        <span className="ml-1 whitespace-nowrap tabular-nums">{secondes(t)} / {secondes(duree)}</span>
        {!avecVideo && !conversion && <label className="bouton bouton-clair cursor-pointer has-focus-visible:outline-3 has-focus-visible:outline-encre sm:ml-auto"><Film className="size-4.5" aria-hidden />Rouvrir la vidéo
          <input type="file" accept=".mp4,.avi,.mov,.mkv" className="sr-only" onChange={(ev) => ev.target.files[0] && choisir(ev.target.files[0])} /></label>}
        {avecVideo && <button type="button" className="bouton bouton-clair sm:ml-auto" onClick={() => setMasquee(!masquee)}>
          {masquee ? <Eye className="size-4.5" aria-hidden /> : <EyeOff className="size-4.5" aria-hidden />}{masquee ? "Montrer la vidéo" : "Masquer la vidéo"}</button>}
      </div>
    </>
  );
}

/** `onInstant(t)` et `onDonnees(squelette)` : pour expliquer ailleurs dans la page l'instant affiché ici. */
export default function Lecteur({ id, chrono, seuil, onInstant, onDonnees }) {
  const [donnees, setDonnees] = useState(null);
  const [erreur, setErreur] = useState(null);
  useEffect(() => {
    let actif = true;
    lireSquelette(id).then((d) => { if (actif) { setDonnees(d); onDonnees?.(d); } }).catch((e) => actif && setErreur(e.message));
    return () => { actif = false; };
  }, [id, onDonnees]);
  return (
    <Carte index={3} className="carte flex min-w-0 flex-col vue:min-h-0 vue:!p-3">
      {donnees?.points?.length ? <Commandes id={id} donnees={donnees} chrono={chrono} seuil={seuil} onInstant={onInstant} />
        : <p className="text-gris">{erreur ? `Relecture impossible : ${erreur}` : donnees ? "Aucune image à revoir." : "Chargement du squelette…"}</p>}
    </Carte>
  );
}
