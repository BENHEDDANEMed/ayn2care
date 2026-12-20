import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import * as api from "./api.js";

// Données communes à tous les écrans. L'API est interrogée toutes les 2 s : une alerte est donc visible partout en 3 s au plus.
const Contexte = createContext(null);
const VIDE = { evenements: null, analyses: [], sante: null };

export function FournisseurDonnees({ children }) {
  const [donnees, setDonnees] = useState(VIDE);
  const [panne, setPanne] = useState(null);
  const [cleRequise, setCleRequise] = useState(false);
  const [delaiEscalade, setDelai] = useState(null);
  const [message, setMessage] = useState(null);
  const [soignant, setSoignant] = useState(() => sessionStorage.getItem("soignant") ?? "");

  const actualiser = useCallback(async () => {
    try {
      const [evenements, analyses, sante] = await Promise.all([api.evenements(), api.analyses(), api.sante()]);
      const neuf = { evenements, analyses, sante };
      // rien de nouveau : on garde l'ancien objet, React ne redessine pas
      setDonnees((v) => (JSON.stringify(v) === JSON.stringify(neuf) ? v : neuf));
      setPanne(null);
      setCleRequise(false);
      return null;
    } catch (e) {
      setCleRequise(e.code === 401);
      setPanne(e.code === 401 ? null : e.message);
      return e.code;
    }
  }, []);

  useEffect(() => {
    actualiser();
    const id = setInterval(actualiser, 2000);
    return () => clearInterval(id);
  }, [actualiser]);

  useEffect(() => {
    if (!panne && !cleRequise && delaiEscalade === null) api.reglages().then((r) => setDelai(r.delai_escalade_s)).catch(() => {});
  }, [panne, cleRequise, delaiEscalade]);

  useEffect(() => {
    if (!message) return undefined;
    const id = setTimeout(() => setMessage(null), 5000);
    return () => clearTimeout(id);
  }, [message]);

  useEffect(() => sessionStorage.setItem("soignant", soignant), [soignant]);

  /** « J'y vais ». L'API ne garde que le premier accusé : si un collègue a été plus rapide, on le dit. */
  const prendreEnCharge = useCallback(async (e) => {
    const nom = soignant.trim() || "Équipe de nuit";
    try {
      const r = await api.accuser(e.id, nom);
      setMessage(r.ack_par === nom ? "C'est noté, vous prenez l'alerte en charge." : `Déjà prise en charge par ${r.ack_par}.`);
    } catch (err) {
      setMessage(err.message);
    }
    await actualiser();
  }, [soignant, actualiser]);

  const valeur = useMemo(() => ({ ...donnees, panne, cleRequise, delaiEscalade, message, setMessage, soignant, setSoignant, actualiser, prendreEnCharge }),
    [donnees, panne, cleRequise, delaiEscalade, message, soignant, actualiser, prendreEnCharge]);
  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>;
}

export const useDonnees = () => useContext(Contexte);

/** Heure courante en secondes, remise à jour chaque seconde (comptes à rebours, frise). */
export function useMaintenant() {
  const [t, setT] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const id = setInterval(() => setT(Date.now() / 1000), 1000);
    return () => clearInterval(id);
  }, []);
  return t;
}
