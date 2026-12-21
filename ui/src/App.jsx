import { MotionConfig } from "framer-motion";
import { Navigate, Route, Routes } from "react-router-dom";
import Cadre from "./composants/Cadre.jsx";
import { FournisseurDonnees } from "./donnees.jsx";
import Alertes from "./pages/Alertes.jsx";
import Analyser from "./pages/Analyser.jsx";
import Direct from "./pages/Direct.jsx";
import Poste from "./pages/Poste.jsx";
import Resultat from "./pages/Resultat.jsx";
import Zones from "./pages/Zones.jsx";

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
    <FournisseurDonnees>
      <Cadre>
        <Routes>
          <Route path="/" element={<Poste />} />
          <Route path="/direct" element={<Direct />} />
          <Route path="/analyser" element={<Analyser />} />
          <Route path="/analyses/:id" element={<Resultat />} />
          <Route path="/analyses/:id/zones" element={<Zones />} />
          <Route path="/alertes" element={<Alertes />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Cadre>
    </FournisseurDonnees>
    </MotionConfig>
  );
}
