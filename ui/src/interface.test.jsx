import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import { chambres, chambresPrioritaires, elements, frise, indicateurs, parRaison } from "./nuit.js";
import { duree, erreurAnalyse, lieu, parUrgence, phrase, secondes, troisReponses } from "./textes.js";

const ev = (id, o = {}) => {
  const e = { id, analyse_id: `a${id}`, statut: "confirme", raison: "au sol, immobile", confiance: 1, alerte_le: null, ack_le: null,
    ack_par: null, verdict_soignant: null, chambre: "1", ...o };
  return { alerte: e.statut === "annule" ? null : e.ack_le ? "acquittee" : "en_attente", ...e };
};

describe("Textes", () => {
  it("écrit les nombres et les lieux en français", () => {
    expect([secondes(4.66), duree(72), duree(-3), duree(3700)]).toEqual(["4,7 s", "1 min 12 s", "0 s", "1 h 01 min"]);
    expect([lieu({ chambre: "12" }), lieu({ chambre: "Salon" }), lieu({})]).toEqual(["Chambre 12", "Salon", "Chambre non précisée"]);
  });
  it("retire le préfixe et montre une raison inconnue telle quelle", () => {
    expect(phrase("alerte du modèle annulée : la personne s'est relevée")).toBe("La personne s'est relevée. Pas d'alerte.");
    expect(phrase("raison nouvelle")).toBe("raison nouvelle");
  });
  it("répond aux trois questions", () => {
    const a = { verdict: "chute", debut_s: 5, explication: ["au sol, immobile"], chambre: "12" };
    expect(troisReponses(a, [ev(1)])).toEqual(["Chute détectée à 5,0 s", "La personne est au sol et ne bouge plus.", "Allez voir la chambre 12."]);
    expect(troisReponses({ ...a, verdict: "pas de chute", explication: ["aucune descente suspecte"] }, [])[2]).toBe("Rien à faire.");
    expect(erreurAnalyse("module manquant pour lire une vidéo : imageio")[0]).toContain("module");
  });
  it("met les alertes escaladées d'abord, puis les plus anciennes", () => {
    const l = [ev(1, { alerte_le: 5 }), ev(2, { alerte_le: 3 }), ev(3, { alerte_le: 9, alerte: "escaladee" })];
    expect(l.sort(parUrgence).map((e) => e.id)).toEqual([3, 2, 1]);
  });
});

describe("Poste de nuit", () => {
  it("n'invente aucun chiffre quand il n'y a pas de données", () => {
    expect(indicateurs([])).toMatchObject({ ouvertes: 0, delaiMoyen: null, ouvertesDansLeTemps: [], serieAnnulees: [] });
  });
  it("calcule les indicateurs à partir des événements", () => {
    const k = indicateurs([ev(1, { alerte_le: 100, ack_le: 110, verdict_soignant: "fausse_alarme" }), ev(2, { alerte_le: 105, ack_le: 135 }),
      ev(3, { alerte_le: 200 }), ev(4, { statut: "annule" })]);
    expect(k).toMatchObject({ ouvertes: 1, delaiMoyen: 20, annulees: 1, fausses: 1, descentes: 4, ouvertesDansLeTemps: [1, 2, 1, 0, 1] });
  });
  it("place les blocs à l'heure réelle et réunit ceux qui se touchent", () => {
    const T = 1_800_000_000;
    const el = elements([ev(1, { alerte_le: T - 1800, ack_le: T - 1790, chambre: "4" }), ev(2, { alerte_le: T - 30, chambre: "4" }),
      ev(3, { statut: "annule", chambre: "4" }), ev(9, { alerte_le: T - 9999 })],
    [{ id: "z", cree_le: T - 900, chambre: "12", etat: "termine" }, { id: "a3", cree_le: T - 60, chambre: "4", etat: "termine" }]);
    const { lignes, reperes } = frise(el, T, 3600);
    expect(chambresPrioritaires(lignes, 6).map((l) => l.chambre)).toEqual(["4", "12"]); // l'alerte trop ancienne n'y est pas
    expect(chambresPrioritaires(lignes, 1).map((l) => l.chambre)).toEqual(["4"]);       // la plus urgente d'abord
    const [g, d] = lignes.find((l) => l.chambre === "4").blocs;
    expect(g.droite).toBeCloseTo(30); // 30 min avant « maintenant » (80 %) sur une heure
    expect(d).toMatchObject({ n: 2, etat: "en_attente", analyse: "a2" });
    expect(d.droite).toBeLessThanOrEqual(80);
    expect(reperes.length).toBeGreaterThan(2);
  });
  it("donne l'état de chaque chambre et compte les raisons", () => {
    const e = [ev(1, { alerte_le: 1, ack_le: 2, chambre: "4" }), ev(2, { alerte_le: 3, chambre: "4" }), ev(3, { alerte_le: 1, ack_le: 2, chambre: "5" }),
      ev(4, { alerte_le: 1, ack_le: 2, chambre: "12", verdict_soignant: "autre" }), ev(5, { statut: "annule", raison: "la personne s'est relevée", chambre: "7" })];
    const el = elements(e, [{ id: "a5", cree_le: 1, chambre: "7", etat: "termine" }]);
    expect(chambres(el, e).map((c) => [c.nom, c.etat])).toEqual([["4", "alerte"], ["5", "constat"], ["7", "calme"], ["12", "calme"]]);
    expect(parRaison(e).map((r) => [r.nom, r.total, r.confirme])).toEqual([["Au sol", 4, true], ["Relevée", 1, false]]);
  });
});

describe("Écrans", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });
  const servir = (evenements, accuse) => vi.stubGlobal("fetch", vi.fn(async (url, o) => {
    const corps = url.endsWith("/ack") ? accuse(JSON.parse(o.body)) : url === "/api/v1/events" ? evenements
      : url === "/api/health" ? { demo: true } : url === "/api/v1/settings" ? { delai_escalade_s: 60 } : [];
    return { ok: true, status: 200, json: async () => corps };
  }));
  const ouvrir = (page) => render(<MemoryRouter initialEntries={[page]}><App /></MemoryRouter>);

  it("montre l'alerte sur une autre page, et « J'y vais » l'envoie à l'API avec le nom du soignant", async () => {
    sessionStorage.setItem("soignant", "Inès");
    servir([ev(7, { alerte_le: Date.now() / 1000, chambre: "12" })], (c) => ({ ack_par: c.par }));
    ouvrir("/analyser");
    expect(await screen.findByRole("alert")).toHaveTextContent("Chambre 12. La personne est au sol et ne bouge plus.");
    fireEvent.click(screen.getByText("J'y vais"));
    expect(await screen.findByText("C'est noté, vous prenez l'alerte en charge.")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/v1/events/7/ack", expect.objectContaining({ body: JSON.stringify({ par: "Inès" }) }));
  });
  it("dit qu'un collègue a été plus rapide", async () => {
    servir([ev(7, { alerte_le: Date.now() / 1000 })], () => ({ ack_par: "Sami" }));
    ouvrir("/alertes");
    fireEvent.click(await screen.findByText("J'y vais"));
    expect(await screen.findByText("Déjà prise en charge par Sami.")).toBeInTheDocument();
  });
  it("signale une API arrêtée en français", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    ouvrir("/");
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("L'API ne répond pas."));
  });
});

describe("Clé d'accès", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });
  it("demande la clé sur un refus, puis l'envoie dans l'en-tête", async () => {
    const appels = [];
    vi.stubGlobal("fetch", vi.fn(async (url, options = {}) => {
      appels.push(options.headers?.["X-Cle-API"]);
      const ok = options.headers?.["X-Cle-API"] === "une-cle-de-test-assez-longue" || url.endsWith("/health");
      return { ok, status: ok ? 200 : 401, json: async () => (ok ? (url.endsWith("/health") ? {} : []) : { detail: "clé" }) };
    }));
    render(<MemoryRouter><App /></MemoryRouter>);
    const champ = await screen.findByLabelText("Clé d'accès");
    fireEvent.change(champ, { target: { value: "une-cle-de-test-assez-longue" } });
    fireEvent.click(screen.getByRole("button", { name: "Valider" }));
    await waitFor(() => expect(screen.queryByLabelText("Clé d'accès")).toBeNull());
    expect(appels).toContain("une-cle-de-test-assez-longue");
  });
});
