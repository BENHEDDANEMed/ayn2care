// Panneau d'une nouvelle alerte : il attire l'œil une fois. On le ferme (croix, Échap) ou on le glisse sur le côté ;
// il laisse un rond avec le nombre d'alertes. Il revient pour une nouvelle alerte ou une escalade.
import { motion } from "framer-motion";
import { Bell, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { court, duree, heure, lieu, pluriel } from "../textes.js";
import CarteAlerte from "./CarteAlerte.jsx";

const GLISSE_PX = 90; // distance à partir de laquelle le panneau part

// l'état fait partie de la clé : une alerte vue mais laissée sans réponse redevient urgente à l'escalade
const cle = (e) => `${e.id}-${e.alerte}`;

/** Alertes déjà vues sur ce poste, gardées pour l'onglet. Vu ne veut pas dire pris en charge : l'escalade continue. */
export function useVues(ouvertes) {
  const [vues, setVues] = useState(() => JSON.parse(sessionStorage.getItem("vues") ?? "[]"));
  const garder = (l) => { sessionStorage.setItem("vues", JSON.stringify(l)); setVues(l); };
  return [ouvertes.filter((e) => !vues.includes(cle(e))), () => garder(ouvertes.map(cle)), () => garder([])]; // les alertes fermées sortent de la liste
}

export default function Urgence({ nouvelles, voir }) {
  const e = nouvelles[0];
  const fermer = useRef(voir);
  fermer.current = voir;
  useEffect(() => {
    const touche = (ev) => ev.key === "Escape" && fermer.current();
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, []);
  return (
    <motion.section aria-label="Alerte urgente" className="fixed inset-x-3 top-3 z-50 cursor-grab touch-pan-y select-none active:cursor-grabbing md:left-auto md:w-[27rem]"
      drag="x" dragSnapToOrigin dragElastic={0.8}
      onDragEnd={(_, i) => { if (Math.abs(i.offset.x) > GLISSE_PX) voir(); }}
      initial={{ y: -60, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.2 } }} transition={{ type: "spring", stiffness: 320, damping: 24 }}>
      <span className="absolute inset-0 animate-pulse rounded-[1.4rem] ring-4 ring-corail/60" aria-hidden />
      <div className="carte-sapin relative flex flex-col gap-2 p-3 shadow-2xl">
        <div className="flex items-center gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-corail text-encre"><Bell className="size-4.5" aria-hidden /></span>
          <div className="min-w-0 flex-1 leading-tight">
            <h2 className="font-bold tracking-tight">{e.alerte === "escaladee" ? "Urgent : toujours sans réponse" : "Urgent : chute détectée"}</h2>
            <p className="text-[0.88rem] text-brume tabular-nums">Alerte à {heure(e.alerte_le, true)}{nouvelles.length > 1 && ` · ${pluriel(nouvelles.length - 1, "autre")}`}</p>
          </div>
          <button type="button" className="bouton bouton-fantome size-11 !p-0" onClick={voir} aria-label="Fermer le panneau, l'alerte reste ouverte" title="Fermer (Échap), ou glisser sur le côté"><X className="size-5" aria-hidden /></button>
        </div>
        <CarteAlerte key={e.id} e={e} compacte />
      </div>
    </motion.section>
  );
}

/** Page d'une analyse : la même alerte sur une ligne, au-dessus du contenu, sans rien recouvrir. */
export function BarreAlerte({ alertes, voir }) {
  const { prendreEnCharge, delaiEscalade } = useDonnees();
  const e = alertes[0];
  const depuis = useMaintenant() - e.alerte_le;
  const reste = delaiEscalade === null ? null : Math.ceil(delaiEscalade - depuis);
  const suite = e.alerte === "escaladee" ? "escaladée" : reste === null ? null : reste > 0 ? `Escalade dans ${duree(reste)}` : "Escalade en cours";
  return (
    <section aria-label="Autre alerte" className="carte-sapin flex shrink-0 items-center gap-2 !rounded-full py-1 pr-1 pl-4">
      <Bell className="size-4.5 shrink-0 text-corail" aria-hidden />
      <p className="min-w-0 flex-1 truncate"><span role="alert"><b><span className="max-sm:sr-only">Autre alerte : </span>{lieu(e)}</b><span className="text-brume"> · {heure(e.alerte_le)}<span className="max-sm:sr-only"> · {court(e.raison)}</span></span></span>{/* hors de role=alert : le compte à rebours n'est pas relu chaque seconde */}{suite && <span className="text-brume tabular-nums max-sm:sr-only"> · {suite}</span>}</p>
      <button type="button" className="bouton !px-4" aria-label={`J'y vais, ${lieu(e)}`} onClick={() => prendreEnCharge(e)}>J'y vais</button>
      <Link to="/alertes" className="bouton bouton-fantome !px-4 max-sm:!hidden">{alertes.length > 1 ? `Tout voir (${alertes.length})` : "Voir"}</Link>
      <button type="button" className="bouton bouton-fantome size-11 shrink-0 !p-0" onClick={voir} aria-label="Fermer la barre, l'alerte reste ouverte" title="Fermer"><X className="size-5" aria-hidden /></button>
    </section>
  );
}

/** Ce qui reste après la fermeture : un rond en bas de la colonne d'icônes, où il ne cache rien. Un clic rouvre le panneau.
    Sur téléphone, la barre du bas montre déjà « Alertes » avec son point rouge. */
export function PastilleAlerte({ ouvertes, rouvrir }) {
  const n = ouvertes.length;
  return (
    <motion.button type="button" onClick={rouvrir} aria-label={`${pluriel(n, "alerte")} sans réponse, rouvrir le panneau`}
      title={n > 1 ? `${n} alertes sans réponse` : `${lieu(ouvertes[0])} : sans réponse`}
      className="fixed bottom-4 left-2.5 z-40 grid size-11 place-items-center rounded-full bg-corail text-encre shadow-lg max-md:hidden"
      initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.6, opacity: 0 }}>
      <span className="absolute inset-0 animate-ping rounded-full bg-corail opacity-40" aria-hidden />
      <Bell className="relative size-5" aria-hidden />
      <b className="absolute -top-1 -right-1 grid h-5 min-w-5 place-items-center rounded-full bg-encre px-1 text-[0.75rem] text-white tabular-nums">{n}</b>
    </motion.button>
  );
}
