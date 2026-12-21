// Panneau d'une nouvelle alerte : il attire l'œil une fois. « J'ai vu » le réduit au bandeau ; il revient si l'alerte est escaladée.
import { motion } from "framer-motion";
import { Bell, Eye } from "lucide-react";
import { useState } from "react";
import { heure, pluriel } from "../textes.js";
import CarteAlerte from "./CarteAlerte.jsx";

// l'état fait partie de la clé : une alerte vue mais laissée sans réponse redevient urgente à l'escalade
const cle = (e) => `${e.id}-${e.alerte}`;

/** Alertes déjà vues sur ce poste, gardées pour l'onglet. Vu ne veut pas dire pris en charge : l'escalade continue. */
export function useVues(ouvertes) {
  const [vues, setVues] = useState(() => JSON.parse(sessionStorage.getItem("vues") ?? "[]"));
  const voir = () => {
    const l = ouvertes.map(cle); // les alertes fermées sortent de la liste
    sessionStorage.setItem("vues", JSON.stringify(l));
    setVues(l);
  };
  return [ouvertes.filter((e) => !vues.includes(cle(e))), voir];
}

export default function Urgence({ nouvelles, voir }) {
  const e = nouvelles[0];
  return (
    <motion.section aria-label="Alerte urgente" className="fixed inset-x-3 top-3 z-50 md:left-auto md:w-[30rem]"
      initial={{ y: -60, scale: 0.92, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: -30, scale: 0.8, opacity: 0, transition: { duration: 0.25 } }} transition={{ type: "spring", stiffness: 320, damping: 20 }}>
      <span className="absolute inset-0 animate-pulse rounded-[1.4rem] ring-8 ring-corail/60" aria-hidden />
      <div className="carte-sapin relative flex flex-col gap-3 p-4 shadow-2xl">
        <div className="flex items-center gap-3">
          <span className="relative grid size-11 shrink-0 place-items-center rounded-full bg-corail text-encre">
            <span className="absolute inset-0 animate-ping rounded-full bg-corail opacity-60" aria-hidden /><Bell className="relative size-5" aria-hidden /></span>
          <div className="flex-1 leading-tight">
            <h2 className="text-xl font-bold tracking-tight">{e.alerte === "escaladee" ? "Urgent : toujours sans réponse" : "Urgent : chute détectée"}</h2>
            <p className="text-brume tabular-nums">Alerte à {heure(e.alerte_le, true)}{nouvelles.length > 1 && ` · ${pluriel(nouvelles.length - 1, "autre")}`}</p>
          </div>
          <button type="button" className="bouton bouton-fantome !px-4" onClick={voir}><Eye className="size-4.5" aria-hidden />J'ai vu</button>
        </div>
        <CarteAlerte key={e.id} e={e} />
      </div>
    </motion.section>
  );
}
