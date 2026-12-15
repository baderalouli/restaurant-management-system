# Restaurant Manager — Desktop (Milestone 1)

Frontend React + TypeScript + Vite + Tailwind CSS **v4** (plugin `@tailwindcss/vite`,
configuration CSS-first dans `src/index.css`, mode sombre par classe `.dark`),
React Router (HashRouter, compatible Electron `file://`), TanStack Query,
Zustand (état d'authentification). Shell Electron + electron-builder (Windows NSIS).

Interface en français, montants en MAD (`Intl.NumberFormat('fr-MA', { currency: 'MAD' })`).
Aucune donnée fictive : chaque écran appelle la vraie API ; si le backend est
injoignable, un état d'erreur clair est affiché.

## Prérequis

- Node.js 20+ et npm
- Backend démarré (par défaut `http://127.0.0.1:8000`)

## Configuration

Copier `.env.example` en `.env` si le backend n'est pas sur l'adresse par défaut :

```env
VITE_API_URL=http://127.0.0.1:8000
```

## Commandes

```bash
npm install          # installer les dépendances (Electron inclus)
npm run dev          # développement web : http://localhost:5173
npm run build        # vérification TypeScript + build Vite -> dist/
npm run preview      # prévisualiser le build
npm run typecheck    # vérification TypeScript seule
```

### Electron

```bash
# Terminal 1 : serveur de dev Vite
npm run dev
# Terminal 2 : fenêtre Electron pointant sur le serveur de dev
npm run electron:dev

# Installeur Windows NSIS (à lancer sous Windows) :
npm run electron:build   # = npm run build + electron-builder --win nsis -> release/
```

Sécurité Electron : `contextIsolation: true`, `nodeIntegration: false`,
`sandbox: true`, preload minimal (`electron/preload.cjs`, `contextBridge`).
Le jeton d'authentification est persisté dans `localStorage` pour le
Milestone 1 ; le stockage sécurisé via `safeStorage` du processus principal
est prévu ultérieurement.

## Compte de démonstration (développement uniquement)

`admin` / `Admin123!` (affiché sur l'écran de connexion, étiqueté dev uniquement).

## Pages

- **Connexion** (`/login`) — erreurs affichées, redirection si déjà connecté.
- **Tableau de bord** — cartes depuis `GET /api/dashboard/summary` + produits populaires.
- **Point de vente** — grille produits par catégorie + recherche, panier, type de
  commande, table/client, remise % ; estimation locale étiquetée non définitive,
  totaux officiels du serveur après création, puis Confirmer / Envoyer en cuisine.
- **Commandes** — liste + filtre par statut, détail, transitions valides uniquement,
  annulation avec motif, encaissement (partiel/partagé), reçu + impression.
- **Cuisine (KDS)** — colonnes Envoyée en cuisine / En préparation / Prête,
  boutons Commencer / Prêt, actualisation automatique (5 s).
- **Produits** — liste, création/édition, suppression (soft delete côté backend),
  bascule de disponibilité, création de catégorie ; actions masquées sans la
  permission `products.manage` (le backend contrôle aussi).
- **Audit** — visible uniquement avec la permission `audit.view`.
- **Paramètres / Compte** — utilisateur, rôles/permissions, changement de mot de
  passe, déconnexion.

Authentification : garde de route, `401` → déconnexion et redirection vers la
connexion, navigation filtrée par permission.
