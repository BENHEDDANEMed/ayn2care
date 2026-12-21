// Sous la vidéo : cinq onglets qui expliquent l'instant montré par le lecteur.
import { Check, Minus, X } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { evenementA, fenetreA, regles } from "../analyse.js";
import { mesureA } from "../lecture.js";
import { CLASSES, decideSeul, decimal, pourcent, score, secondes } from "../textes.js";
import Etapes from "./Etapes.jsx";
import { Trace } from "./Frise.jsx";
import { Carte } from "./ui.jsx";

const ABSENT = "non disponible";
const COULEURS = { chute: "var(--color-corail)", au_sol_apres_chute: "var(--color-rouille)", s_asseoir: "var(--color-ciel)", se_pencher_ramasser: "var(--color-sapin)",
  s_allonger_volontaire: "var(--color-ambre)", autre: "var(--color-pierre)" };

const secteur = (de, a) => {
  const p = (v, r) => `${(110 - r * Math.cos(Math.PI * v)).toFixed(2)} ${(108 - r * Math.sin(Math.PI * v)).toFixed(2)}`;
  return `M${p(de, 99)}A99 99 0 0 1 ${p(a, 99)}L${p(a, 69)}A69 69 0 0 0 ${p(de, 69)}Z`;
};
/** Les six scores se partagent le demi-cercle, toujours dans le même ordre ; les valeurs exactes sont dans la légende. */
function Mouvement({ chrono, t }) {
  const f = fenetreA(chrono.courbe, t);
  let cumul = 0;
  const parts = Object.keys(COULEURS).map((c) => { const p = f?.probas[c] ?? 0; const s = { c, p, de: cumul, a: Math.min(1, cumul + p) }; cumul = s.a; return s; });
  return (
    <div className="grid items-center gap-6 md:grid-cols-[minmax(0,24rem)_minmax(0,1fr)] md:gap-10 vue:h-full vue:grid-cols-[minmax(0,17rem)_minmax(0,1fr)] vue:gap-7">
      <svg viewBox="0 0 220 124" className="mx-auto w-full max-w-96" role="img" aria-label={f ? `Score de chute ${score(f.probas.chute)} sur 100 à ${secondes(t)}` : "Pas encore de score"}>
        <path d={secteur(0, 1)} fill="var(--color-ligne)" />
        {parts.map((s) => s.p > 0.004 && <path key={s.c} d={secteur(s.de, s.a)} fill={COULEURS[s.c]} stroke="#fff" strokeWidth="2" />)}
        <text x="110" y="96" textAnchor="middle" fontSize={f ? 38 : 15} fontWeight="700" fill="var(--color-encre)">{f ? score(f.probas.chute) : chrono.courbe.length ? "Pas encore de score" : ABSENT}</text>
        <text x="110" y="114" textAnchor="middle" fontSize="11" fill="var(--color-gris)">score de chute sur 100</text>
      </svg>
      <div>
        <h2 className="text-[1.08rem] font-bold tracking-tight vue:sr-only">Ce que le modèle reconnaît</h2>
        <p className="text-[0.9rem] text-gris">{f ? `D'après les 3 secondes qui finissent à ${secondes(f.t_dispo)}.` : chrono.courbe.length ? `Le premier score arrive à ${secondes(chrono.courbe[0].t_dispo)}, après 3 secondes de vidéo.` : "La vidéo est trop courte ou la personne trop peu visible."}</p>
        <ul className="mt-2 divide-y divide-ligne vue:mt-0.5">
          {parts.map(({ c, p }) => (
            <li key={c} className="grid grid-cols-[1rem_minmax(0,1fr)_auto] items-center gap-3 py-1.5 vue:py-[0.22rem] bas:py-[0.08rem] bas:text-[0.92rem]">
              <span className="size-3.5 rounded border border-encre/15" style={{ background: COULEURS[c] }} aria-hidden /><span className={c === "chute" ? "font-bold" : ""}>{CLASSES[c]}</span>
              <b className="tabular-nums">{f ? score(p) : "–"}</b>
            </li>))}
        </ul>
      </div>
    </div>
  );
}

/** Mesure du corps : valeur à l'instant, courbe déjà parcourue et seuil de la règle. */
function Courbe({ titre, valeur, note, valeurs, fps, duree, t, max, seuil, nomSeuil }) {
  const points = useMemo(() => valeurs.slice(0, Math.floor(t * fps + 1e-6) + 1).map((v, i) => ({ t: i / fps, v: v === null ? null : Math.min(1, Math.max(0, v) / max) })), [valeurs, fps, t, max]);
  return (
    <li className="min-w-0 rounded-2xl border border-ligne p-4 vue:flex vue:flex-col vue:p-3 bas:px-3 bas:py-2">
      <h3 className="font-bold">{titre}</h3>
      <p><b className="chiffres text-[1.8rem] leading-tight">{valeur ?? ABSENT}</b> <span className="text-[0.88rem] text-gris">{note}</span></p>
      <div className="relative mt-2 h-24 rounded-lg bg-piste vue:h-auto vue:min-h-16 vue:flex-1 bas:min-h-11" role="img" aria-label={`${titre} jusqu'à ${secondes(t)}, ${nomSeuil}`}>
        <span className="absolute inset-x-0 border-t border-dashed border-gris" style={{ top: `${100 - (seuil / max) * 100}%` }} />
        <span className="absolute left-2 -translate-y-full text-[0.82rem] text-gris" style={{ top: `${100 - (seuil / max) * 100}%` }}>{nomSeuil}</span>
        <Trace points={points} duree={duree} epaisseur={2.4} />
        <span className="absolute -inset-y-1 w-0.5 -translate-x-1/2 bg-encre" style={{ left: `${Math.min(100, (t / duree) * 100)}%` }} />
      </div>
      <p className="mt-1 flex justify-between text-[0.82rem] text-gris tabular-nums"><span>0 s</span><span>{secondes(duree)}</span></p>
    </li>
  );
}
function Corps({ donnees, chrono, t }) {
  const { mesures, fps } = donnees;
  const sommet = useMemo(() => (cle) => Math.max(0, ...mesures[cle].filter((v) => v !== null)), [mesures]);
  const m = mesureA(donnees, t);
  const { angle_droit: droit, descente_sol: sol } = mesures.regles;
  const vus = mesures.immobile.slice(0, Math.floor(t * fps + 1e-6) + 1);
  // suites d'images dans le même état : une dizaine de bandes au lieu d'une par image
  const bandes = vus.reduce((l, v) => { if (l.length && l.at(-1).v === v) l.at(-1).n += 1; else l.push({ v, n: 1, i: l.length ? l.at(-1).i + l.at(-1).n : 0 }); return l; }, []);
  return (
    <ul className="grid gap-3 md:grid-cols-3 vue:h-full vue:gap-2.5">
      <Courbe titre="Inclinaison du tronc" valeur={m.angle === null ? null : `${Math.round(m.angle)}°`} note="0° = debout" valeurs={mesures.angle} fps={fps} duree={chrono.duree_s} t={t}
        max={Math.max(90, Math.ceil(sommet("angle") / 30) * 30)} seuil={droit} nomSeuil={`droit sous ${droit}°`} />
      <Courbe titre="Descente du bassin" valeur={m.descente === null ? null : decimal(m.descente, 1)} note="en longueurs de tronc" valeurs={mesures.descente} fps={fps} duree={chrono.duree_s} t={t}
        max={Math.max(1.5, Math.ceil(sommet("descente") * 2) / 2)} seuil={sol} nomSeuil={`au sol dès ${decimal(sol, 1)}`} />
      <li className="min-w-0 rounded-2xl border border-ligne p-4 vue:flex vue:flex-col vue:p-3 bas:px-3 bas:py-2">
        <h3 className="font-bold">Immobilité</h3>
        <p><b className="chiffres text-[1.8rem] leading-tight">{m.immobile === null ? ABSENT : m.immobile ? "Immobile" : "Bouge"}</b> <span className="text-[0.88rem] text-gris">{m.immobile ? "depuis 1 s" : ""}</span></p>
        <div className="relative mt-2 flex h-24 items-center vue:h-auto vue:min-h-16 vue:flex-1 bas:min-h-11" role="img" aria-label={`Immobilité jusqu'à ${secondes(t)}`}>
          <span className="relative block h-9 w-full overflow-hidden rounded-lg bg-piste">
            {bandes.map((b) => b.v !== null && <span key={b.i} className={`absolute inset-y-0 ${b.v ? "bg-sapin" : "bg-brume"}`} style={{ left: `${(b.i / fps / chrono.duree_s) * 100}%`, width: `${(b.n / fps / chrono.duree_s) * 100}%` }} />)}
          </span>
          <span className="absolute top-1/2 h-14 w-0.5 -translate-y-1/2 -translate-x-1/2 bg-encre" style={{ left: `${Math.min(100, (t / chrono.duree_s) * 100)}%` }} />
        </div>
        <p className="mt-1 flex flex-wrap gap-x-4 text-[0.86rem]"><span className="flex items-center gap-1.5"><span className="size-3 rounded bg-sapin" />immobile</span><span className="flex items-center gap-1.5"><span className="size-3 rounded bg-brume" />bouge</span><span className="text-gris">vide : {ABSENT}</span></p>
      </li>
    </ul>
  );
}

const REPONSES = { true: ["Oui", Check], false: ["Non", X], null: ["–", Minus] };
function Decision({ chrono, donnees, seuil, t }) {
  const e = evenementA(chrono.evenements, t);
  if (!e) return (
    <div className="rounded-2xl bg-piste p-5"><p className="text-[1.2rem] font-bold">{chrono.courbe.length ? "Aucune règle à appliquer" : "Aucune décision possible"}</p>
      <p>{chrono.courbe.length ? `Le score de chute est resté sous le seuil de ${score(seuil)} : il n'y avait aucune descente à vérifier.` : "Le modèle n'a donné aucun score : une chute reste possible."}</p></div>);
  if (t + 1e-6 < e.t_alerte_s) return (
    <div className="rounded-2xl bg-piste p-5"><p className="text-[1.2rem] font-bold">Pas encore de décision</p><p>À cet instant de la vidéo, le système n'avait pas encore décidé. Il décide à {secondes(e.t_alerte_s)}.</p></div>);
  const l = regles(e, donnees?.mesures ? mesureA(donnees, e.t_alerte_s) : null, donnees?.mesures?.regles);
  const mot = e.statut === "annule" ? "annulé" : "confirmé";
  return (
    <>
      <p className="mb-2 vue:mb-1 vue:text-[0.92rem] bas:mb-0 bas:text-[0.88rem] bas:leading-snug"><b>Alerte {e.statut === "annule" ? "annulée" : "décidée"} à {secondes(e.t_alerte_s)}.</b> {decideSeul(e) ? "Le modèle n'avait rien signalé : les règles ont décidé seules." : `Le modèle donnait ${score(e.confiance)} sur 100 : les règles vérifient dans cet ordre.`}
        {chrono.evenements.length > 1 && <span className="text-gris"> {chrono.evenements.length} descentes dans cette vidéo : avancez le lecteur pour voir les autres.</span>}</p>
      <ol className="grid gap-1 vue:gap-0">
        {l.map((r, i) => {
          const [mots, Icone] = REPONSES[r.reponse];
          return (
            <li key={r.question} className={`grid grid-cols-[2rem_minmax(0,1fr)_4rem] items-center gap-x-3 gap-y-0.5 rounded-2xl px-3 py-2 md:grid-cols-[2rem_minmax(0,1fr)_5rem_minmax(0,1fr)] vue:grid-cols-[1.8rem_minmax(0,1.15fr)_3.6rem_minmax(0,1fr)] vue:px-2 vue:py-0.5 vue:text-[0.88rem] bas:py-px bas:text-[0.85rem] ${r.tranche ? "bg-lavande-pale" : ""} ${r.reponse === null ? "text-gris" : ""}`}>
              <span className={`grid size-8 place-items-center rounded-full font-bold vue:size-7 bas:size-6 ${r.tranche ? "bg-lavande" : "bg-piste"}`}>{i + 1}</span>
              <span className="leading-snug vue:leading-tight"><b className="block">{r.question}</b><span className="text-[0.88rem] text-gris">{r.mesure}</span></span>
              <b className="flex items-center gap-1.5"><Icone className="size-4.5 shrink-0" aria-hidden />{mots}</b>
              <span className="leading-snug vue:leading-tight max-md:col-span-2 max-md:col-start-2">{r.effet}{r.tranche && <b className="block">C'est cette règle qui a {mot} l'alerte.</b>}</span>
            </li>);
        })}
      </ol>
    </>
  );
}

function Evaluateur({ a, chrono }) {
  const lignes = [
    ["Moteur", a.modele?.version ?? ABSENT], ["Empreinte SHA-256", a.modele?.sha256 ?? ABSENT],
    ["Seuil utilisé pour cette analyse", chrono.seuil_analyse == null ? "non enregistré (analyse ancienne)" : decimal(chrono.seuil_analyse)],
    ["Seuil actuel", decimal(chrono.seuil)], ["Couverture du squelette", a.couverture_squelette == null ? ABSENT : pourcent(a.couverture_squelette)], ["Durée analysée", secondes(a.duree_s)],
    ["Si ce n'était pas une chute, ce serait", CLASSES[a.classe_la_plus_proche_sinon] ?? "sans objet"], ["Raison technique", a.explication.join(" ; ")],
  ];
  return (
    <dl className="divide-y divide-ligne">
      {lignes.map(([nom, v]) => <div key={nom} className="grid gap-x-4 py-2 sm:grid-cols-[20rem_minmax(0,1fr)] vue:grid-cols-[17rem_minmax(0,1fr)] bas:leading-snug vue:py-[0.13rem] vue:text-[0.88rem] bas:py-0"><dt className="text-gris">{nom}</dt><dd className="break-words">{v}</dd></div>)}
    </dl>
  );
}

const ONGLETS = { mouvement: "Mouvement", corps: "Corps", decision: "Décision", etapes: "Étapes", evaluateur: "Évaluateur" };
/** `donnees` : squelette et mesures, `null` tant qu'ils ne sont pas chargés ou s'ils manquent. */
export default function Onglets({ a, chrono, donnees, seuil, t }) {
  const [choix, setChoix] = useState("mouvement");
  const barre = useRef(null);
  const noms = Object.keys(ONGLETS);
  const touche = (ev) => {
    const i = { ArrowRight: noms.indexOf(choix) + 1, ArrowLeft: noms.indexOf(choix) - 1, Home: 0, End: noms.length - 1 }[ev.key];
    if (i === undefined) return;
    ev.preventDefault();
    const n = (i + noms.length) % noms.length;
    setChoix(noms[n]);
    barre.current.children[n].focus();
  };
  const mesuree = donnees?.mesures && donnees.points.length > 0;
  const sansMesure = <p className="py-4 text-gris">Mesures du corps : {ABSENT} pour cette analyse.</p>;
  return (
    <Carte index={4} className="carte vue:flex vue:min-h-0 vue:flex-1 vue:flex-col vue:!py-2.5">
      <div className="-mt-1 mb-4 flex shrink-0 items-end gap-4 border-b border-ligne vue:mb-2.5 bas:mb-2">
        <div ref={barre} role="tablist" aria-label="Explications" onKeyDown={touche} className="flex min-w-0 overflow-x-auto [scrollbar-width:none]">
          {Object.entries(ONGLETS).map(([k, nom]) => (
            <button key={k} type="button" role="tab" id={`onglet-${k}`} aria-selected={choix === k} aria-controls="volet" tabIndex={choix === k ? 0 : -1} onClick={() => setChoix(k)}
              className={`min-h-11 shrink-0 border-b-[3px] px-1 text-[0.8rem] font-semibold -outline-offset-2 sm:px-4 sm:text-base vue:px-3 ${choix === k ? "border-sapin text-encre" : "border-transparent text-gris hover:text-encre"}`}>{nom}</button>))}
        </div>
        <p className="mb-2.5 ml-auto text-[0.88rem] whitespace-nowrap text-gris tabular-nums max-sm:hidden">{choix === "evaluateur" ? "Pour toute la vidéo" : <>Valeurs à <b className="text-encre">{secondes(t)}</b></>}</p>
      </div>
      <div role="tabpanel" id="volet" aria-labelledby={`onglet-${choix}`} className="pile:min-h-64 vue:min-h-0 vue:flex-1 vue:overflow-y-auto">
        {choix === "mouvement" && <Mouvement chrono={chrono} t={t} />}
        {choix === "corps" && (mesuree ? <Corps donnees={donnees} chrono={chrono} t={t} /> : sansMesure)}
        {choix === "decision" && <Decision chrono={chrono} donnees={donnees} seuil={seuil} t={t} />}
        {choix === "etapes" && (mesuree ? <Etapes donnees={donnees} chrono={chrono} seuil={seuil} t={t} /> : sansMesure)}
        {choix === "evaluateur" && <Evaluateur a={a} chrono={chrono} />}
      </div>
    </Carte>
  );
}
