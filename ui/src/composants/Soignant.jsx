import { UserRound } from "lucide-react";
import { useDonnees } from "../donnees.jsx";

/** Nom enregistré avec « J'y vais ». Sans nom : « Équipe de nuit ». */
export default function Soignant() {
  const { soignant, setSoignant } = useDonnees();
  return (
    <label className="relative block">
      <span className="sr-only">Soignant de garde</span>
      <input className="champ !rounded-full !pr-12" maxLength={80} placeholder="Soignant de garde : votre nom" value={soignant} onChange={(e) => setSoignant(e.target.value)} />
      <span className="absolute top-1/2 right-1.5 grid size-9 -translate-y-1/2 place-items-center rounded-full bg-[#101a14] text-white" aria-hidden><UserRound className="size-4" /></span>
    </label>
  );
}
