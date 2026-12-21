// Composants repris de l'interface « prix des médicaments » (MLOps) et habillés avec le modèle choisi pour AYN² Care.
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "framer-motion";
import { Bell, Check, Eye, Footprints, TriangleAlert } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

/** Hauteur libre d'un bloc, en rem : chaque carte sait ainsi combien de lignes elle peut montrer sans défiler.
    `null` hors de la vue unique (téléphone) : la carte grandit alors avec son contenu. */
export function useHauteur() {
  const ref = useRef(null);
  const [rem, setRem] = useState(null);
  useLayoutEffect(() => {
    if (!ref.current || !window.ResizeObserver || !window.matchMedia) return undefined;
    const vue = window.matchMedia(VUE);
    const mesurer = () => setRem(vue.matches ? ref.current.clientHeight / parseFloat(getComputedStyle(document.documentElement).fontSize) : null);
    const observateur = new ResizeObserver(mesurer);
    observateur.observe(ref.current);
    vue.addEventListener("change", mesurer);
    return () => { observateur.disconnect(); vue.removeEventListener("change", mesurer); };
  }, []);
  return [ref, rem];
}
const VUE = "(min-width: 1024px) and (min-height: 600px)";
/** Vrai quand tout tient sur un écran (vue unique), faux quand la page défile (téléphone). */
export function useVueUnique() {
  const [vue, setVue] = useState(() => window.matchMedia?.(VUE).matches ?? false);
  useEffect(() => {
    const m = window.matchMedia?.(VUE);
    if (!m) return undefined;
    const lire = () => setVue(m.matches);
    m.addEventListener("change", lire);
    return () => m.removeEventListener("change", lire);
  }, []);
  return vue;
}
/** Nombre de lignes de `taille` rem qui tiennent ; `defaut` quand la page défile. */
export const places = (rem, taille, defaut) => (rem === null ? defaut : Math.max(1, Math.floor(rem / taille)));

/** Carte animée à l'apparition : léger glissement et fondu, en cascade (décalage par index). */
export function Carte({ className = "carte", index = 0, children, ...reste }) {
  const reduit = useReducedMotion();
  return (
    <motion.section className={`${className} p-5 vue:p-4`} initial={reduit ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: 0.04 + index * 0.05, ease: [0.22, 1, 0.36, 1] }} {...reste}>
      {children}
    </motion.section>
  );
}

/** Nombre qui défile jusqu'à sa valeur. */
export function ChiffreAnime({ valeur }) {
  const reduit = useReducedMotion();
  const mv = useMotionValue(reduit ? valeur : 0);
  const texte = useTransform(mv, (v) => String(Math.round(v)));
  useEffect(() => {
    if (reduit) { mv.set(valeur); return undefined; }
    return animate(mv, valeur, { duration: 0.8, ease: [0.22, 1, 0.36, 1] }).stop;
  }, [valeur, reduit, mv]);
  return <motion.span>{texte}</motion.span>;
}

export function EnTete({ titre, sousTitre, droite }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-[1.08rem] font-bold tracking-tight">{titre}</h2>
        {sousTitre && <p className="text-[0.9rem] text-gris">{sousTitre}</p>}
      </div>
      {droite}
    </div>
  );
}

/** Courbe miniature des indicateurs. Moins de deux points : rien, plutôt qu'une courbe décorative. */
export function Courbe({ valeurs, couleur }) {
  if (valeurs.length < 2) return null;
  const max = Math.max(...valeurs, 1);
  const pts = valeurs.map((v, i) => [2 + (i / (valeurs.length - 1)) * 106, 40 - (v / max) * 34]);
  const ligne = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [fx, fy] = pts.at(-1);
  return (
    <svg viewBox="0 0 112 44" className="h-9 w-[5.2rem] shrink-0 overflow-visible" aria-hidden>
      <polygon points={`2,44 ${ligne} 108,44`} fill={couleur} opacity="0.14" />
      <polyline points={ligne} fill="none" stroke={couleur} strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={fx} cy={fy} r="3.6" fill={couleur} />
    </svg>
  );
}

/** Indicateur chiffré : accueil et analyse du mouvement. */
export function Kpi({ index, titre, icone: Icone, tuile, valeur, puce, note, serie, couleur, sombre }) {
  return (
    <Carte index={index} className={`${sombre ? "carte-sapin" : "carte"} flex flex-col gap-1.5`}>
      <div className="flex items-center justify-between gap-2">
        <h2 className={`truncate ${sombre ? "text-brume" : "text-gris"}`}>{titre}</h2>
        <span className={`tuile !size-8 ${tuile}`}><Icone className="size-4" aria-hidden /></span>
      </div>
      <div className="flex items-center gap-3">
        {valeur === null ? <p className="text-gris">pas encore disponible</p>
          : <p className="chiffres text-[2.3rem] vue:max-xl:text-[1.9rem] leading-none font-bold whitespace-nowrap">{typeof valeur === "number" ? <ChiffreAnime valeur={valeur} /> : valeur}</p>}
        <p className={`min-w-0 text-[0.84rem] leading-tight ${sombre ? "text-brume" : "text-gris"}`}><span className="puce mb-0.5 !py-0">{puce}</span><br />{note}</p>
        <div className="ml-auto max-sm:hidden vue:max-xl:hidden"><Courbe valeurs={serie} couleur={couleur} /></div>
      </div>
    </Carte>
  );
}

/** Choix exclusif (Day / Today / Week du modèle). `options` : { valeur: libellé }. */
export function Segment({ options, valeur, onChange, nom }) {
  return (
    <div className="segment" role="group" aria-label={nom}>
      {Object.entries(options).map(([v, t]) => (
        <button key={v} type="button" aria-pressed={valeur === v} onClick={() => onChange(v)}>
          {valeur === v && <span className="absolute inset-0 rounded-full bg-white shadow-sm" />}
          <span className="relative">{t}</span>
        </button>
      ))}
    </div>
  );
}

// La couleur est toujours doublée d'un mot et d'une icône.
const PASTILLES = {
  en_attente: ["En attente", Bell, "puce-corail"],
  escaladee: ["Escaladée", TriangleAlert, "puce-corail"],
  acquittee: ["Prise en charge", Footprints, ""],
  annule: ["Annulée", Eye, "puce-lavande"],
  confirme: ["Alerte confirmée", Check, "puce-corail"],
};
export function Pastille({ etat }) {
  const [mot, Icone, ton] = PASTILLES[etat];
  return <span className={`puce ${ton}`}><Icone className="size-3.5" aria-hidden />{mot}</span>;
}

const PASTELS = ["#fdd7c6", "#e1dffd", "#dcf1ff", "#e5f6c7", "#fce3a6"];
export function Avatar({ chambre, rang }) {
  return (
    <span className="grid size-9 shrink-0 place-items-center rounded-full text-[0.85rem] font-bold" style={{ background: PASTELS[rang % PASTELS.length] }} aria-hidden>
      {chambre ? chambre.slice(0, 3) : "?"}
    </span>
  );
}

export function Panne({ children }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-2xl bg-ambre px-4 py-3 font-semibold">
      <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden /><div>{children}</div>
    </div>
  );
}

/** Infobulle commune aux graphiques. */
export function InfoBulle({ active, payload, rendu }) {
  if (!active || !payload?.length) return null;
  return <div className="rounded-xl bg-encre px-3 py-2 text-sm whitespace-nowrap text-white shadow-lg">{rendu(payload[0].payload)}</div>;
}
