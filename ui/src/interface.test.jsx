import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { etapeA, evenementA, fenetreA, placer, principal, regles, reperes, voisins } from "./analyse.js";
import App from "./App.jsx";
import CarteAlerte from "./composants/CarteAlerte.jsx";
import { FournisseurDonnees } from "./donnees.jsx";
import { actionA, boite, borner, cadre, etape, garderVideo, pose, videoDe } from "./lecture.js";
import { FILTRES, situation } from "./pages/Direct.jsx";
import { chambres, chambresPrioritaires, elements, frise, indicateurs, parRaison } from "./nuit.js";
import { duree, erreurAnalyse, lieu, parUrgence, phrase, position, secondes, troisReponses } from "./textes.js";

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
    expect(phrase("allongée en hauteur moyenne, premier regard très sûr")).toMatch(/^Descente brusque/); // ancienne règle B2
  });
  it("répond aux trois questions", () => {
    const a = { verdict: "chute", debut_s: 5, explication: ["au sol, immobile"], chambre: "12" };
    expect(troisReponses(a, [ev(1)])).toEqual(["Chute détectée à 5,0 s", "La personne est au sol et ne bouge plus.", "Allez voir la chambre 12."]);
    expect(troisReponses({ ...a, verdict: "pas de chute", explication: ["aucune descente suspecte"] }, [])[2]).toBe("Rien à faire.");
    const impossible = troisReponses({ verdict: "analyse_impossible", explication: ["clip trop court ou personne trop peu visible"] }, []);
    expect(impossible[0]).toBe("Analyse impossible");
    expect(impossible.join(" ")).not.toMatch(/Rien à faire|Pas de chute/);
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
  it("n'affiche jamais « Calme » pour une analyse impossible", () => {
    const a = (id, cree_le, verdict) => ({ id, cree_le, verdict, chambre: "4", etat: "termine" });
    const el = elements([], [a("x", 10, "analyse_impossible")]);
    expect(el[0]).toMatchObject({ etat: "impossible", texte: "Non analysée" });
    expect(chambres(el, [])).toEqual([{ nom: "4", etat: "impossible" }]);
    expect(chambres(elements([], [a("x", 10, "analyse_impossible"), a("y", 20, "pas_de_chute")]), [])[0].etat).toBe("calme");
  });
  it("donne l'état de chaque chambre et compte les raisons", () => {
    const e = [ev(1, { alerte_le: 1, ack_le: 2, chambre: "4" }), ev(2, { alerte_le: 3, chambre: "4" }), ev(3, { alerte_le: 1, ack_le: 2, chambre: "5" }),
      ev(4, { alerte_le: 1, ack_le: 2, chambre: "12", verdict_soignant: "autre" }), ev(5, { statut: "annule", raison: "la personne s'est relevée", chambre: "7" })];
    const el = elements(e, [{ id: "a5", cree_le: 1, chambre: "7", etat: "termine" }]);
    expect(chambres(el, e).map((c) => [c.nom, c.etat])).toEqual([["4", "alerte"], ["5", "constat"], ["7", "calme"], ["12", "calme"]]);
    expect(parRaison(e).map((r) => [r.nom, r.total, r.confirme])).toEqual([["Au sol", 4, true], ["Relevée", 1, false]]);
  });
});

describe("Lecteur", () => {
  const f = (t, chute) => ({ t, t_dispo: t + 1.5, probas: { chute } });
  const chrono = { courbe: [f(2, 0), f(4, 0.9), f(4.5, 0.9), f(5, 0.2)], evenements: [ev(1, { debut_s: 4, fin_s: 4.5, t_alerte_s: 7 })] };
  const a = (c, t) => etape(c, 0.5, t).texte;
  it("ne montre une étape qu'au moment où le système la connaît", () => {
    // la fenêtre centrée sur 4 s n'est connue qu'à 5,5 s
    expect([4, 5.4, 5.5, 6, 7].map((t) => a(chrono, t))).toEqual(["Rien à signaler", "Rien à signaler", "Descente suspecte", "Second regard : on vérifie", "Au sol : alerte"]);
  });
  it("passe directement à la décision quand le modèle n'a rien vu, et dit quand l'alerte est annulée", () => {
    expect([6.9, 7].map((t) => a({ ...chrono, courbe: [f(2, 0), f(4, 0.1)] }, t))).toEqual(["Rien à signaler", "Au sol : alerte"]);
    expect(a({ ...chrono, evenements: [ev(1, { statut: "annule", raison: "la personne s'est relevée", t_alerte_s: 7 })] }, 8)).toBe("Relevée : alerte annulée");
  });
  it("ne dit pas « Rien à signaler » quand rien n'a été analysé", () => {
    expect(a({ courbe: [], evenements: [] }, 0)).toBe("Non analysé");
  });
  it("laisse vides les points absents ou peu fiables, et reste dans les images existantes", () => {
    const d = { fps: 2, size: null, points: [[[10, 20, 0.9], [null, null, null]], [[30, 60, 0.1], [50, 60, 1]]] };
    expect(pose(d, 0)).toEqual([[10, 20], null]);
    expect(pose(d, 99)).toEqual([null, [50, 60]]);
    expect(cadre(d)).toEqual([0, 10, 60, 60]);
    expect(cadre({ ...d, size: [320, 240] })).toEqual([0, 0, 320, 240]);
  });
  it("ne rend la vidéo que pour son analyse", () => {
    garderVideo("a", "fichier");
    expect([videoDe("a"), videoDe("b")]).toEqual(["fichier", null]);
  });
  it("suit le curseur et les flèches du clavier", async () => {
    const points = Array.from({ length: 20 }, (_, i) => Array.from({ length: 17 }, () => (i < 15 ? [i, 20, 1] : [null, null, null])));
    const corps = { "/api/v1/analyses/x": { analysis_id: "x", etat: "termine", verdict: "chute", debut_s: 4, explication: ["au sol, immobile"], couverture_squelette: 1, duree_s: 10 },
      "/api/v1/analyses/x/timeline": { ...chrono, seuil: 0.5, seuil_analyse: 0.5, duree_s: 10 }, "/api/v1/analyses/x/squelette": { fps: 2, size: [320, 240], points } };
    vi.stubGlobal("fetch", vi.fn(async (url) => ({ ok: true, status: 200, json: async () => corps[url] ?? [] })));
    render(<MemoryRouter initialEntries={["/analyses/x"]}><App /></MemoryRouter>);
    const curseur = await screen.findByLabelText("Instant de la scène");
    const statut = () => screen.getByRole("status").textContent;
    expect(statut()).toBe("Au sol : alerte"); // au repos : l'instant de la décision
    fireEvent.change(curseur, { target: { value: "5.5" } });
    expect(statut()).toBe("Descente suspecte");
    fireEvent.keyDown(document.body, { key: "ArrowLeft" });
    expect(statut()).toBe("Rien à signaler");
    fireEvent.change(curseur, { target: { value: "9" } });
    expect(screen.getByText("Squelette perdu")).toBeInTheDocument();
    cleanup(); vi.unstubAllGlobals();
  });
  it("montre la vidéo du projet sous le squelette et explique chaque étape à l'instant du lecteur", async () => {
    const points = Array.from({ length: 20 }, (_, i) => Array.from({ length: 17 }, (_, j) => (j < 12 ? [i, 20 + j, 0.8] : [i, 20, 0.1])));
    const par = (f) => Array.from({ length: 20 }, (_, i) => f(i));
    const mesures = { angle: par((i) => (i < 10 ? 5 : 80)), descente: par((i) => (i < 10 ? 0 : 1.4)), immobile: par((i) => (i ? i > 12 : null)), regles: { angle_droit: 30, descente_sol: 1, confirmation_s: 1.5 } };
    const corps = { "/api/v1/analyses/y": { analysis_id: "y", etat: "termine", verdict: "chute", debut_s: 4, explication: ["au sol, immobile"], couverture_squelette: 1, duree_s: 10 },
      "/api/v1/analyses/y/timeline": { ...chrono, seuil: 0.5, seuil_analyse: 0.5, duree_s: 10 }, "/api/v1/analyses/y/squelette": { fps: 2, size: [320, 240], points, video: "v1", mesures } };
    vi.stubGlobal("fetch", vi.fn(async (url) => ({ ok: true, status: 200, json: async () => corps[url] ?? [], blob: async () => new Blob(["x"], { type: "video/mp4" }) })));
    Object.assign(URL, { createObjectURL: () => "blob:v", revokeObjectURL: () => {} });
    render(<MemoryRouter initialEntries={["/analyses/y"]}><App /></MemoryRouter>);
    expect(await screen.findByLabelText("Vidéo de la scène")).toHaveAttribute("src", "blob:v");
    fireEvent.click(screen.getByRole("tab", { name: "Étapes" }));
    const mesure = (nom) => screen.getByText((_, el) => el.tagName === "DT" && el.textContent.startsWith(nom)).nextSibling.textContent;
    const ouvrirEtape = (n) => fireEvent.click(screen.getByRole("button", { name: new RegExp(`^Étape ${n} `) }));
    expect([mesure("Tronc droit"), mesure("Au sol")]).toEqual(["non", "oui"]); // à la décision : étape 6
    ouvrirEtape(5);
    expect([mesure("Inclinaison du tronc"), mesure("Descente du bassin")]).toEqual(["80°", "1,4"]);
    fireEvent.change(screen.getByLabelText("Instant de la scène"), { target: { value: "2" } });
    expect(screen.getByText("Pas encore 3 secondes")).toBeInTheDocument(); // étape 3 : aucune fenêtre connue avant 3,5 s
    ouvrirEtape(6);
    expect([mesure("Au sol"), mesure("Score de chute")]).toEqual(["non", "non disponible"]);
    ouvrirEtape(2);
    expect(screen.getByText(/12 points sur 17 · confiance 80/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Décision" }));
    expect(screen.getByText("Pas encore de décision")).toBeInTheDocument();
    cleanup(); vi.unstubAllGlobals();
  });
});

describe("Page d'analyse", () => {
  const p = (chute) => ({ chute, autre: 1 - chute });
  const courbe = [{ t: 1.5, t_dispo: 3, probas: p(0.2) }, { t: 2, t_dispo: 3.5, probas: p(0.9) }];
  const e = { id: 1, debut_s: 2, fin_s: 2.5, t_alerte_s: 5, statut: "confirme", raison: "ne se redresse pas, hauteur incertaine", confiance: 0.9 };
  it("place chaque repère à l'instant où le système le savait", () => {
    const l = reperes({ courbe, evenements: [e] }, 0.5);
    expect(l.map((r) => [r.texte, r.t, r.connu])).toEqual([["Chute", 2, 5], ["Descente suspecte", 3.5, 3.5], ["Alerte décidée", 5, 5]]);
    expect(reperes({ courbe, evenements: [{ ...e, statut: "annule" }] }, 0.95).map((r) => r.texte)).toEqual(["Descente", "Alerte annulée"]); // le modèle n'a rien signalé
    expect(voisins(l, 3.5)).toEqual({ avant: 2, apres: 5 });
    expect(voisins(l, 5)).toEqual({ avant: 3.5, apres: null });
  });
  it("ne superpose jamais deux étiquettes", () => {
    const l = placer(reperes({ courbe, evenements: [e] }, 0.5), 6, 320);
    for (const a of l) for (const b of l) if (a !== b && a.ligne === b.ligne) expect(Math.abs(a.x - b.x)).toBeGreaterThan(80);
    expect(Math.max(...l.map((r) => r.x))).toBeLessThan(320);
  });
  it("dit quelle règle a tranché, d'après la raison de l'API", () => {
    const m = { vus: 15, angle: 73, descente: 0.4 };
    const r = { angle_droit: 30, descente_sol: 1 };
    const tranche = (o) => { const l = regles({ ...e, ...o }, m, r); return [l.findIndex((x) => x.tranche) + 1, l.map((x) => x.reponse)]; };
    expect(tranche({})).toEqual([4, [true, false, false, true]]);
    expect(tranche({ raison: "au sol, immobile" })).toEqual([3, [true, false, true, null]]);
    expect(tranche({ statut: "annule", raison: "la personne s'est relevée" })).toEqual([2, [true, true, null, null]]);
    expect(tranche({ raison: "squelette perdu après une descente", confiance: 0 })).toEqual([1, [false, null, null, null]]);
    expect(regles({ ...e, raison: "glissade lente : au sol et immobile", confiance: 0 }, m, r)).toHaveLength(1);
    expect(regles(e, null, null)[1].mesure).toBe("mesure non disponible");
  });
  it("n'écrit jamais un score de 0 quand il n'y a pas de mesure, ni quand les règles ont décidé seules", async () => {
    const page = async (a, chrono) => {
      const corps = { "/api/v1/analyses/z": { analysis_id: "z", etat: "termine", explication: [], couverture_squelette: 0.7, duree_s: 6, ...a },
        "/api/v1/analyses/z/timeline": { courbe: [], evenements: [], seuil: 0.5, seuil_analyse: 0.5, duree_s: 6, ...chrono }, "/api/v1/analyses/z/squelette": { fps: 2, size: [320, 240], points: [] } };
      vi.stubGlobal("fetch", vi.fn(async (url) => ({ ok: true, status: 200, json: async () => corps[url] ?? [] })));
      render(<MemoryRouter initialEntries={["/analyses/z"]}><App /></MemoryRouter>);
      await screen.findByText("1. Le modèle");
    };
    await page({ verdict: "analyse_impossible", explication: ["clip trop court ou personne trop peu visible"] });
    expect(screen.getAllByText("non disponible").length).toBeGreaterThan(2);
    expect(screen.queryByText("Aucune")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Décision" }));
    expect(screen.getByText("Aucune décision possible")).toBeInTheDocument();
    cleanup();
    await page({ verdict: "chute", debut_s: 2, explication: ["glissade lente : au sol et immobile"] },
      { courbe: [{ t: 1, t_dispo: 2.5, probas: { chute: 0, autre: 1 } }], evenements: [{ ...e, confiance: 0, raison: "glissade lente : au sol et immobile", alerte: "acquittee", ack_par: "Sami" }] });
    expect(screen.getByText("Les règles ont décidé seules.")).toBeInTheDocument();
    expect(screen.getByText("Prise en charge par Sami")).toBeInTheDocument();
    cleanup(); vi.unstubAllGlobals();
  });
  it("suit l'étape en cours et ne montre aucun score du futur", () => {
    const a = (vus, t, etat = "calme", texte = "") => etapeA({ vus, fenetre: fenetreA(courbe, t), etat: { etat, texte } });
    expect([a(0, 1), a(12, 1), a(12, 3), a(12, 4, "suspect", "Second regard : on vérifie"), a(0, 5, "confirme")]).toEqual([1, 3, 4, 5, 6]);
    expect(fenetreA(courbe, 2.9)).toBeNull();
    expect(evenementA([e, { ...e, id: 2, t_alerte_s: 9 }], 6).id).toBe(1);
    expect(evenementA([e, { ...e, id: 2, statut: "annule" }], 6).id).toBe(1); // deux personnes, même instant : la chute reste affichée
    expect(principal([{ ...e, statut: "annule" }, { ...e, id: 2 }]).id).toBe(2);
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
  it("montre un panneau urgent, que la croix réduit à une pastille et que l'escalade fait revenir", async () => {
    const e = ev(7, { alerte_le: Date.now() / 1000, chambre: "12" });
    servir([e]);
    ouvrir("/analyser");
    expect(await screen.findByText("Urgent : chute détectée")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Fermer le panneau/ }));
    await waitFor(() => expect(screen.queryByText("Urgent : chute détectée")).toBeNull());
    fireEvent.click(await screen.findByRole("button", { name: /^1 alerte sans réponse/ })); // vue, mais pas prise en charge
    expect(await screen.findByText("Urgent : chute détectée")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByText("Urgent : chute détectée")).toBeNull());
    expect(fetch).not.toHaveBeenCalledWith("/api/v1/events/7/ack", expect.anything());
    cleanup();
    servir([{ ...e, alerte: "escaladee" }]);
    ouvrir("/analyser");
    expect(await screen.findByText("Urgent : toujours sans réponse")).toBeInTheDocument();
  });
  it("dit qu'un collègue a été plus rapide", async () => {
    servir([ev(7, { alerte_le: Date.now() / 1000 })], () => ({ ack_par: "Sami" }));
    ouvrir("/alertes");
    fireEvent.click(await screen.findByText("J'y vais"));
    expect(await screen.findByText("Déjà prise en charge par Sami.")).toBeInTheDocument();
  });
  it("nomme la chambre sur les deux actions, et la page dans l'onglet", async () => {
    servir([ev(7, { alerte_le: Date.now() / 1000, chambre: "12" })]);
    ouvrir("/alertes");
    expect(await screen.findByRole("button", { name: "J'y vais, Chambre 12" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voir la scène, Chambre 12" })).toBeInTheDocument();
    expect(document.title).toBe("Alertes · AYN² Care");
  });
  it("remonte en haut et déplace le focus quand on change de page", async () => {
    window.scrollTo.mockClear();
    servir([ev(7, { alerte_le: Date.now() / 1000, chambre: "12" })]);
    ouvrir("/alertes");
    const lien = await screen.findByText("Voir la scène");
    expect(window.scrollTo).not.toHaveBeenCalled();
    fireEvent.click(lien);
    await waitFor(() => expect(window.scrollTo).toHaveBeenCalledWith(0, 0));
    expect(screen.getByRole("main")).toHaveFocus();
  });
  it("met les alertes avant les indicateurs quand la page défile", async () => {
    sessionStorage.setItem("vues", JSON.stringify(["7-en_attente"]));
    servir([ev(7, { alerte_le: Date.now() / 1000 })]);
    ouvrir("/");
    const action = await screen.findByText("J'y vais");
    expect(action.compareDocumentPosition(screen.getByText("Descentes annulées")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it("efface l'erreur de fichier quand on passe à un scénario", async () => {
    servir([]);
    const { container } = ouvrir("/analyser");
    fireEvent.change(container.querySelector("input[type=file]"), { target: { files: [new File(["x"], "notes.txt")] } });
    expect(screen.getByText(/Format refusé/)).toBeInTheDocument();
    fireEvent.change(container.querySelector("input[type=file]"), { target: { files: [new File([], "chute.mp4")] } });
    expect(screen.getByText(/Ce fichier est vide/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Un scénario préparé"));
    expect(screen.queryByText(/Format refusé|Ce fichier est vide/)).toBeNull();
  });
  it("signale une API arrêtée en français", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    ouvrir("/");
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("L'API ne répond pas."));
  });
});

describe("Zones d'une chambre", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
  it("dit où est la personne, et rien quand aucune zone n'est dessinée", () => {
    const p = (avant, apres, posture_apres = "couchee") => position({ surface: { avant, apres, posture_apres } });
    expect([p("sol", "lit"), p("lit", "sol"), p("sol", "sol"), p("inconnu", "sol", "droite"), p("sol", "inconnu"), position({ surface: null }), position({})])
      .toEqual(["allongée sur le lit, avant : au sol", "allongée au sol, avant : sur le lit", "allongée au sol", "redressée, pieds au sol", "position incertaine", null, null]);
  });
  it("montre la position sur la carte courte comme sur la carte entière, à côté de la raison", () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: async () => [] })));
    const e = ev(1, { alerte_le: 1, surface: { avant: "sol", apres: "lit", posture_apres: "couchee" } });
    const carte = (props) => render(<MemoryRouter><FournisseurDonnees><CarteAlerte e={e} {...props} /></FournisseurDonnees></MemoryRouter>);
    carte({ compacte: true });
    expect(screen.getByText(/· Au sol · plan : sur le lit/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("La personne est au sol et ne bouge plus. D'après le plan : allongée sur le lit, avant : au sol.");
    cleanup();
    carte({});
    expect(screen.getByText("D'après le plan : allongée sur le lit, avant : au sol.")).toBeInTheDocument();
  });
  it("ne sort jamais de l'image", () => {
    const carre = [[10, 10], [20, 10], [20, 20], [10, 20]];
    expect(borner(carre, 0, -50, 5, 100, 50)[0]).toEqual([0, 15]);
    expect(borner(carre, null, 500, -50, 100, 50)).toEqual([[90, 0], [100, 0], [100, 10], [90, 10]]); // la forme est gardée
  });
  it("ajoute un lit, déplace un coin au clavier et l'enregistre", async () => {
    const points = [Array.from({ length: 17 }, () => [100, 100, 1])];
    const corps = { "/api/v1/analyses/x": { analysis_id: "x", etat: "termine", verdict: "pas_de_chute", explication: ["aucune descente suspecte"], couverture_squelette: 1, duree_s: 4, chambre: "4 bis" },
      "/api/v1/analyses/x/timeline": { courbe: [], evenements: [], seuil: 0.5, duree_s: 4 }, "/api/v1/analyses/x/squelette": { fps: 2, size: [320, 240], points },
      "/api/v1/zones?chambre=4%20bis": { w: 160, h: 120, surfaces: [{ classe: "sol", polygone: [[0, 50], [160, 50], [160, 120]] }] } };
    vi.stubGlobal("fetch", vi.fn(async (url) => ({ ok: true, status: 200, json: async () => corps[url] ?? [] })));
    render(<MemoryRouter initialEntries={["/analyses/x/zones"]}><App /></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "Ajouter : Lit" }));
    fireEvent.keyDown(screen.getByRole("button", { name: /Lit, coin 1 sur 4/ }), { key: "ArrowLeft" });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("Zones enregistrées pour cette chambre.")).toBeInTheDocument();
    const [, options] = fetch.mock.calls.find(([, o]) => o?.method === "PUT");
    const envoye = JSON.parse(options.body);
    expect(envoye).toMatchObject({ w: 320, h: 240, analyse_id: "x" });
    expect(envoye.surfaces[0]).toEqual({ classe: "sol", polygone: [[0, 100], [320, 100], [320, 240]] }); // remis à la taille de cette vidéo
    expect(envoye.surfaces[1].polygone[0][0]).toBeCloseTo(96 - 3.2);
  });
});

describe("Direct", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
  const p = (etat, raison = null) => ({ etat, raison });
  it("annonce la personne la plus à risque, et ne dit pas « rien » pendant la préparation", () => {
    expect(situation({ pret: true, personnes: [p("calme"), p("alerte", "au sol, immobile")] })).toEqual(["alerte", "Chute détectée", "La personne est au sol et ne bouge plus."]);
    expect(situation({ pret: true, personnes: [p("calme"), p("descente")] })[1]).toBe("Descente rapide");
    expect(situation({ pret: false, personnes: [p("calme")] })[1]).toMatch(/3 secondes/);
    expect(situation({ pret: true, personnes: [] })[1]).toBe("Aucune personne repérée");
    expect(situation({ pret: true, personnes: [], alerte: "au sol, immobile" })[1]).toBe("Chute détectée");
    const mur = [{ personnes: [], alerte: "x" }, { personnes: [], mouvement: true }, { personnes: [] }];
    expect(Object.values(FILTRES).map((f) => mur.filter(f).length)).toEqual([3, 1, 1]);
  });
  it("dessine un cadre autour des points visibles seulement", () => {
    expect(boite([[0, 0], null, [100, 0], [100, 50], [0, 50]])).toEqual([-8, -8, 116, 66]);
    expect(boite([[0, 0], [1, 1], null])).toBeNull();
  });
  it("ne montre l'action qu'une fois la fenêtre connue, puis l'oublie", () => {
    const courbe = [{ t_dispo: 3, probas: { chute: 0.1, autre: 0.9 } }, { t_dispo: 3.5, probas: { chute: 0.8, autre: 0.2 } }];
    expect([2.9, 3, 3.6, 5].map((t) => actionA(courbe, t))).toEqual([null, "autre", "chute", null]);
  });
  it("montre toutes les chambres et fait ressortir celle qui a une chute", async () => {
    const p = (etat) => [{ id: 1, etat, raison: null, scores: null, surface: null, points: Array.from({ length: 17 }, (_, i) => [i * 5, i * 9, 0.9]) }];
    const mur = { active: true, chambres: [{ chambre: "101", t: 9, size: [320, 240], pret: true, fini: false, personnes: p("calme") }, { chambre: "102", analysis_id: "a2", t: 9, size: [320, 240], pret: true, fini: false, personnes: p("alerte") }] };
    vi.stubGlobal("fetch", vi.fn(async (url) => ({ ok: true, status: 200, json: async () => (url.endsWith("/surveillance") ? mur : []) })));
    render(<MemoryRouter initialEntries={["/direct"]}><App /></MemoryRouter>);
    expect(await screen.findByText("Chute détectée")).toBeInTheDocument();
    expect(screen.getByText("Chambre 101")).toBeInTheDocument();
    expect(screen.getAllByText("Rien à signaler").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Arrêter" })).toBeEnabled();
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
  it("dit que la clé est fausse, puis relit le résultat et le délai d'escalade après la bonne clé", async () => {
    const corps = { "/api/v1/settings": { delai_escalade_s: 60 }, "/api/v1/events": [ev(7, { alerte_le: Date.now() / 1000 + 30 })],
      "/api/v1/analyses/x": { analysis_id: "x", etat: "erreur", titre: "Essai protégé", erreur: "" } };
    vi.stubGlobal("fetch", vi.fn(async (url, options = {}) => {
      const ok = options.headers?.["X-Cle-API"] === "bonne";
      return { ok, status: ok ? 200 : 401, json: async () => (ok ? corps[url] ?? [] : { detail: "clé refusée" }) };
    }));
    render(<MemoryRouter initialEntries={["/analyses/x"]}><App /></MemoryRouter>);
    const saisir = (v) => {
      fireEvent.change(screen.getByLabelText("Clé d'accès"), { target: { value: v } });
      fireEvent.click(screen.getByRole("button", { name: "Valider" }));
    };
    await screen.findByLabelText("Clé d'accès");
    saisir("fausse");
    expect(await screen.findByText("Clé d'accès incorrecte.")).toBeInTheDocument();
    saisir("bonne");
    expect(await screen.findByText(/Escalade dans/)).toBeInTheDocument();
    expect(await screen.findByText("Essai protégé", {}, { timeout: 4000 })).toBeInTheDocument();
  });
});
