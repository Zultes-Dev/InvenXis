# InvenXis APK v1 — Design Spec (2026-09-10)

## 1. Objetivo
APK debug instalable de InvenXis completa (paridad web): Login, Dashboard, Inventario, Ventas, Proveedores, Reportes. Stack Capacitor + React existente, offline-lite + sync, scanner + storage seguro + push local stock-bajo, logo estilo B, entrega debug rápida.

## 2. Contexto actual
- Backend: Django 6 + DRF 3.15 + SimpleJWT, endpoints `/api/auth/*`, `/api/productos/`, `/api/proveedores/`, `/api/ventas/`, `/api/dashboard/`, `/api/reportes/*`, `GET /api/health/` existente.
- Frontend: React 19 + Vite 8 + TS 6 + Tailwind v4, axios + interceptor JWT, TanStack Query, Router 7. `frontend/dist/` es build web. `frontend/public/favicon.svg` actual.
- Sin proyecto Android previo. `frontend/android/` será generado por Capacitor.

## 3. Decisiones aprobadas
- Alcance: completa, no recorte.
- Conexión: offline-lite + sync (no SQLite full en v1).
- Stack: Capacitor + React (recomendado, aprobado).
- Nativo: scanner MLKit + Secure Storage + LocalNotifications stock-bajo.
- Logo: estilo B Caja/Inventario.
- Entrega: APK debug (`assembleDebug`), guía firma release después.

## 4. Arquitectura
```
React SPA dist/ bundlado -> Capacitor WebView -> Android Shell frontend/android/
  -> HTTPS REST /api/* -> Django DRF
```
- Dev: `server.url` a Vite; Prod: assets bundlados.
- Nuevo `frontend/src/native/`: `tokens.ts`, `offlineQueue.ts`, `scanner.ts`, `push.ts`, `network.ts`. UI solo consume estos servicios.
- `frontend/src/api/client.ts` extendido: lee token de Secure Storage en nativo / localStorage en web; si offline, `POST /api/ventas/` se encola en vez de fallar.
- Backend v1 sin breaking: reusa `health`, `updated_at` productos para invalidación. Ventas llevan `X-Idempotency-Key: <clientUuid>`; en v1 el cliente garantiza no-reenvío tras `synced` y el backend lo registra como follow-up (no bloqueante para debug).

## 5. Componentes
- `SecureTokenStore`: `get/set/clear` sobre `@capacitor/secure-storage` (EncryptedSharedPreferences) en nativo, localStorage en web.
- `OfflineQueue`: FIFO en `@capacitor/preferences`, items `{clientUuid, payload, createdAt, status: pending|syncing|synced|conflict, error}`. Reintento exponencial, drenaje en orden.
- `Scanner`: `@capacitor-mlkit/barcode-scanning`, permiso runtime, fallback input manual SKU.
- `StockPush`: `@capacitor/local-notifications`, dispara si `stock <= stock_minimo` tras sync/GET.
- `Network`: `@capacitor/network` listener + `navigator.onLine` fallback web.
- UI móvil: BottomNav (Inventario, Vender/Escanear, Dashboard, Más), tablas a cards, 48dp targets, safe-area, splash light/dark.

## 6. Data flow
- Online: login -> JWT seguro -> GETs cacheados TanStack Query + persist 24h -> POST ventas directo.
- Offline: GET sirve cache + banner, POST ventas -> `OfflineQueue` estado pending, badge "Pendiente sync".
- Reconexión: drena cola secuencial. 409/stock-insuficiente -> estado conflict + notificación, no borra. Tras sync invalida `dashboard`, `productos`, `ventas`.
- Auth: refresh silencioso igual web; si falla en sync -> logout conservando cola.

## 7. Error handling / permisos
- Sin red, cámara denegada (explica + settings + manual), token expirado, conflicto stock, `cap sync` sin `dist/` aborta claro.
- Logging: `console` + `adb logcat` en debug, sin PII en logs.

## 8. Logo B + icono + splash
- Estilo B: caja isométrica + check-stock, indigo-600 (#4F46E5) + cyan acento, texto InvenXis.
- Entregables: `adaptive-icon foreground/background/monochrome`, `splash light/dark` via `@capacitor/splash-screen` + `capacitor-assets`, actualiza `favicon.svg` web para consistencia.
- App: `com.invenxis.app`, `InvenXis`, versionCode 1, versionName 1.0.0, minSdk 26, targetSdk 34.

## 9. Build / entrega
- `frontend/android/` generado, ignorar `local.properties`, `*.jks`, `build/`.
- Scripts: `npm run mobile:init` (cap init + add android), `npm run mobile:build` (tsc + vite build + cap sync + assembleDebug).
- Artefacto: `frontend/android/app/build/outputs/apk/debug/app-debug.apk`.
- Firma release: guía posterior (keystore + `signingConfigs`, `assembleRelease`), no en v1.

## 10. Testing / QA senior
- Hereda: `pytest --cov`, `tsc -b`, `oxlint`, `vite build`, Playwright e2e.
- Nuevo: unit `offlineQueue` (encolar/drenar/conflicto/idempotencia), mock `SecureTokenStore`, scanner permission mock, smoke `assembleDebug`.
- Manual QA check: instala Android 10+, splash <2s, login, airplane vende 2x, reconecta sync sin pérdida, escanea, stock-bajo notifica, dark/light + rotación.
- Éxito v1: instala, abre, opera offline-venta-sync sin pérdida de datos.

## 11. No-objetivos v1 (YAGNI)
- Sin SQLite full, sin resolución vectorial, sin multi-tenant, sin TWA, sin firma Play, sin reescribir a RN/Flutter, sin cambios breaking backend.

## 12. Riesgos
- MLKit aumenta tamaño APK (~5-8MB) — aceptado.
- WebView vs nativo: tablas densas requieren cards — mitigado en diseño.
- Sync sin `updated_at` server estricto puede duplicar si usuario reinstala antes de sync — mitigado con UUID + estado persistido.
