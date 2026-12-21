// Détection en direct : caméra du poste, ou vidéo jouée comme si elle était filmée maintenant.
import { Camera, Film, LoaderCircle, Lock, RotateCcw, Square } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { fermerDirect, imageDirect, ouvrirDirect, versMp4 } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { ETATS, Personne } from "../composants/Scene.jsx";
import { Carte, EnTete, Panne, Segment } from "../composants/ui.jsx";
import { useDonnees } from "../donnees.jsx";
import { garderVideo, visibles } from "../lecture.js";
import { CLASSES, FICHIER_VIDE, phrase, score, secondes, SURFACES } from "../textes.js";

const COTE_MAX = 640; // taille lue par le modèle de pose : envoyer plus grand ne servirait à rien
const ABSENCE_S = 1;
const ESSAIS = 8;     // images refusées ou API muette, une seconde entre deux essais
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const GRAVITE = ["alerte", "verification", "descente", "annule", "calme"];

/** Message clair quand la caméra ne s'ouvre pas. */
const erreurCamera = (e) => ({ NotAllowedError: "La caméra est bloquée. Autorisez-la dans la barre d'adresse du navigateur, puis recommencez.", NotFoundError: "Aucune caméra trouvée sur ce poste.",
  NotReadableError: "La caméra est déjà utilisée par une autre application." }[e.name] ?? e.message);

/** Phrase principale : la personne dans la situation la plus grave. */
export function situation(r) {
  if (!r) return ["calme", "En attente de la première image"];
  if (!r.personnes.length) return ["calme", "Personne dans l'image"];
  const p = [...r.personnes].sort((a, b) => GRAVITE.indexOf(a.etat) - GRAVITE.indexOf(b.etat))[0];
  if (p.etat === "calme" && !r.pret) return ["calme", "Observation : le modèle a besoin de 3 secondes"];
  return [p.etat, { calme: "Rien à signaler", descente: "Descente rapide", verification: "Chute possible, on vérifie", alerte: "Chute détectée", annule: "Pas une chute" }[p.etat], p.raison && phrase(p.raison)];
}

function useDirect() {
  const video = useRef(null);
  const ecran = useRef(null);
  const seance = useRef(null); // { actif, id, flux, url }
  const [phase, setPhase] = useState("repos"); // repos | ouverture | direct | reprise | fini
  const [r, setR] = useState(null);
  const [cadence, setCadence] = useState(null);
  const [evenements, setEvenements] = useState([]);
  const [erreur, setErreur] = useState(null);
  const [derniere, setDerniere] = useState(null); // analyse enregistrée, à revoir

  const arreter = useCallback(async (message = null) => {
    const s = seance.current;
    if (!s) return;
    seance.current = null;
    s.actif = false;
    s.flux?.getTracks().forEach((p) => p.stop());
    if (video.current) { video.current.pause(); video.current.srcObject = null; video.current.removeAttribute("src"); }
    if (s.url) URL.revokeObjectURL(s.url);
    if (s.id) await fermerDirect(s.id).catch(() => {});
    if (message) setErreur(message);
    setDerniere(s.id && s.images ? s.id : null);
    setPhase(s.id && s.images ? "fini" : "repos");
  }, []);
  // on quitte la page : caméra éteinte et séance enregistrée
  useEffect(() => () => { arreter(); }, [arreter]);

  const boucler = async (s, fichier, options) => {
    const capture = document.createElement("canvas");
    const v = video.current;
    const depart = performance.now();
    let [origine, dernier, echecs, avant] = [0, -1, 0, performance.now()];
    while (s.actif) {
      if (fichier && v.ended) { await arreter(); return; }
      const absolu = fichier ? v.currentTime : (performance.now() - depart) / 1000;
      if (v.readyState < 2 || !v.videoWidth || absolu <= dernier) { await attendre(8); continue; }
      const f = Math.min(1, COTE_MAX / Math.max(v.videoWidth, v.videoHeight));
      capture.width = Math.round(v.videoWidth * f);
      capture.height = Math.round(v.videoHeight * f);
      capture.getContext("2d").drawImage(v, 0, 0, capture.width, capture.height);
      dernier = absolu;
      try {
        const image = await new Promise((ok) => capture.toBlob(ok, "image/jpeg", 0.85));
        const rep = await imageDirect(s.id, absolu - origine, image);
        if (!s.actif) return;
        // l'image montrée est celle qui vient d'être analysée : le squelette tombe exactement dessus
        const e = ecran.current;
        if (e.width !== capture.width || e.height !== capture.height) { e.width = capture.width; e.height = capture.height; }
        e.getContext("2d").drawImage(capture, 0, 0);
        const m = performance.now();
        const i = 1000 / Math.max(1, m - avant);
        avant = m;
        setCadence((c) => (c === null ? i : c * 0.9 + i * 0.1));
        // une image sans personne n'efface pas la situation : on attend une seconde avant de dire que l'image est vide
        if (rep.personnes.length) s.vu = { t: rep.t, situation: situation(rep) };
        setR({ ...rep, situation: !rep.personnes.length && s.vu && rep.t - s.vu.t < ABSENCE_S && rep.t >= s.vu.t ? s.vu.situation : situation(rep) });
        s.images = (s.images ?? 0) + 1;
        if (rep.evenements.length) setEvenements((l) => [...rep.evenements.map((x) => ({ ...x, id: s.id })), ...l].slice(0, 20));
        if (echecs) { echecs = 0; setErreur(null); setPhase("direct"); }
        if (rep.fini) { await fermerDirect(s.id); s.id = (await ouvrirDirect(options)).analysis_id; origine = absolu; }
      } catch (e) {
        if (!s.actif) return;
        // API relancée, séance fermée ou image tournée : on rouvre une séance sans déranger l'utilisateur
        echecs += 1;
        if (echecs > ESSAIS || e.code === 401) { await arreter(e.message); return; }
        setPhase("reprise");
        if (fichier) v.pause();
        await attendre(1000);
        if (!s.actif) return;
        if ([404, 409, 410].includes(e.code)) {
          try { s.id = (await ouvrirDirect(options)).analysis_id; origine = absolu; } catch { /* prochain essai */ }
        }
        if (fichier) v.play().catch(() => {});
      }
    }
  };

  const demarrer = async (fichier, options) => {
    if (seance.current) return;
    if (fichier && !fichier.size) { setErreur(FICHIER_VIDE); return; }
    const s = { actif: true, id: null };
    seance.current = s;
    setPhase("ouverture"); setErreur(null); setR(null); setEvenements([]); setCadence(null); setDerniere(null);
    try {
      const v = video.current;
      if (fichier) {
        const ouvrir = (f) => new Promise((ok, non) => {
          if (s.url) URL.revokeObjectURL(s.url);
          s.url = URL.createObjectURL(f);
          v.onloadeddata = ok;
          v.onerror = () => non(new Error("illisible"));
          v.src = s.url;
        });
        let lisible = fichier;
        await ouvrir(fichier).catch(async () => { lisible = await versMp4(fichier); await ouvrir(lisible); });
        s.fichier = lisible;
      } else {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error("Le navigateur n'ouvre la caméra que sur http://localhost ou en HTTPS.");
        const flux = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "environment" }, audio: false });
        if (!s.actif) { flux.getTracks().forEach((p) => p.stop()); return; }
        s.flux = flux;
        flux.getVideoTracks()[0].addEventListener("ended", () => { if (s.actif) arreter("La caméra a été débranchée."); });
        v.srcObject = flux;
      }
      const { analysis_id: id } = await ouvrirDirect(options);
      if (!s.actif) { fermerDirect(id).catch(() => {}); return; }
      s.id = id;
      if (fichier) garderVideo(id, s.fichier);
      await v.play();
      setPhase("direct");
      boucler(s, fichier, options);
    } catch (e) {
      if (s.actif) await arreter(erreurCamera(e));
    }
  };
  return { video, ecran, phase, r, cadence, evenements, erreur, derniere, demarrer, arreter };
}

/** Les six actions que le modèle sait reconnaître, pour la personne la plus à risque. */
function Actions({ r }) {
  const avecScores = (r?.personnes ?? []).filter((p) => p.scores).sort((a, b) => b.scores.chute - a.scores.chute);
  const s = avecScores[0]?.scores;
  const premier = s && Object.keys(CLASSES).reduce((a, b) => (s[b] > s[a] ? b : a));
  return (
    <Carte index={2} className="carte flex shrink-0 flex-col gap-2">
      <EnTete titre="Ce que le modèle reconnaît" sousTitre="Score sur 100, sur les 3 dernières secondes" />
      <ul className="grid gap-1.5">
        {Object.entries(CLASSES).map(([c, nom]) => (
          <li key={c} className="grid grid-cols-[minmax(0,1fr)_2.2rem] items-center gap-x-2 text-[0.9rem]">
            <span className={`truncate ${c === premier ? "font-bold" : "text-gris"}`}>{nom}</span>
            <b className="text-right tabular-nums">{s ? score(s[c]) : "–"}</b>
            <span className="col-span-2 h-1.5 overflow-hidden rounded-full bg-piste"><span className={`block h-full rounded-full ${c === "chute" ? "bg-corail" : c === premier ? "bg-sapin" : "bg-brume"}`} style={{ width: `${s ? s[c] * 100 : 0}%` }} /></span>
          </li>))}
      </ul>
    </Carte>
  );
}

const TONS = { calme: "carte-sapin", descente: "bg-ambre rounded-[1.4rem]", verification: "bg-ambre rounded-[1.4rem]", alerte: "bg-corail rounded-[1.4rem]", annule: "bg-lavande rounded-[1.4rem]" };

const TEXTES = { calme: "bg-[#101a14]/85 text-white", descente: "bg-ambre", verification: "bg-ambre", alerte: "bg-corail", annule: "bg-lavande" };

export default function Direct() {
  const { sante } = useDonnees();
  const d = useDirect();
  const [source, setSource] = useState("camera");
  const [fichier, setFichier] = useState(null);
  const [chambre, setChambre] = useState("");
  const enCours = ["ouverture", "direct", "reprise"].includes(d.phase);
  const [etat, titre, detail] = d.r?.situation ?? situation(null);
  const [w, h] = d.r?.size ?? [640, 480];
  const personnes = useMemo(() => (d.r?.personnes ?? []).map((p) => ({ ...p, dessin: visibles(p.points) })), [d.r]);
  return (
    <>
      <Titre titre="Détection en direct" sousTitre="Le modèle suit la personne, image par image, et prévient en cas de chute.">
        {enCours && <button type="button" className="bouton" onClick={() => d.arreter()}><Square className="size-4.5" aria-hidden />Arrêter</button>}
      </Titre>
      {d.erreur && <Panne>{d.erreur}</Panne>}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-0 vue:flex-1 vue:grid-cols-[minmax(0,2.6fr)_minmax(0,1fr)] vue:grid-rows-[minmax(0,1fr)] vue:gap-3">
        <Carte className="carte flex flex-col gap-3 vue:min-h-0">
          <div className="relative min-h-0 overflow-hidden rounded-xl bg-nuit pile:aspect-[4/3] vue:flex-1">
            {/* la source est cachée : on montre l'image déjà analysée, pour que le dessin tombe juste */}
            <video ref={d.video} muted playsInline className="pointer-events-none absolute size-px opacity-0" aria-hidden />
            <canvas ref={d.ecran} className={`absolute inset-0 size-full object-contain ${d.r ? "" : "hidden"}`} aria-label="Image analysée" />
            {d.r && (
              <svg viewBox={`0 0 ${w} ${h}`} className="absolute inset-0 size-full" role="img" aria-label={`${personnes.length} personne(s) suivie(s)`}>
                {personnes.map((p) => (
                  <Personne key={p.id} points={p.dessin} largeur={Math.max(w, h)} etat={p.etat}
                    texte={`${p.etat === "calme" && p.scores ? CLASSES[Object.keys(CLASSES).reduce((a, b) => (p.scores[b] > p.scores[a] ? b : a))] : ETATS[p.etat][0]}${SURFACES[p.surface] ? ` · ${SURFACES[p.surface][1]}` : ""}`} />))}
              </svg>)}
            {d.phase === "direct" && <p className="absolute top-3 left-3 flex items-center gap-2 rounded-full bg-[#101a14]/85 px-3 py-1.5 text-[0.88rem] font-semibold text-white"><span className="size-2.5 animate-pulse rounded-full bg-corail" />EN DIRECT</p>}
            {/* fenêtre étroite : le panneau de droite passe sous l'image, l'essentiel reste donc visible ici */}
            {d.phase === "direct" && <p aria-hidden className={`absolute top-3 right-3 max-w-[60%] rounded-full px-3 py-1.5 text-[0.88rem] font-bold vue:hidden ${TEXTES[etat]}`}>{titre}</p>}
            {d.phase === "reprise" && <p role="status" className="absolute top-3 left-3 rounded-full bg-ambre px-3 py-1.5 text-[0.88rem] font-semibold">Connexion perdue, reprise en cours…</p>}
            {d.phase === "ouverture" && <p role="status" className="absolute inset-0 grid place-content-center justify-items-center gap-3 font-semibold text-white"><LoaderCircle className="size-7 animate-spin" aria-hidden />Préparation du modèle…</p>}
            {!enCours && !d.r && <p className="absolute inset-0 grid place-content-center justify-items-center gap-3 px-6 text-center text-white"><Camera className="size-9" aria-hidden />L'image et le squelette apparaîtront ici.</p>}
          </div>
          {enCours ? (
            <p className="flex flex-wrap gap-x-5 gap-y-1 text-[0.9rem] text-gris tabular-nums">
              <span>{d.cadence ? `${Math.round(d.cadence)} images par seconde` : "Mesure de la cadence…"}</span>
              {d.r && <span>{d.r.ms} ms de calcul par image</span>}
              <span>Moteur : {sante?.demo ? "démonstration" : sante?.modele_nom ?? sante?.modele ?? "…"}</span>
              {d.r && <span>{secondes(d.r.t)}</span>}
            </p>
          ) : (
            <div className="flex flex-wrap items-end gap-3">
              <Segment nom="Source" options={{ camera: "Caméra", video: "Vidéo" }} valeur={source} onChange={setSource} />
              {source === "video" && (
                <label className="bouton bouton-clair max-w-72 cursor-pointer has-focus-visible:outline-3 has-focus-visible:outline-encre"><Film className="size-4.5 shrink-0" aria-hidden /><span className="truncate">{fichier?.name ?? "Choisir une vidéo"}</span>
                  <input type="file" accept=".mp4,.avi,.mov,.mkv" className="sr-only" onChange={(e) => setFichier(e.target.files[0] ?? null)} /></label>)}
              <label className="grid w-32 gap-1 font-semibold">Chambre<input className="champ font-normal" maxLength={80} placeholder="12" value={chambre} onChange={(e) => setChambre(e.target.value)} /></label>
              <button type="button" className="bouton" disabled={source === "video" && !fichier} onClick={() => d.demarrer(source === "video" ? fichier : null, { chambre: chambre.trim() || null, titre: source === "video" ? fichier.name.slice(0, 80) : null })}>
                {d.phase === "fini" ? <RotateCcw className="size-4.5" aria-hidden /> : <Camera className="size-4.5" aria-hidden />}{d.phase === "fini" ? "Recommencer" : "Démarrer"}</button>
              {d.derniere && <Link to={`/analyses/${d.derniere}`} className="bouton bouton-clair">Revoir la séance</Link>}
              <p className="flex w-full items-start gap-2 text-[0.9rem] text-gris"><Lock className="mt-0.5 size-4 shrink-0" aria-hidden />Aucune image n'est enregistrée : seul le squelette est gardé.</p>
            </div>)}
        </Carte>
        <div className="flex flex-col gap-4 vue:min-h-0 vue:gap-3 vue:overflow-y-auto">
          <Carte index={1} className={`${TONS[etat]} shrink-0`}>
            <p className={etat === "calme" ? "text-brume" : ""}>{d.phase === "fini" ? "Fin de la séance" : "En ce moment"}</p>
            <p role={etat === "alerte" ? "alert" : "status"} className="mt-1 text-[1.5rem] leading-snug font-bold tracking-tight">{enCours || d.r ? titre : "Détection arrêtée"}</p>
            {detail && <p className="mt-1">{detail}</p>}
          </Carte>
          <Actions r={d.r} />
          <Carte index={3} className="carte flex flex-col">
            <EnTete titre="Événements de la séance" />
            <ul className="mt-2 divide-y divide-ligne">
              {d.evenements.map((e) => (
                <li key={`${e.id}-${e.t_alerte_s}`} className="py-2 leading-snug"><b>{e.statut === "confirme" ? "Alerte" : "Vérifié"} à {secondes(e.t_alerte_s)}.</b> {phrase(e.raison)}</li>))}
              {!d.evenements.length && <li className="py-2 text-gris">Aucun pour l'instant.</li>}
            </ul>
          </Carte>
          <p className="px-1 text-[0.86rem] text-gris">L'alerte arrive quelques secondes après la chute : le modèle regarde 3 secondes de mouvement, puis on vérifie que la personne ne se relève pas.</p>
        </div>
      </div>
    </>
  );
}
