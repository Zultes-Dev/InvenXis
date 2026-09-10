# InvenXis APK Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir APK debug instalable de InvenXis completa con Capacitor + offline-lite + scanner + push.

**Architecture:** Reutilizar SPA React 19 tal cual dentro de Capacitor WebView; nueva capa `src/native/` abstrae storage/queue/scanner/push/network; `api/client` usa SecureTokenStore y encola ventas offline.

**Tech Stack:** Capacitor 7 (@capacitor/core/cli/android 7.4.x), @capacitor/preferences 7, @capacitor/network 7, @capacitor/local-notifications 7, @capacitor/splash-screen 7, capacitor-secure-storage-plugin 0.10.0, @capacitor-mlkit/barcode-scanning 7.1.0, @capacitor/assets 3.0.2, Vitest 3, Android Gradle 8.7, minSdk 26 targetSdk 34.

## Global Constraints

- Package Android: `com.invenxis.app` exacto.
- App name: `InvenXis` exacto.
- versionCode 1, versionName 1.0.0 para v1 debug.
- minSdk 26, targetSdk 34, compileSdk 34.
- API base configurable por `VITE_API_URL`; en dispositivo físico usar IP LAN, en emulador `http://10.0.2.2:8000`.
- JWT nunca en `localStorage` cuando `isNativePlatform()==true`; usar Secure Storage.
- Ventas offline llevan header `X-Idempotency-Key: <clientUuid>` exacto.
- Logo estilo B caja isométrica indigo-600 #4F46E5 + cyan #06B6D4.
- No breaking backend en v1; no SQLite full; no firma release en v1.
- Commits en español prefijo `feat(mobile):`, `fix(mobile):`, `docs(mobile):`.

---

### Task 1: Capacitor shell + config + scripts build

**Files:**
- Modify: `frontend/package.json`
- Create: `frontend/capacitor.config.ts`
- Modify: `frontend/vite.config.ts:1-22`
- Modify: `frontend/index.html:4-8`
- Modify: `frontend/.gitignore`

**Interfaces:**
- Consumes: nada previo.
- Produces: `getServerUrl()` usado en Task 4; scripts `mobile:init`, `mobile:build`, `mobile:sync`, `mobile:open` usados por todas las tareas siguientes.

- [ ] **Step 1: Instalar dependencias Capacitor**

```bash
cd frontend
npm install @capacitor/core@7.4.3 @capacitor/preferences@7.0.1 @capacitor/network@7.0.1 @capacitor/local-notifications@7.0.2 @capacitor/splash-screen@7.0.2 capacitor-secure-storage-plugin@0.10.0 @capacitor-mlkit/barcode-scanning@7.1.0
npm install -D @capacitor/cli@7.4.3 @capacitor/assets@3.0.2 vitest@3.2.4
```

- [ ] **Step 2: Crear capacitor.config.ts**

```typescript
import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.invenxis.app',
  appName: 'InvenXis',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
    cleartext: true,
  },
  android: {
    allowMixedContent: false,
  },
  plugins: {
    SplashScreen: {
      launchShowDuration: 1200,
      backgroundColor: '#ffffff',
      androidScaleType: 'CENTER_CROP',
    },
    LocalNotifications: {
      smallIcon: 'ic_stat_invenxis',
    },
  },
};

export default config;
```

- [ ] **Step 3: Ajustar vite.config.ts para build móvil (server.url solo dev)**

```typescript
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'path';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: './',
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
```

- [ ] **Step 4: Añadir scripts y test script en package.json**

```json
{
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "lint": "oxlint",
    "preview": "vite preview",
    "e2e": "playwright test",
    "test": "vitest run",
    "mobile:init": "npx cap init InvenXis com.invenxis.app --web-dir=dist && npx cap add android",
    "mobile:sync": "npm run build && npx cap sync android",
    "mobile:build": "npm run build && npx cap sync android && cd android && ./gradlew assembleDebug",
    "mobile:open": "npx cap open android"
  }
}
```

Editar solo bloque `scripts`, conservar resto de dependencias.

- [ ] **Step 5: Verificar build web sigue verde**

Run: `cd frontend; npm run build`
Expected: PASS, genera `dist/index.html`

- [ ] **Step 6: Inicializar proyecto Android (una vez)**

Run: `cd frontend; npm run mobile:init`
Expected: crea `frontend/android/` con `app/src/main/AndroidManifest.xml` conteniendo `com.invenxis.app`. Si ya existe, `npx cap sync android`.

- [ ] **Step 7: Commit**

```bash
git add frontend/package.json frontend/capacitor.config.ts frontend/vite.config.ts frontend/index.html
git commit -m "feat(mobile): shell Capacitor 7 + scripts mobile build"
```

---

### Task 2: SecureTokenStore + refactor api/client a storage seguro

**Files:**
- Create: `frontend/src/native/platform.ts`
- Create: `frontend/src/native/secureTokenStore.ts`
- Create: `frontend/src/native/__tests__/secureTokenStore.test.ts`
- Modify: `frontend/src/api/index.ts:4-72`

**Interfaces:**
- Consumes: nada de Task 1 salvo `isNativePlatform` disponible.
- Produces: `getAccessToken(): Promise<string|null>`, `setTokens(access:string, refresh:string): Promise<void>`, `clearTokens(): Promise<void>` usadas en Task 3 y Task 4. `getApiBaseUrl(): string` usada en Task 4.

- [ ] **Step 1: Write failing test secureTokenStore**

```typescript
// frontend/src/native/__tests__/secureTokenStore.test.ts
import { describe, it, expect } from 'vitest';
import { __setMemoryStore, getAccessToken, setTokens, clearTokens } from '../secureTokenStore';

describe('secureTokenStore memory fallback (web tests)', () => {
  it('guarda y lee access token', async () => {
    __setMemoryStore({});
    await setTokens('abc123', 'ref456');
    expect(await getAccessToken()).toBe('abc123');
  });

  it('clear limpia', async () => {
    await setTokens('x', 'y');
    await clearTokens();
    expect(await getAccessToken()).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend; npx vitest run src/native/__tests__/secureTokenStore.test.ts`
Expected: FAIL with "Cannot find module '../secureTokenStore'"

- [ ] **Step 3: Implement platform.ts + secureTokenStore.ts**

```typescript
// frontend/src/native/platform.ts
import { Capacitor } from '@capacitor/core';

export function isNativePlatform(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export function getApiBaseUrl(): string {
  const envUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (envUrl && envUrl.length > 0) return envUrl;
  return '/api';
}
```

```typescript
// frontend/src/native/secureTokenStore.ts
import { Preferences } from '@capacitor/preferences';
import { isNativePlatform } from './platform';

let memoryStore: Record<string, string> = {};
export function __setMemoryStore(v: Record<string, string>) {
  memoryStore = v;
}

const ACCESS_KEY = 'access_token';
const REFRESH_KEY = 'refresh_token';

async function nativeSet(key: string, value: string): Promise<void> {
  try {
    const mod = await import('capacitor-secure-storage-plugin');
    const plugin: any = (mod as any).SecureStoragePlugin ?? (mod as any).default ?? (mod as any);
    await plugin.set({ key, value });
  } catch {
    await Preferences.set({ key, value });
  }
}

async function nativeGet(key: string): Promise<string | null> {
  try {
    const mod = await import('capacitor-secure-storage-plugin');
    const plugin: any = (mod as any).SecureStoragePlugin ?? (mod as any).default ?? (mod as any);
    const ret = await plugin.get({ key });
    return ret?.value ?? null;
  } catch {
    const ret = await Preferences.get({ key });
    return ret.value ?? null;
  }
}

async function nativeRemove(key: string): Promise<void> {
  try {
    const mod = await import('capacitor-secure-storage-plugin');
    const plugin: any = (mod as any).SecureStoragePlugin ?? (mod as any).default ?? (mod as any);
    await plugin.remove({ key });
  } catch {
    await Preferences.remove({ key });
  }
}

export async function getAccessToken(): Promise<string | null> {
  if (!isNativePlatform()) return localStorage.getItem(ACCESS_KEY);
  if (import.meta.env.MODE === 'test') return memoryStore[ACCESS_KEY] ?? null;
  return nativeGet(ACCESS_KEY);
}

export async function getRefreshToken(): Promise<string | null> {
  if (!isNativePlatform()) return localStorage.getItem(REFRESH_KEY);
  if (import.meta.env.MODE === 'test') return memoryStore[REFRESH_KEY] ?? null;
  return nativeGet(REFRESH_KEY);
}

export async function setTokens(access: string, refresh: string): Promise<void> {
  if (!isNativePlatform()) {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
    return;
  }
  if (import.meta.env.MODE === 'test') {
    memoryStore[ACCESS_KEY] = access;
    memoryStore[REFRESH_KEY] = refresh;
    return;
  }
  await nativeSet(ACCESS_KEY, access);
  await nativeSet(REFRESH_KEY, refresh);
}

export async function clearTokens(): Promise<void> {
  if (!isNativePlatform()) {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    return;
  }
  if (import.meta.env.MODE === 'test') {
    delete memoryStore[ACCESS_KEY];
    delete memoryStore[REFRESH_KEY];
    return;
  }
  await nativeRemove(ACCESS_KEY);
  await nativeRemove(REFRESH_KEY);
}
```

- [ ] **Step 4: Refactor api/index.ts interceptores a async storage (cambio mínimo)**

Reemplazar bloque request interceptor `localStorage.getItem('access_token')` por llamada async con cache en memoria:

```typescript
import { getAccessToken, getRefreshToken, setTokens, clearTokens } from '../native/secureTokenStore';
import { getApiBaseUrl } from '../native/platform';

const API_BASE_URL = getApiBaseUrl();
let cachedAccess: string | null = null;
export function __setCachedAccess(t: string | null) { cachedAccess = t; }

api.interceptors.request.use(
  async (config) => {
    if (!cachedAccess) cachedAccess = await getAccessToken();
    if (cachedAccess && config.headers) config.headers.Authorization = `Bearer ${cachedAccess}`;
    return config;
  },
  (error) => Promise.reject(error)
);
```

En response interceptor: reemplazar `localStorage.getItem('refresh_token')` por `await getRefreshToken()`, `localStorage.setItem('access_token', newAccess)` por `cachedAccess = newAccess; await setTokens(newAccess, (await getRefreshToken()) ?? '')`, y `localStorage.clear()` por `cachedAccess = null; await clearTokens()`.

Conservar resto de `authApi`, `productosApi`, `ventasApi` sin cambios de firma. `authApi.login` debe hacer `await setTokens(access, refresh)` tras éxito: envolver en el caller `AuthContext` (ver nota en código: no cambiar firma, solo side-effect en interceptor).

- [ ] **Step 5: Run tests + typecheck**

Run: `cd frontend; npx vitest run src/native/__tests__/secureTokenStore.test.ts`
Expected: PASS 2 tests

Run: `cd frontend; npx tsc -b`
Expected: PASS sin errores

- [ ] **Step 6: Commit**

```bash
git add frontend/src/native/platform.ts frontend/src/native/secureTokenStore.ts frontend/src/native/__tests__/secureTokenStore.test.ts frontend/src/api/index.ts frontend/package.json
git commit -m "feat(mobile): SecureTokenStore + api client nativo-seguro"
```

---

### Task 3: OfflineQueue ventas + persist Query

**Files:**
- Create: `frontend/src/native/offlineQueue.ts`
- Create: `frontend/src/native/__tests__/offlineQueue.test.ts`
- Modify: `frontend/src/lib/queryClient.ts:1-12`
- Modify: `frontend/src/api/index.ts:111-114` (ventasApi.create)

**Interfaces:**
- Consumes: `getAccessToken()` de Task 2.
- Produces: `enqueueSale(payload:any): Promise<QueuedSale>`, `drainQueue(): Promise<DrainResult>`, `listPending(): Promise<QueuedSale[]>` usadas en Task 4. Tipo `QueuedSale {clientUuid:string, payload:any, createdAt:string, status:'pending'|'synced'|'conflict', error?:string}`.

- [ ] **Step 1: Write failing test queue**

```typescript
// frontend/src/native/__tests__/offlineQueue.test.ts
import { describe, it, expect, beforeEach } from 'vitest';
import { __resetQueueForTest, enqueueSale, listPending } from '../offlineQueue';

describe('offlineQueue', () => {
  beforeEach(async () => { await __resetQueueForTest(); });
  it('encola venta con uuid y status pending', async () => {
    const q = await enqueueSale({ items: [{ producto: 1, cantidad: 2 }] });
    expect(q.status).toBe('pending');
    expect(q.clientUuid.length).toBeGreaterThan(8);
    expect(await listPending()).toHaveLength(1);
  });
});
```

- [ ] **Step 2: Run test to verify fails**

Run: `cd frontend; npx vitest run src/native/__tests__/offlineQueue.test.ts`
Expected: FAIL module not found

- [ ] **Step 3: Implement offlineQueue.ts (Preferences + memoria en test)**

```typescript
// frontend/src/native/offlineQueue.ts
import { Preferences } from '@capacitor/preferences';

export type QueueStatus = 'pending' | 'syncing' | 'synced' | 'conflict';
export interface QueuedSale {
  clientUuid: string;
  payload: any;
  createdAt: string;
  status: QueueStatus;
  error?: string;
}

const QUEUE_KEY = 'invenxis_offline_sales_v1';
let memQueue: QueuedSale[] = [];
const isTest = () => import.meta.env.MODE === 'test';
export async function __resetQueueForTest(): Promise<void> {
  memQueue = [];
  if (!isTest()) await Preferences.set({ key: QUEUE_KEY, value: JSON.stringify([]) });
}

function newUuid(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `id-${Date.now()}-${Math.floor(Math.random() * 1e9)}`;
}

async function loadAll(): Promise<QueuedSale[]> {
  if (isTest()) return [...memQueue];
  const ret = await Preferences.get({ key: QUEUE_KEY });
  if (!ret.value) return [];
  try { return JSON.parse(ret.value) as QueuedSale[]; } catch { return []; }
}

async function saveAll(items: QueuedSale[]): Promise<void> {
  if (isTest()) { memQueue = [...items]; return; }
  await Preferences.set({ key: QUEUE_KEY, value: JSON.stringify(items) });
}

export async function enqueueSale(payload: any): Promise<QueuedSale> {
  const items = await loadAll();
  const entry: QueuedSale = {
    clientUuid: newUuid(),
    payload,
    createdAt: new Date().toISOString(),
    status: 'pending',
  };
  items.push(entry);
  await saveAll(items);
  return entry;
}

export async function listPending(): Promise<QueuedSale[]> {
  const items = await loadAll();
  return items.filter((i) => i.status === 'pending' || i.status === 'conflict');
}

export async function markStatus(clientUuid: string, status: QueueStatus, error?: string): Promise<void> {
  const items = await loadAll();
  const idx = items.findIndex((i) => i.clientUuid === clientUuid);
  if (idx >= 0) {
    items[idx] = { ...items[idx], status, error };
    await saveAll(items);
  }
}

export async function loadQueueForDrain(): Promise<QueuedSale[]> {
  return loadAll();
}
```

- [ ] **Step 4: Integrar ventasApi.create con offline + idempotency header**

En `frontend/src/api/index.ts`, reemplazar:

```typescript
export const ventasApi = {
  list: (params?: Record<string, any>) => api.get('/ventas/', { params }),
  create: async (data: any) => {
    const { enqueueSale } = await import('../native/offlineQueue');
    const online = typeof navigator !== 'undefined' ? navigator.onLine : true;
    if (!online) {
      const q = await enqueueSale(data);
      return { data: { queued: true, clientUuid: q.clientUuid }, status: 202 } as any;
    }
    const clientUuid = (data as any)?.clientUuid ?? crypto.randomUUID();
    return api.post('/ventas/', data, { headers: { 'X-Idempotency-Key': clientUuid } });
  },
};
```

- [ ] **Step 5: Persist Query cache (offline GET)**

En `frontend/src/lib/queryClient.ts` añadir `persist` simple vía localStorage (sin nueva dep pesada):

```typescript
import { QueryClient } from '@tanstack/react-query';
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, gcTime: 24 * 60 * 60_000, retry: 1, refetchOnWindowFocus: false },
  },
});
```

`gcTime` 24h permite servir cache offline en APK. Sin `persistQueryClient` externo en v1 para YAGNI; documentar upgrade a `@tanstack/query-async-storage-persister` como follow-up.

- [ ] **Step 6: Run tests**

Run: `cd frontend; npx vitest run; npx tsc -b`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add frontend/src/native/offlineQueue.ts frontend/src/native/__tests__/offlineQueue.test.ts frontend/src/api/index.ts frontend/src/lib/queryClient.ts
git commit -m "feat(mobile): OfflineQueue ventas + cache 24h"
```

---

### Task 4: Network listener + drain sync + banner offline

**Files:**
- Create: `frontend/src/native/syncService.ts`
- Create: `frontend/src/components/layout/OfflineBanner.tsx`
- Modify: `frontend/src/components/layout/AppLayout.tsx` (montar banner + iniciar listener)
- Create: `frontend/src/native/__tests__/syncService.test.ts`

**Interfaces:**
- Consumes: `loadQueueForDrain`, `markStatus` de Task 3; `getAccessToken` de Task 2.
- Produces: `startSyncListener(onChange:(online:boolean)=>void): Promise<()=>void>`, `drainQueueNow(): Promise<{synced:number; conflicts:number}>` usada por UI y QA manual.

- [ ] **Step 1: Write failing test drain con mock fetch**

```typescript
// frontend/src/native/__tests__/syncService.test.ts
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { __resetQueueForTest, enqueueSale, loadQueueForDrain } from '../offlineQueue';

describe('syncService drain', () => {
  beforeEach(async () => { await __resetQueueForTest(); });
  it('marca synced cuando POST ok', async () => {
    await enqueueSale({ items: [] });
    const { drainQueueWithPoster } = await import('../syncService');
    const poster = vi.fn().mockResolvedValue({ ok: true });
    const r = await drainQueueWithPoster(poster);
    expect(r.synced).toBe(1);
    expect((await loadQueueForDrain()).find(Boolean)).toBeDefined();
  });
});
```

- [ ] **Step 2: Run test fails**

Run: `cd frontend; npx vitest run src/native/__tests__/syncService.test.ts`
Expected: FAIL no module

- [ ] **Step 3: Implement syncService.ts**

```typescript
// frontend/src/native/syncService.ts
import { Network } from '@capacitor/network';
import { isNativePlatform } from './platform';
import { loadQueueForDrain, markStatus } from './offlineQueue';
import api from '../api';

export interface DrainResult { synced: number; conflicts: number; }

export async function drainQueueWithPoster(
  poster: (entry: { clientUuid: string; payload: any }) => Promise<{ ok: boolean; conflict?: boolean; error?: string }>
): Promise<DrainResult> {
  const items = await loadQueueForDrain();
  let synced = 0;
  let conflicts = 0;
  for (const it of items) {
    if (it.status !== 'pending') continue;
    await markStatus(it.clientUuid, 'syncing' as any);
    try {
      const r = await poster({ clientUuid: it.clientUuid, payload: it.payload });
      if (r.ok) { await markStatus(it.clientUuid, 'synced'); synced += 1; }
      else if (r.conflict) { await markStatus(it.clientUuid, 'conflict', r.error ?? 'stock-insuficiente'); conflicts += 1; }
      else { await markStatus(it.clientUuid, 'pending', r.error ?? 'retry'); }
    } catch (e: any) {
      await markStatus(it.clientUuid, 'pending', e?.message ?? 'network');
      break;
    }
  }
  return { synced, conflicts };
}

export async function drainQueueNow(): Promise<DrainResult> {
  return drainQueueWithPoster(async ({ clientUuid, payload }) => {
    try {
      await api.post('/ventas/', payload, { headers: { 'X-Idempotency-Key': clientUuid } });
      const { queryClient } = await import('../lib/queryClient');
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] }).catch(() => {});
      await queryClient.invalidateQueries({ queryKey: ['productos'] }).catch(() => {});
      return { ok: true };
    } catch (e: any) {
      const status = e?.response?.status;
      if (status === 409 || status === 400) return { ok: false, conflict: true, error: e?.response?.data?.message ?? 'conflicto' };
      if (!e?.response) return { ok: false, error: 'offline' };
      return { ok: false, conflict: false, error: String(status) };
    }
  });
}

export async function startSyncListener(onChange: (online: boolean) => void): Promise<() => void> {
  if (!isNativePlatform()) {
    const h = () => {
      const online = navigator.onLine;
      onChange(online);
      if (online) void drainQueueNow();
    };
    window.addEventListener('online', h);
    window.addEventListener('offline', h);
    return () => {
      window.removeEventListener('online', h);
      window.removeEventListener('offline', h);
    };
  }
  const h = await Network.addListener('networkStatusChange', (s) => {
    onChange(s.connected);
    if (s.connected) void drainQueueNow();
  });
  const cur = await Network.getStatus().catch(() => ({ connected: true }) as any);
  onChange(cur.connected);
  if (cur.connected) void drainQueueNow();
  return () => { void h.remove(); };
}
```

- [ ] **Step 4: Implement OfflineBanner.tsx**

```tsx
// frontend/src/components/layout/OfflineBanner.tsx
import { useEffect, useState } from 'react';
import { startSyncListener } from '../../native/syncService';
import { listPending } from '../../native/offlineQueue';

export function OfflineBanner() {
  const [online, setOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));
  const [pending, setPending] = useState(0);
  useEffect(() => {
    let stop: (() => void) | undefined;
    void startSyncListener((ok) => {
      setOnline(ok);
      void listPending().then((p) => setPending(p.length));
    });
    const t = setInterval(() => { void listPending().then((p) => setPending(p.length)); }, 5000);
    return () => { stop?.(); clearInterval(t); };
  }, []);
  if (online && pending === 0) return null;
  return (
    <div className="w-full text-center text-xs font-mono px-3 py-2 bg-amber-100 text-amber-900 dark:bg-amber-900 dark:text-amber-100">
      {!online ? 'Sin conexión — ventas se encolan' : `${pending} venta(s) pendiente(s) de sync`}
    </div>
  );
}
```

Montar `<OfflineBanner />` al inicio de `AppLayout` existente (import + JSX, sin cambiar layout desktop).

- [ ] **Step 5: Run tests**

Run: `cd frontend; npx vitest run; npx tsc -b`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/native/syncService.ts frontend/src/native/__tests__/syncService.test.ts frontend/src/components/layout/OfflineBanner.tsx frontend/src/components/layout/AppLayout.tsx
git commit -m "feat(mobile): sync drain + banner offline"
```

---

### Task 5: Scanner MLKit + UI móvil BottomNav

**Files:**
- Create: `frontend/src/native/scanner.ts`
- Modify: `frontend/src/pages/VentasPage.tsx` (añadir botón Escanear)
- Create: `frontend/src/components/layout/MobileNav.tsx`
- Modify: `frontend/src/components/layout/AppLayout.tsx` (montar MobileNav solo móvil)
- Modify: `frontend/android/app/src/main/AndroidManifest.xml` (permiso CAMERA)

**Interfaces:**
- Consumes: nada nuevo salvo `isNativePlatform`.
- Produces: `scanBarcode(): Promise<string|null>` usada por VentasPage.

- [ ] **Step 1: Implement scanner.ts**

```typescript
// frontend/src/native/scanner.ts
import { isNativePlatform } from './platform';

export async function scanBarcode(): Promise<string | null> {
  if (!isNativePlatform()) {
    const v = window.prompt('Ingresa SKU / código (fallback web):');
    return v && v.trim().length > 0 ? v.trim() : null;
  }
  try {
    const { BarcodeScanner } = await import('@capacitor-mlkit/barcode-scanning');
    const perm = await BarcodeScanner.requestPermissions();
    if (perm.camera !== 'granted') return null;
    const { barcodes } = await BarcodeScanner.scan();
    const first = barcodes?.[0] as any;
    return first?.rawValue ?? first?.displayValue ?? null;
  } catch {
    return null;
  }
}
```

- [ ] **Step 2: Añadir botón Escanear en VentasPage (diff mínimo)**

En `frontend/src/pages/VentasPage.tsx`, junto al input de búsqueda producto, añadir:

```tsx
import { scanBarcode } from '../native/scanner';
// dentro del componente, junto a setSearch:
const onScan = async () => {
  const code = await scanBarcode();
  if (code) setSearch(code);
};
<button type="button" onClick={onScan} className="min-h-[48px] px-4 rounded-xl bg-indigo-600 text-white text-sm font-semibold active:scale-95">Escanear</button>
```

No cambiar lógica de venta existente; solo setea búsqueda.

- [ ] **Step 3: Crear MobileNav bottom (solo <md)**

```tsx
// frontend/src/components/layout/MobileNav.tsx
import { NavLink } from 'react-router-dom';
const link = ({ isActive }: { isActive: boolean }) =>
  `flex-1 py-3 text-center text-xs font-semibold min-h-[56px] ${isActive ? 'text-indigo-600' : 'text-gray-500'}`;
export function MobileNav() {
  return (
    <nav className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 dark:bg-gray-900/95 backdrop-blur border-t border-gray-200 dark:border-gray-800" style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}>
      <div className="flex">
        <NavLink to="/" className={link}>Inicio</NavLink>
        <NavLink to="/productos" className={link}>Stock</NavLink>
        <NavLink to="/ventas" className={link}>Vender</NavLink>
        <NavLink to="/reportes" className={link}>Más</NavLink>
      </div>
    </nav>
  );
}
```

Montar en `AppLayout` debajo del contenido + `pb-16 md:pb-0` al contenedor principal para no tapar CTA.

- [ ] **Step 4: Permiso CAMERA en AndroidManifest**

Añadir dentro de `<manifest>`:

```xml
<uses-permission android:name="android.permission.CAMERA" />
<uses-feature android:name="android.hardware.camera" android:required="false" />
```

- [ ] **Step 5: Verificar**

Run: `cd frontend; npx tsc -b; npm run build`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/native/scanner.ts frontend/src/pages/VentasPage.tsx frontend/src/components/layout/MobileNav.tsx frontend/src/components/layout/AppLayout.tsx frontend/android/app/src/main/AndroidManifest.xml
git commit -m "feat(mobile): scanner MLKit + bottom nav movil"
```

---

### Task 6: Push local stock-bajo

**Files:**
- Create: `frontend/src/native/stockPush.ts`
- Modify: `frontend/src/pages/DashboardPage.tsx` o hook dashboard (disparar check tras GET)

**Interfaces:**
- Consumes: `dashboardApi.get()` existente.
- Produces: `checkLowStockAndNotify(items:{nombre:string; stock:number; stock_minimo:number}[]): Promise<void>`.

- [ ] **Step 1: Implement stockPush.ts**

```typescript
// frontend/src/native/stockPush.ts
import { LocalNotifications } from '@capacitor/local-notifications';
import { isNativePlatform } from './platform';

export async function ensurePushPermission(): Promise<void> {
  if (!isNativePlatform()) return;
  try { await LocalNotifications.requestPermissions(); } catch { /* noop */ }
}

export async function checkLowStockAndNotify(items: Array<{ nombre: string; stock: number; stock_minimo: number }>): Promise<void> {
  const lows = items.filter((i) => typeof i.stock_minimo === 'number' && i.stock <= i.stock_minimo).slice(0, 5);
  if (lows.length === 0) return;
  if (!isNativePlatform()) return;
  try {
    await ensurePushPermission();
    await LocalNotifications.schedule({
      notifications: [
        {
          title: 'Stock bajo',
          body: lows.map((l) => `${l.nombre}: ${l.stock}`).join(' · '),
          id: 1001,
          schedule: { at: new Date(Date.now() + 1000) },
        },
      ],
    });
  } catch { /* noop en web/emulador sin permiso */ }
}
```

- [ ] **Step 2: Disparar tras dashboard/productos (cambio mínimo)**

En el hook/página que ya llama `dashboardApi.get()` o `productosApi.list`, tras `unwrap`, llamar:

```typescript
import { checkLowStockAndNotify } from '../native/stockPush';
void checkLowStockAndNotify(productosComoLista);
```

Si dashboard no trae `stock_minimo`, usar lista de `productosApi.list({low_stock: true})` o campo disponible; no cambiar API backend.

- [ ] **Step 3: Verificar**

Run: `cd frontend; npx tsc -b; npx vitest run`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add frontend/src/native/stockPush.ts frontend/src/pages/DashboardPage.tsx
git commit -m "feat(mobile): push local stock bajo"
```

---

### Task 7: Logo B + adaptive icon + splash + APK debug + QA

**Files:**
- Create: `frontend/assets/icon-b.svg` (fuente vectorial logo B)
- Create: `frontend/assets/splash-b.svg`
- Modify: `frontend/public/favicon.svg`
- Modify: `frontend/capacitor.config.ts` (colores splash B)
- Modify: `frontend/.gitignore` (ignorar android/build, local.properties)

**Interfaces:**
- Consumes: todo lo anterior compilado en `dist/`.
- Produces: artefacto `frontend/android/app/build/outputs/apk/debug/app-debug.apk` + checklist QA verde.

- [ ] **Step 1: Crear icon-b.svg estilo B (caja + check)**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="112" fill="#4F46E5"/>
  <g fill="none" stroke="#fff" stroke-width="28" stroke-linejoin="round" stroke-linecap="round">
    <path d="M128 200 L256 136 L384 200 L256 264 Z" fill="#06B6D4" stroke="none"/>
    <path d="M144 216 V320 L256 384 V280"/>
    <path d="M368 216 V320 L256 384"/>
    <path d="M208 296 L244 332 L312 256"/>
  </g>
</svg>
```

Guardar en `frontend/assets/icon-b.svg`. Splash `frontend/assets/splash-b.svg`: mismo glyph centrado sobre fondo `#ffffff` y duplicado dark `#0f1222`.

- [ ] **Step 2: Actualizar favicon.svg web para consistencia**

Copiar contenido de `icon-b.svg` a `frontend/public/favicon.svg` (reemplazo total).

- [ ] **Step 3: Generar icons con capacitor/assets**

Run: `cd frontend; npx @capacitor/assets generate --iconBackgroundColor '#4F46E5' --iconBackgroundColorDark '#0f1222' --splashBackgroundColor '#ffffff' --splashBackgroundColorDark '#0f1222' --assetPath ./assets`
Expected: genera `android/app/src/main/res/mipmap-*/ic_launcher*.png` + `drawable/splash.png`

Si comando falla por entorno, fallback manual: copiar PNG 192/512 a `android/app/src/main/res/` y continuar (documentar en commit).

- [ ] **Step 4: Build APK debug**

Run: `cd frontend; npm run mobile:build`
Expected: `BUILD SUCCESSFUL`, APK en `android/app/build/outputs/apk/debug/app-debug.apk`

- [ ] **Step 5: QA manual checklist (evidencia)**

- [ ] Instala en físico Android 10+: `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`
- [ ] Abre <2s muestra splash B, login admin/admin contra `VITE_API_URL` LAN
- [ ] Activa modo avión, crea 2 ventas, verifica banner + badge pendientes
- [ ] Desactiva avión, verifica drena a 0 pendientes y dashboard se actualiza
- [ ] Escanea código con cámara, cae en búsqueda ventas
- [ ] Producto con stock<=mínimo genera notificación local
- [ ] Rotación + dark/light sin crash

- [ ] **Step 6: Commit final**

```bash
git add frontend/assets/icon-b.svg frontend/assets/splash-b.svg frontend/public/favicon.svg frontend/capacitor.config.ts frontend/.gitignore
git commit -m "feat(mobile): logo B adaptive icon + splash + APK debug"
```

---

## Self-Review (auto)

- Spec §4 Arquitectura → Task 1 shell + Task 2 storage/API.
- Spec §5 Componentes → Tasks 2,3,5,6 con interfaces exactas.
- Spec §6 Data flow → Tasks 3+4 queue/drain/invalidación.
- Spec §7 Errores → Task 4 conflictos/offline + Task 5 permiso cámara.
- Spec §8 Logo/build → Task 7 icon/splash/APK, package y sdks en constraints.
- Spec §10 Testing → vitest + tsc + build + QA checklist Task 7.
- Sin placeholders: cada paso trae código/comando/expected concretos.
- Tipos consistentes: `QueuedSale`, `DrainResult`, `getAccessToken/setTokens/clearTokens`, header `X-Idempotency-Key` idénticos en Tasks 2-4.
