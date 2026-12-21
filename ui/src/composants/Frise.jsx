// Frise du lecteur : score, seuil, chute et moments clés sur la même ligne de temps. Un clic ou une flèche déplace la vidéo.
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { placer } from "../analyse.js";
import { score, secondes } from "../textes.js";

const TEINTES = { chute: "bg-rouille", descente: "bg-[#6049d6]", suspecte: "bg-pierre", alerte: "bg-encre", annulee: "bg-[#6049d6]" };
const MOTS = { chute: "text-rouille", descente: "text-[#4a35b5]", annulee: "text-[#4a35b5]" };

/** Largeur réelle d'un élément et taille du texte, pour placer des étiquettes qui ne se touchent pas. */
function useLargeur(defaut) {
  const ref = useRef(null);
  const [l, setL] = useState([defaut, 16]);
  useLayoutEffect(() => {
    if (!ref.current || !window.ResizeObserver) return undefined;
    const o = new ResizeObserver(() => ref.current && setL([ref.current.clientWidth || defaut, parseFloat(getComputedStyle(document.documentElement).fontSize) || 16]));
    o.observe(ref.current);
    return () => o.disconnect();
  }, [defaut]);
  return [ref, l];
}

/** Trait entre des points { t, v } (v de 0 à 1) ; un `null` coupe le trait. */
export function Trace({ points, duree, epaisseur = 3 }) {
  const morceaux = useMemo(() => {
    const m = [[]];
    for (const p of points) if (p.v === null) m.push([]); else m.at(-1).push(`${(p.t / duree) * 100},${100 - p.v * 100}`);
    return m.filter((x) => x.length > 1);
  }, [points, duree]);
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible" aria-hidden>
      {morceaux.map((m, i) => <polyline key={i} points={m.join(" ")} fill="none" stroke="var(--color-sapin)" strokeWidth={epaisseur} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />)}
    </svg>
  );
}

/** Rien n'est montré avant que le système ne l'ait su : un score à `t_dispo`, la chute à l'instant de la décision. */
export default function Frise({ chrono, seuil, reperes, t, pas, aller }) {
  const [ref, [largeur, rem]] = useLargeur(800);
  const duree = chrono.duree_s;
  const x = (s) => `${Math.min(100, (s / duree) * 100)}%`;
  const etiquettes = useMemo(() => placer(reperes, duree, largeur, rem), [reperes, duree, largeur, rem]);
  const lignes = Math.max(1, ...etiquettes.map((r) => r.ligne + 1)); // place réservée dès le début : la frise ne saute pas
  const points = useMemo(() => chrono.courbe.filter((c) => c.t_dispo <= t + 1e-6).map((c) => ({ t: c.t, v: c.probas.chute })), [chrono, t]);
  const decides = chrono.evenements.filter((e) => e.t_alerte_s <= t + 1e-6);
  const connus = etiquettes.filter((r) => r.connu <= t + 1e-6);
  return (
    <div ref={ref} className="relative mt-3 select-none vue:mt-2">
      <div className="relative" style={{ height: `${lignes * 1.35}rem` }}>
        {connus.map((r) => (
          <span key={`${r.type}${r.id}`} className={`absolute text-[0.86rem] leading-tight font-bold whitespace-nowrap ${MOTS[r.type] ?? ""}`} style={{ left: r.x, top: `${r.ligne * 1.35}rem` }}>{r.texte} {secondes(r.t)}</span>))}
      </div>
      <div className="frise relative h-20 rounded-lg vue:h-16 bg-piste">
        {decides.map((e) => (
          // une descente d'une seule fenêtre reste visible
          <span key={e.id} className={`absolute inset-y-0 ${e.statut === "annule" ? "bg-lavande-pale" : "bg-corail-pale"}`} style={{ left: x(e.debut_s), width: `max(4px, calc(${x(e.fin_s)} - ${x(e.debut_s)}))` }} />))}
        <span className="absolute inset-x-0 border-t border-dashed border-gris" style={{ top: `${100 - seuil * 100}%` }} />
        <span className="absolute left-2 -translate-y-full text-[0.82rem] text-gris" style={{ top: `${100 - seuil * 100}%` }}>seuil {score(seuil)}</span>
        <Trace points={points} duree={duree} />
        {connus.map((r) => <span key={`${r.type}${r.id}`} className={`absolute -top-1 bottom-0 w-0.5 -translate-x-1/2 ${TEINTES[r.type]}`} style={{ left: x(r.t) }} />)}
        <span className="pointer-events-none absolute -top-1 -bottom-2.5 w-[3px] -translate-x-1/2 bg-encre" style={{ left: x(t) }} aria-hidden><span className="absolute -bottom-1.5 left-1/2 size-4 -translate-x-1/2 rounded-full border-[3px] border-white bg-encre shadow" /></span>
        {/* le vrai curseur, invisible, couvre toute la frise : clic, glissement et clavier */}
        <input type="range" min={0} max={duree} step={pas} value={t} onChange={(ev) => aller(Number(ev.target.value))}
          aria-label="Instant de la scène" aria-valuetext={secondes(t)} className="curseur-frise" />
      </div>
      <p className="mt-2 text-[0.86rem] text-gris">{!chrono.courbe.length ? "Aucun score : la vidéo est trop courte ou la personne trop peu visible."
        : points.length ? "Score de chute donné par le modèle, de 0 à 100." : `Pas encore de score : le modèle attend 3 secondes de vidéo (premier score à ${secondes(chrono.courbe[0].t_dispo)}).`}</p>
    </div>
  );
}
