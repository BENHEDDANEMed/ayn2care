// Lecteur synchronisé : vidéo, squelette et courbe (score, inclinaison ou descente) commandés par une seule tête de lecture.
import { Eye, EyeOff, Film, Pause, Play } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { imageVideo, squelette as lireSquelette, versMp4 } from "../api.js";
import { actionA, cadre, etape, garderVideo, pose, videoDe } from "../lecture.js";
import { CLASSES, decimal, score, secondes } from "../textes.js";
import { parProfondeur, Zone } from "./Plan.jsx";
import { Personne } from "./Scene.jsx";
import { Carte, EnTete, InfoBulle, Segment } from "./ui.jsx";

const PAS_CLAVIER = 0.5; // secondes par appui sur une flèche
const DANS_L_IMAGE = 0.005; // au bord exact d'une image, le navigateur montrerait parfois la précédente
const COULEURS = { calme: "bg-piste text-encre", suspect: "bg-ambre text-encre", confirme: "bg-corail text-encre", annule: "bg-lavande text-encre" };

/** L'instant affiché. Avec une vidéo, c'est elle qui donne l'heure ; sinon, l'horloge du navigateur. */
function useLecture(duree, fps, depart) {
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
      placer(video.current && !video.current.paused ? video.current.currentTime : exact.current + ecart);
      if (exact.current >= duree || video.current?.ended) { placer(duree); setJoue(false); } else id = requestAnimationFrame(suivre);
    });
    return () => { cancelAnimationFrame(id); v?.pause(); };
  }, [joue, duree, placer]);

  return { video, t, joue, rejoue, aller, basculer };
}

/** Le squelette est dessiné SUR la vidéo ; sans vidéo, sur un fond bleu nuit. */
function Scene({ donnees, chrono, etat, t, children }) {
  const boite = useMemo(() => cadre(donnees), [donnees]);
  const points = pose(donnees, t);
  const perdu = points.every((p) => !p);
  const largeur = Math.max(boite[2], boite[3]);
  const action = actionA(chrono.courbe, t);
  return (
    <div className="relative min-h-0 min-w-0 overflow-hidden rounded-xl bg-nuit pile:aspect-[4/3] vue:flex-1">
      {children}
      <svg viewBox={boite.join(" ")} className="absolute inset-0 size-full" role="img" aria-label={perdu ? "Squelette perdu" : `Squelette de la personne à ${secondes(t)}`}>
        {parProfondeur(chrono.zones ?? []).map((s) => <Zone key={s.i} s={s} unite={largeur / 100} />)}
        <Personne points={points} largeur={largeur} etat={etat} texte={etat === "calme" ? CLASSES[action] : undefined} />
      </svg>
      {perdu && <p className="absolute inset-x-0 bottom-3 mx-auto w-fit rounded-full bg-[#101a14]/85 px-4 py-1.5 font-bold text-white">Squelette perdu</p>}
    </div>
  );
}

// Une seule courbe à la fois, chacune avec sa règle : jamais deux échelles sur le même graphique.
const COURBES = {
  score: { nom: "Score", titre: "Score de chute du modèle", ecrire: score, regle: (s) => [s, `seuil ${score(s)}`], domaine: () => [0, 1], pas: 0.5 },
  angle: { nom: "Inclinaison", titre: "Inclinaison du tronc", ecrire: (v) => `${Math.round(v)}°`, regle: (_, r) => [r.angle_droit, `droit sous ${r.angle_droit}°`],
    domaine: (m) => [0, Math.max(90, Math.ceil(m / 30) * 30)], pas: 30 },
  descente: { nom: "Descente", titre: "Descente du bassin (en troncs)", ecrire: (v) => decimal(v, 1), regle: (_, r) => [r.descente_sol, `au sol dès ${decimal(r.descente_sol, 1)}`],
    domaine: (m) => [0, Math.max(1.5, Math.ceil(m * 2) / 2)], pas: 0.5 },
};

/** Traits droits entre les points réels : pas de lissage. En relecture, rien n'est montré avant d'être connu (`t_dispo` pour le score). */
function CourbeTemps({ chrono, donnees, seuil, t, rejoue, aller }) {
  const [choix, setChoix] = useState("score");
  const { mesures, fps } = donnees;
  const c = COURBES[choix];
  const points = useMemo(() => (choix === "score" ? chrono.courbe.map((x) => ({ t: x.t, connu: x.t_dispo, v: x.probas.chute }))
    : mesures[choix].map((v, i) => ({ t: i / fps, connu: i / fps, v: v === null ? null : Math.max(0, v) }))), [choix, chrono, mesures, fps]);
  const connus = rejoue ? points.filter((x) => x.connu <= t + 1e-6).length : points.length;
  const serie = useMemo(() => points.map((x, i) => ({ ...x, p: i < connus ? x.v : null, axe: 0 })), [points, connus]);
  const domaine = useMemo(() => c.domaine(Math.max(0, ...points.map((x) => x.v ?? 0))), [c, points]);
  const decides = chrono.evenements.filter((e) => !rejoue || e.t_alerte_s <= t);
  const [regle, nomRegle] = c.regle(seuil, mesures?.regles);
  return (
    <div className="flex min-h-0 min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">{c.titre}</p>
        {mesures && <Segment nom="Courbe affichée" options={Object.fromEntries(Object.entries(COURBES).map(([k, x]) => [k, x.nom]))} valeur={choix} onChange={setChoix} />}
      </div>
      {!points.length ? <p className="text-gris">Pas de courbe : la vidéo est trop courte ou la personne trop peu visible.</p> : (
        <div className="h-64 min-w-0 vue:h-auto vue:min-h-0 vue:flex-1" role="img" aria-label={`${c.titre} pendant la vidéo, ${nomRegle}`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={serie} margin={{ top: 22, right: 20, left: -8, bottom: 0 }} style={{ cursor: "pointer" }}
              onClick={(clic) => clic?.activeLabel !== undefined && aller(Number(clic.activeLabel))}>
              <CartesianGrid vertical={false} stroke="#e6e9de" />
              {decides.map((e) => (
                // une descente d'une seule fenêtre reste visible
                <ReferenceArea key={`z${e.id}`} x1={e.debut_s} x2={Math.max(e.fin_s, e.debut_s + 0.3)} fill={e.statut === "annule" ? "#b6a8fc" : "#c5f037"} fillOpacity={0.5} />))}
              <XAxis dataKey="t" type="number" domain={[0, chrono.duree_s]} tickFormatter={(v) => `${decimal(v, chrono.duree_s < 6 ? 1 : 0)} s`} tickCount={7} axisLine={false} tickLine={false} />
              <YAxis domain={domaine} ticks={Array.from({ length: Math.round(domaine[1] / c.pas) + 1 }, (_, i) => i * c.pas)} tickFormatter={c.ecrire} axisLine={false} tickLine={false} />
              <ReferenceLine y={regle} stroke="#5c655f" strokeDasharray="6 5" label={{ value: nomRegle, position: "insideBottomRight", fill: "#5c655f", fontSize: 14 }} />
              {decides.map((e) => (
                <ReferenceLine key={`d${e.id}`} x={e.t_alerte_s} stroke="#0d392a" strokeWidth={2}
                  label={{ value: e.statut === "annule" ? "alerte annulée" : "alerte décidée", position: e.t_alerte_s > 0.85 * chrono.duree_s ? "insideTopRight" : "top", fill: "#0d392a", fontSize: 14, fontWeight: 700 }} />))}
              {rejoue && <ReferenceLine x={t} stroke="#f7785a" strokeWidth={2.5} />}
              <Tooltip content={<InfoBulle rendu={(x) => <>{secondes(x.t)} · <b>{x.v === null ? "non mesuré" : x.p === null ? "pas encore connu" : c.ecrire(x.p)}</b></>} />} />
              {/* invisible : garde les axes et la règle tant qu'aucun point n'est connu */}
              <Line dataKey="axe" stroke="none" dot={false} activeDot={false} isAnimationActive={false} />
              <Line dataKey="p" type="linear" stroke="#0d392a" strokeWidth={choix === "score" ? 3 : 2} dot={choix === "score" ? { r: 3.5, fill: "#0d392a" } : false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>)}
    </div>
  );
}

function Commandes({ id, donnees, chrono, seuil, onInstant, cible }) {
  const [video, setVideo] = useState(() => videoDe(id));
  const duree = chrono.duree_s;
  const alerte = chrono.evenements[0]?.t_alerte_s;
  const l = useLecture(duree, donnees.fps, alerte ?? 0); // au repos : l'instant de la décision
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
  useEffect(() => { if (cible) aller(cible.t); }, [cible, aller]);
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

  return (
    <>
      <EnTete titre="Revoir la scène" sousTitre={conversion ? "Préparation de la vidéo pour ce navigateur…"
        : autre ? "La durée est différente : est-ce bien la vidéo analysée ?"
          : avecVideo && duProjet ? "La vraie vidéo, avec ce que le système voit : squelette, cadre et action."
            : avecVideo ? "La vidéo reste dans cet onglet : le serveur l'a déjà effacée."
            : illisible ? "Vidéo illisible : squelette seul."
              : "Squelette seul : la vidéo n'est jamais conservée. Vous pouvez la rouvrir depuis ce poste."}
      droite={<p role="status" className={`rounded-full px-3.5 py-1.5 font-semibold ${COULEURS[e.etat]}`}>{e.texte}</p>} />
      <div className={`mt-3 grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-0 vue:flex-1 vue:grid-rows-[minmax(0,1fr)] vue:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]`}>
        <div className="flex min-h-0 min-w-0 gap-2 pile:flex-col">
          <Scene donnees={donnees} chrono={chrono} etat={e.etat} t={l.t}>
            {avecVideo && <video ref={l.video} src={url} muted playsInline preload="auto" onError={refuser} aria-label="Vidéo de la scène"
              onLoadedMetadata={(ev) => { setAutre(Math.abs(ev.currentTarget.duration - duree) > 1); ev.currentTarget.currentTime = l.t + DANS_L_IMAGE; if (l.joue) ev.currentTarget.play()?.catch(() => {}); }}
              className={`absolute inset-0 size-full object-contain ${masquee ? "opacity-0" : ""}`} />}
          </Scene>
        </div>
        <CourbeTemps chrono={chrono} donnees={donnees} seuil={seuil} t={l.t} rejoue={l.rejoue} aller={aller} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="button" className="bouton" onClick={basculer}>{l.joue ? <Pause className="size-4.5" aria-hidden /> : <Play className="size-4.5" aria-hidden />}{l.joue ? "Pause" : "Lire"}</button>
        <input type="range" min={0} max={duree} step={1 / donnees.fps} value={l.t} onChange={(ev) => aller(Number(ev.target.value))}
          aria-label="Instant de la scène" aria-valuetext={secondes(l.t)} className="h-11 min-w-40 flex-1 accent-sapin" />
        <span className="tabular-nums">{secondes(l.t)} / {secondes(duree)}</span>
        {!avecVideo && !conversion && <label className="bouton bouton-clair cursor-pointer has-focus-visible:outline-3 has-focus-visible:outline-encre"><Film className="size-4.5" aria-hidden />Rouvrir la vidéo
          <input type="file" accept=".mp4,.avi,.mov,.mkv" className="sr-only" onChange={(ev) => ev.target.files[0] && choisir(ev.target.files[0])} /></label>}
        {avecVideo && <button type="button" className="bouton bouton-clair" onClick={() => setMasquee(!masquee)}>
          {masquee ? <Eye className="size-4.5" aria-hidden /> : <EyeOff className="size-4.5" aria-hidden />}{masquee ? "Montrer la vidéo" : "Masquer la vidéo"}</button>}
      </div>
    </>
  );
}

/** `cible` ({ t }, un nouvel objet à chaque demande) : instant demandé par une autre carte de la page.
    `onInstant(t)` et `onDonnees(squelette)` : pour expliquer ailleurs dans la page l'instant affiché ici. */
export default function Lecteur({ id, chrono, seuil, onInstant, onDonnees, cible }) {
  const [donnees, setDonnees] = useState(null);
  const [erreur, setErreur] = useState(null);
  useEffect(() => {
    let actif = true;
    lireSquelette(id).then((d) => { if (actif) { setDonnees(d); onDonnees?.(d); } }).catch((e) => actif && setErreur(e.message));
    return () => { actif = false; };
  }, [id, onDonnees]);
  return (
    <Carte index={3} className="carte flex min-w-0 flex-col vue:min-h-80">
      {donnees?.points?.length ? <Commandes id={id} donnees={donnees} chrono={chrono} seuil={seuil} onInstant={onInstant} cible={cible} />
        : <p className="text-gris">{erreur ? `Relecture impossible : ${erreur}` : donnees ? "Aucune image à revoir." : "Chargement du squelette…"}</p>}
    </Carte>
  );
}
