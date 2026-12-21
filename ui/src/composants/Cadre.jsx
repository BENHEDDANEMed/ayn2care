import { AnimatePresence, motion } from "framer-motion";
import { Bell, Camera, FlaskConical, LayoutDashboard, Video } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, useLocation, useNavigationType } from "react-router-dom";
import { definirCle } from "../api.js";
import { useDonnees } from "../donnees.jsx";
import { BANDEAU_DEMO, estOuverte, parUrgence, pluriel } from "../textes.js";
import CarteAlerte from "./CarteAlerte.jsx";
import { Panne } from "./ui.jsx";
import Urgence, { useVues } from "./Urgence.jsx";

const LIENS = [
  { vers: "/", nom: "Poste de nuit", icone: LayoutDashboard },
  { vers: "/direct", nom: "Direct", icone: Camera },
  { vers: "/analyser", nom: "Analyser une vidéo", icone: Video },
  { vers: "/alertes", nom: "Alertes", icone: Bell },
];

/** Colonne d'icônes du modèle ; le nom apparaît au survol et au clavier. Sur téléphone : barre en bas, noms visibles. */
function Navigation({ ouvertes }) {
  return (
    <nav aria-label="Navigation principale"
      className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-ligne bg-fond py-1.5 md:sticky md:top-0 md:h-dvh md:w-20 md:shrink-0 md:flex-col md:items-center md:justify-start md:gap-3 md:border-0 md:py-6 vue:w-[4.6rem] vue:py-4">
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
export function Titre({ titre, onglet = titre, sousTitre, children }) {
  const { sante } = useDonnees();
  useEffect(() => { document.title = `${onglet} · AYN² Care`; }, [onglet]);
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-3 vue:flex-nowrap">
      <div className="md:mr-auto vue:shrink-0">
        <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight">{titre}</h1>
        <p className="text-gris">{sousTitre}</p>
      </div>
      {sante?.demo && (
        <p className="flex items-center gap-2.5 rounded-2xl bg-[#e2e5d8] px-4 py-2 text-[0.85rem] leading-snug pile:max-w-[27rem]">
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
    <motion.div initial={{ y: -20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ opacity: 0 }} className="carte-sapin shrink-0 p-2 md:flex md:items-center">
      <div className="flex-1"><CarteAlerte key={ouvertes[0].id} e={ouvertes[0]} large /></div>
      {ouvertes.length > 1 && (
        <NavLink to="/alertes" className="inline-flex min-h-11 items-center px-4 font-semibold underline underline-offset-4">
          {ouvertes.length > 2 ? `${ouvertes.length - 1} autres alertes` : "1 autre alerte"}
        </NavLink>
      )}
    </motion.div>
  );
}

/** Demandée seulement quand l'API répond 401. */
function CleAcces() {
  const { actualiser } = useDonnees();
  const [refusee, setRefusee] = useState(false);
  const envoyer = async (e) => {
    e.preventDefault();
    setRefusee(false);
    definirCle(new FormData(e.currentTarget).get("cle"));
    setRefusee((await actualiser()) === 401);
  };
  return (
    <form onSubmit={envoyer} className="flex shrink-0 flex-wrap items-end gap-3 rounded-2xl bg-[#e2e5d8] p-4">
      <label className="flex-1 font-semibold">Clé d'accès
        <input name="cle" type="password" required autoComplete="off" className="champ mt-1" />
      </label>
      <button className="min-h-11 rounded-full bg-[#101a14] px-5 font-semibold text-white">Valider</button>
      {refusee && <p role="alert" className="w-full font-semibold">Clé d'accès incorrecte.</p>}
    </form>
  );
}

export default function Cadre({ children }) {
  const { pathname } = useLocation();
  const parNavigateur = useNavigationType() === "POP"; // Précédent / Suivant : le navigateur replace lui-même la page
  const main = useRef(null);
  const ancienne = useRef(pathname);
  useEffect(() => {
    if (ancienne.current === pathname) return;
    ancienne.current = pathname;
    if (parNavigateur) return;
    window.scrollTo(0, 0);
    main.current.scrollTop = 0; // en vue unique, c'est <main> qui défile
    main.current.focus({ preventScroll: true });
  }, [pathname, parNavigateur]);
  const { sante, evenements, panne, message, cleRequise } = useDonnees();
  const ouvertes = (evenements ?? []).filter(estOuverte).sort(parUrgence);
  const [nouvelles, voir] = useVues(ouvertes);
  const urgence = nouvelles.length > 0 && pathname !== "/alertes"; // cette page montre déjà tout
  return (
    <div className="flex min-h-screen vue:h-dvh vue:min-h-0">
      <Navigation ouvertes={ouvertes.length} />
      <main ref={main} tabIndex={-1} className="outline-none! flex min-w-0 flex-1 flex-col gap-4 px-4 pt-5 pb-24 md:pr-7 md:pb-8 md:pl-2 vue:gap-3 vue:overflow-y-auto vue:py-3 vue:pr-4">
        {cleRequise && <CleAcces />}
        {panne && <Panne>{panne} <span className="font-normal">Lancez <b>demarrer.cmd</b> si ce n'est pas fait. La page se reconnecte toute seule.</span></Panne>}
        {sante?.modele_erreur && <Panne>Nouveau modèle refusé : {sante.modele_erreur}. <span className="font-normal">Le précédent reste en service.</span></Panne>}
        <AnimatePresence>
          {ouvertes.length > 0 && !urgence && !["/", "/alertes"].includes(pathname) && <Bandeau ouvertes={ouvertes} />}
        </AnimatePresence>
        {children}
      </main>
      <AnimatePresence>{urgence && <Urgence key="urgence" nouvelles={nouvelles} voir={voir} />}</AnimatePresence>
      <div aria-live="polite" className="fixed bottom-24 left-1/2 z-50 -translate-x-1/2 md:bottom-8">
        {message && <p className="rounded-full bg-[#101a14] px-5 py-3 font-semibold text-white shadow-xl">{message}</p>}
      </div>
    </div>
  );
}
