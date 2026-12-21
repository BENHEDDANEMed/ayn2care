// Dessiner le lit, le sol... d'une chambre, une fois par caméra. Sert à dire où est la personne, jamais à annuler une alerte.
import { ArrowLeft, Check, ImagePlus, Plus, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { analyse as lireAnalyse, chronologie, dessinerZones, squelette as lireSquelette, zones as lireZones } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { parProfondeur, TEINTES, Zone } from "../composants/Plan.jsx";
import { Carte, EnTete, Panne } from "../composants/ui.jsx";
import { useDonnees } from "../donnees.jsx";
import { borner, OS, pose, videoDe } from "../lecture.js";
import { lieu, SURFACES } from "../textes.js";

const MAX = 12; // même limite que l'API
const FLECHES = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

/** Adresse locale d'un fichier : l'image et la vidéo ne quittent pas ce poste. */
function useAdresse(fichier) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!fichier) { setUrl(null); return undefined; }
    const u = URL.createObjectURL(fichier);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [fichier]);
  return url;
}

function Dessin({ w, h, surfaces, setSurfaces, choisie, setChoisie, poses, video, image, instant }) {
  const svg = useRef(null);
  const prise = useRef(null); // { i, coin (null : toute la zone), depuis }
  const unite = Math.max(w, h) / 100;
  const urlVideo = useAdresse(video);
  const urlImage = useAdresse(image);
  const point = (ev) => {
    const m = svg.current.getScreenCTM?.();
    if (!m) return [0, 0];
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse());
    return [p.x, p.y];
  };
  const bouger = (i, coin, dx, dy) => setSurfaces((l) => l.map((s, n) => (n === i ? { ...s, polygone: borner(s.polygone, coin, dx, dy, w, h) } : s)));
  const saisir = (i, coin) => (ev) => {
    ev.stopPropagation();
    svg.current.setPointerCapture?.(ev.pointerId);
    setChoisie(i);
    prise.current = { i, coin, depuis: point(ev) };
  };
  const suivre = (ev) => {
    if (!prise.current) return;
    const { i, coin, depuis } = prise.current;
    const p = point(ev);
    bouger(i, coin, p[0] - depuis[0], p[1] - depuis[1]);
    prise.current.depuis = p;
  };
  const lacher = () => { prise.current = null; };
  const clavier = (i, coin) => (ev) => {
    const d = FLECHES[ev.key];
    if (!d) return;
    ev.preventDefault();
    const pas = ev.shiftKey ? unite * 5 : unite;
    bouger(i, coin, d[0] * pas, d[1] * pas);
  };
  const s = surfaces[choisie];
  return (
    <div className="relative min-h-0 overflow-hidden rounded-xl bg-sapin pile:aspect-[4/3] vue:flex-1">
      {urlImage ? <img src={urlImage} alt="" className="absolute inset-0 size-full object-contain" />
        : urlVideo && <video src={urlVideo} muted playsInline preload="auto" aria-hidden className="absolute inset-0 size-full object-contain" onLoadedMetadata={(ev) => { ev.currentTarget.currentTime = instant; }} />}
      <svg ref={svg} viewBox={`0 0 ${w} ${h}`} className="absolute inset-0 size-full touch-none" role="group" aria-label="Zones de la chambre"
        onPointerDown={() => setChoisie(null)} onPointerMove={suivre} onPointerUp={lacher} onPointerCancel={lacher}>
        <rect width={w} height={h} fill="none" stroke="#fff" strokeOpacity="0.35" strokeWidth={unite * 0.3} />
        {parProfondeur(surfaces).map((z) => (
          <Zone key={z.i} s={z} unite={unite} onPointerDown={saisir(z.i, null)} style={{ cursor: "move" }} opacity={choisie === null || choisie === z.i ? 1 : 0.6} />))}
        <g stroke="#fff" strokeOpacity="0.55" strokeWidth={unite * 0.7} strokeLinecap="round" pointerEvents="none">
          {poses.map((points, n) => OS.map(([a, b]) => points[a] && points[b] && <line key={`${n}-${a}-${b}`} x1={points[a][0]} y1={points[a][1]} x2={points[b][0]} y2={points[b][1]} />))}
        </g>
        {s?.polygone.map(([x, y], c) => (
          <circle key={c} cx={x} cy={y} r={unite * 2.2} fill="#fff" stroke="#0d392a" strokeWidth={unite * 0.7} tabIndex={0} role="button" style={{ cursor: "grab" }}
            aria-label={`${SURFACES[s.classe][0]}, coin ${c + 1} sur ${s.polygone.length}. Flèches pour déplacer.`} onPointerDown={saisir(choisie, c)} onKeyDown={clavier(choisie, c)} />))}
      </svg>
    </div>
  );
}

function Editeur({ id, a, chrono, donnees, depart }) {
  const naviguer = useNavigate();
  const { actualiser, setMessage } = useDonnees();
  const [w, h] = donnees.size;
  const [surfaces, setSurfaces] = useState(depart);
  const [choisie, setChoisie] = useState(null);
  const [image, setImage] = useState(null);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState(null);
  const instant = chrono.evenements[0]?.t_alerte_s ?? 0;
  const video = videoDe(id);
  // la pose au moment de l'alerte et celle du début : deux repères pour placer le lit et le sol
  const poses = useMemo(() => [pose(donnees, 0), pose(donnees, instant)], [donnees, instant]);
  const ajouter = (classe) => {
    const [x0, x1, y0, y1] = classe === "sol" ? [0.05, 0.95, 0.5, 0.98] : [0.3, 0.7, 0.45, 0.7];
    setSurfaces([...surfaces, { classe, polygone: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => [Math.round(x * w), Math.round(y * h)]) }]);
    setChoisie(surfaces.length);
  };
  const retirer = (i) => { setSurfaces(surfaces.filter((_, n) => n !== i)); setChoisie(null); };
  const enregistrer = async () => {
    setEnvoi(true);
    setErreur(null);
    try {
      await dessinerZones(a.chambre, { w, h, surfaces: surfaces.map(({ classe, polygone }) => ({ classe, polygone })), analyse_id: id });
      setMessage("Zones enregistrées pour cette chambre.");
      await actualiser();
      naviguer(`/analyses/${id}`);
    } catch (e) { setErreur(e.message); setEnvoi(false); }
  };
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-0 vue:flex-1 vue:grid-cols-[minmax(0,2.4fr)_minmax(0,1fr)] vue:grid-rows-[minmax(0,1fr)] vue:gap-3">
      <Carte className="carte flex flex-col gap-3 vue:min-h-0">
        <EnTete titre="Vue de la caméra" sousTitre={image || video ? "L'image reste sur ce poste, elle n'est pas envoyée." : "En blanc : la personne au début et au moment de l'alerte."}
          droite={<label className="bouton bouton-clair cursor-pointer has-focus-visible:outline-3 has-focus-visible:outline-encre"><ImagePlus className="size-4.5" aria-hidden />Photo de la chambre
            <input type="file" accept="image/*" className="sr-only" onChange={(e) => setImage(e.target.files[0] ?? null)} /></label>} />
        <Dessin {...{ w, h, surfaces, setSurfaces, choisie, setChoisie, poses, video, image, instant }} />
      </Carte>
      <Carte index={1} className="carte flex flex-col gap-3 vue:min-h-0 vue:overflow-y-auto">
        <EnTete titre="Ajouter une zone" sousTitre="Puis tirez les quatre coins pour suivre le meuble." />
        <div className="flex flex-wrap gap-2">
          {Object.entries(SURFACES).map(([c, [nom]]) => (
            <button key={c} type="button" className="bouton bouton-clair !px-3.5" disabled={surfaces.length >= MAX} onClick={() => ajouter(c)} aria-label={`Ajouter : ${nom}`}>
              <Plus className="size-4" aria-hidden /><span className="size-3 rounded" style={{ background: TEINTES[c] }} aria-hidden />{nom}</button>))}
        </div>
        <ul className="divide-y divide-ligne">
          {surfaces.map((s, i) => (
            <li key={i} className="flex items-center gap-2 py-1.5">
              <button type="button" aria-pressed={choisie === i} onClick={() => setChoisie(i)} className={`flex min-h-11 flex-1 items-center gap-2.5 rounded-xl px-3 text-left font-semibold ${choisie === i ? "bg-citron-pale" : "hover:bg-piste"}`}>
                <span className="size-3.5 rounded" style={{ background: TEINTES[s.classe] }} aria-hidden />{SURFACES[s.classe][0]}</button>
              <button type="button" className="grid size-11 place-items-center rounded-full hover:bg-piste" onClick={() => retirer(i)} aria-label={`Retirer : ${SURFACES[s.classe][0]}`} title="Retirer"><Trash2 className="size-4.5" aria-hidden /></button>
            </li>))}
          {!surfaces.length && <li className="py-3 text-gris">Aucune zone dessinée.</li>}
        </ul>
        <p className="text-[0.9rem] text-gris">Les zones indiquent où est la personne. Elles n'annulent jamais une alerte. À refaire si le lit ou la caméra bouge.</p>
        {erreur && <Panne>{erreur}</Panne>}
        <button type="button" className="bouton mt-auto self-start" onClick={enregistrer} disabled={envoi}><Check className="size-4.5" aria-hidden />{envoi ? "Enregistrement…" : "Enregistrer"}</button>
      </Carte>
    </div>
  );
}

export default function Zones() {
  const { id } = useParams();
  const [vue, setVue] = useState(null);
  const [erreur, setErreur] = useState(null);
  useEffect(() => {
    let actif = true;
    (async () => {
      const a = await lireAnalyse(id);
      if (!a.chambre) throw new Error("Cette analyse n'a pas de chambre : renvoyez la vidéo en précisant la chambre.");
      const [chrono, donnees, z] = await Promise.all([chronologie(id), lireSquelette(id), lireZones(a.chambre)]);
      if (!donnees.size) throw new Error("La taille de l'image est inconnue pour cette analyse : impossible d'y dessiner.");
      const [fx, fy] = z.w ? [donnees.size[0] / z.w, donnees.size[1] / z.h] : [1, 1];
      const depart = z.surfaces.map((s) => ({ classe: s.classe, polygone: s.polygone.map(([x, y]) => [Math.round(x * fx), Math.round(y * fy)]) }));
      if (actif) setVue({ a, chrono, donnees, depart });
    })().catch((e) => actif && setErreur(e.message));
    return () => { actif = false; };
  }, [id]);
  return (
    <>
      <Titre titre="Zones de la chambre" sousTitre={vue ? lieu(vue.a) : ""}>
        <Link to={`/analyses/${id}`} className="bouton bouton-clair"><ArrowLeft className="size-4.5" aria-hidden />Retour au résultat</Link>
      </Titre>
      {erreur && <Panne>{erreur}</Panne>}
      {!vue && !erreur && <p className="text-gris">Chargement…</p>}
      {vue && <Editeur key={id} id={id} {...vue} />}
    </>
  );
}
