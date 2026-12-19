import { AnimatePresence, motion } from "framer-motion";
import { Bell, FlaskConical, LayoutDashboard, Video } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { useDonnees } from "../donnees.jsx";
import { BANDEAU_DEMO, estOuverte, parUrgence, pluriel } from "../textes.js";
import CarteAlerte from "./CarteAlerte.jsx";
import { Panne } from "./ui.jsx";

const LIENS = [
  { vers: "/", nom: "Poste de nuit", icone: LayoutDashboard },
  { vers: "/analyser", nom: "Analyser une vidéo", icone: Video },
  { vers: "/alertes", nom: "Alertes", icone: Bell },
];

/** Colonne d'icônes du modèle ; le nom apparaît au survol et au clavier. Sur téléphone : barre en bas, noms visibles. */
function Navigation({ ouvertes }) {
  return (
    <nav aria-label="Navigation principale"
      className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-ligne bg-fond py-1.5 md:sticky md:top-0 md:h-screen md:w-20 md:shrink-0 md:flex-col md:items-center md:justify-start md:gap-3 md:border-0 md:py-6">
      <img src="/favicon.svg" alt="AYN² Care" className="mb-3 hidden size-12 md:block" />
      {LIENS.map(({ vers, nom, icone: Icone }) => (
        <NavLink key={vers} to={vers} end={vers === "/"} aria-label={vers === "/alertes" && ouvertes ? `${nom}, ${pluriel(ouvertes, "ouverte")}` : nom}
          className={({ isActive }) => `group relative flex min-h-12 flex-col items-center justify-center rounded-2xl px-3 md:size-12 md:px-0 ${
            isActive ? "bg-[#101a14] text-white" : "text-[#3c4741] hover:bg-[#dfe2d6]"}`}>
          <Icone className="size-5" aria-hidden />
          {vers === "/alertes" && ouvertes > 0 && <span className="absolute top-2 right-2 size-2.5 rounded-full bg-corail ring-2 ring-fond" />}
          <span className="text-xs font-semibold md:pointer-events-none md:absolute md:left-14 md:rounded-lg md:bg-[#101a14] md:px-3 md:py-1.5 md:text-sm md:whitespace-nowrap md:text-white md:opacity-0 md:group-hover:opacity-100 md:group-focus-visible:opacity-100">{nom}</span>
        </NavLink>
      ))}
    </nav>
  );
}

/** En-tête de page : titre, sous-titre, action à droite. */
export function Titre({ titre, sousTitre, children }) {
  const { sante } = useDonnees();
  return (
    <header className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <div className="md:mr-auto">
        <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight">{titre}</h1>
        <p className="text-gris">{sousTitre}</p>
      </div>
      {sante?.demo && (
        <p className="flex max-w-[27rem] items-center gap-2.5 rounded-2xl bg-[#e2e5d8] px-4 py-2 text-[0.85rem] leading-snug">
          <FlaskConical className="size-4 shrink-0" aria-hidden />{BANDEAU_DEMO}
        </p>
      )}
      {children}
    </header>
  );
}

/** Alerte visible sur toutes les pages, sauf sur les deux écrans qui la montrent déjà. */
function Bandeau({ ouvertes }) {
  return (
    <motion.div initial={{ y: -20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ opacity: 0 }} className="carte-sapin p-2.5">
      <CarteAlerte key={ouvertes[0].id} e={ouvertes[0]} large />
      {ouvertes.length > 1 && (
        <NavLink to="/alertes" className="mt-1 inline-flex min-h-11 items-center px-4 font-semibold underline underline-offset-4">
          Voir {ouvertes.length > 2 ? `les ${ouvertes.length - 1} autres alertes` : "l'autre alerte"}
        </NavLink>
      )}
    </motion.div>
  );
}

export default function Cadre({ children }) {
  const { pathname } = useLocation();
  const { evenements, panne, message } = useDonnees();
  const ouvertes = (evenements ?? []).filter(estOuverte).sort(parUrgence);
  return (
    <div className="flex min-h-screen">
      <Navigation ouvertes={ouvertes.length} />
      <main className="mx-auto grid w-full max-w-[1560px] min-w-0 flex-1 grid-cols-[minmax(0,1fr)] content-start gap-4 px-4 pt-5 pb-24 md:pr-7 md:pb-8 md:pl-2">
        {panne && <Panne>{panne} <span className="font-normal">Les données affichées peuvent être anciennes. Nouvel essai automatique.</span></Panne>}
        <AnimatePresence>
          {ouvertes.length > 0 && !["/", "/alertes"].includes(pathname) && <Bandeau ouvertes={ouvertes} />}
        </AnimatePresence>
        {children}
      </main>
      <div aria-live="polite" className="fixed bottom-24 left-1/2 z-50 -translate-x-1/2 md:bottom-8">
        {message && <p className="rounded-full bg-[#101a14] px-5 py-3 font-semibold text-white shadow-xl">{message}</p>}
      </div>
    </div>
  );
}
